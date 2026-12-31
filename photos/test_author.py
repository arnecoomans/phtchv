"""The photographer: Photo.author, a user, shown as their person."""
import json

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import RequestFactory

from people.models import Person
from .models import Photo
from .services.curation import author_for
from .test_curation import CurationTestCase
from .test_import import ImportTestCase

User = get_user_model()


class AuthorTestCase(CurationTestCase):
  """An editor, a photographer (account plus person) and three photos."""

  def setUp(self):
    super().setUp()
    self.photographer = User.objects.create_user('lens', password='x')
    self.lens = Person.objects.create(name='Lens', user=self.owner, status='p', visibility='p', account=self.photographer)
    self.no_account = Person.objects.create(name='Kim', user=self.owner, status='p', visibility='p')
    self.photos = [self.photo() for _ in range(3)]

  def request(self, user):
    request = RequestFactory().get('/')
    request.user = user
    return request


class AuthorForTests(AuthorTestCase):
  def test_a_persons_account(self):
    self.assertEqual(author_for(self.request(self.editor), self.lens.token), (self.lens, self.photographer))

  def test_without_account(self):
    with self.assertRaisesMessage(ValidationError, 'Kim has no account'):
      author_for(self.request(self.editor), self.no_account.token)

  def test_hidden_person_not_found(self):
    hidden = Person.objects.create(name='Hidden', user=self.editor, visibility='q', account=self.stranger)
    with self.assertRaisesMessage(ValidationError, "wasn't found"):
      author_for(self.request(self.owner), hidden.token)


class AuthorActionTests(AuthorTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_set_and_clear_on_one_photo(self):
    photo = self.photos[0]
    self.assertEqual(self.action(photo, 'photo', 'set_author', {'token': self.lens.token}).status_code, 200)
    photo.refresh_from_db()
    self.assertEqual(photo.author, self.photographer)
    self.assertEqual(self.action(photo, 'photo', 'clear_author').status_code, 200)
    photo.refresh_from_db()
    self.assertIsNone(photo.author)

  def test_person_without_account_refused(self):
    response = self.action(self.photos[0], 'photo', 'set_author', {'token': self.no_account.token})
    self.assertEqual(response.status_code, 400)
    self.photos[0].refresh_from_db()
    self.assertIsNone(self.photos[0].author)

  def test_on_selected_photos(self):
    self.photos[0].author = self.photographer
    self.photos[0].save()
    response = self.action(self.album, 'album', 'tag_photos', {
      'photos': ','.join(photo.token for photo in self.photos[:2]), 'kind': 'author', 'token': self.lens.token,
    })
    self.assertEqual(response.status_code, 200)
    self.assertIn('Lens added to 1 photo. 1 had it already.', json.dumps(response.json()))
    authors = [photo.author_id for photo in self.album.photos.order_by('order')]
    self.assertEqual(authors, [self.photographer.pk, self.photographer.pk, None])

  def test_not_by_name(self):
    # An author needs an account: a new person by name can't be one.
    response = self.action(self.album, 'album', 'tag_photos', {
      'photos': self.photos[0].token, 'kind': 'author', 'name': 'Nobody',
    })
    self.assertEqual(response.status_code, 400)
    self.assertFalse(Person.objects.filter(name='Nobody').exists())

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.photos[0], 'photo', 'set_author', {'token': self.lens.token}).status_code, 403)

  def test_edit_controls(self):
    html = self.client.get(self.photos[0].get_absolute_url()).content.decode()
    self.assertIn('data-cmnsd-action=set_author', html)
    album = self.client.get(self.album.get_absolute_url())
    self.assertContains(album, 'data-cmnsd-action=tag_photos', count=3)
    self.assertContains(album, 'value=author')


class AuthorCreditTests(AuthorTestCase):
  def setUp(self):
    super().setUp()
    self.photo_ = self.photos[0]
    self.photo_.author = self.photographer
    self.photo_.save()

  def test_shown_as_their_person(self):
    response = self.get(self.photo_.get_absolute_url(), self.stranger)
    self.assertContains(response, 'Photographer')
    self.assertContains(response, self.lens.get_absolute_url())

  def test_hidden_person_not_shown(self):
    Person.objects.filter(pk=self.lens.pk).update(visibility='q')
    response = self.get(self.photo_.get_absolute_url(), self.stranger)
    self.assertNotContains(response, 'Photographer')
    self.assertNotContains(response, 'Lens')

  def test_account_without_person_not_shown(self):
    Person.objects.filter(pk=self.lens.pk).update(account=None)
    response = self.get(self.photo_.get_absolute_url(), self.stranger)
    self.assertNotContains(response, 'Photographer')


class ImportAuthorTests(ImportTestCase):
  def test_author_on_new_photos(self):
    lens = User.objects.create_user('lens')
    self.image('2008-10-01 parijs', 'a.jpg')
    self.run_import(author='lens')
    self.assertEqual(list(Photo.objects.values_list('author', flat=True)), [lens.pk])

  def test_unknown_author(self):
    from django.core.management import CommandError
    self.image('2008-10-01 parijs', 'a.jpg')
    with self.assertRaisesMessage(CommandError, "No user 'nope'"):
      self.run_import(author='nope')

