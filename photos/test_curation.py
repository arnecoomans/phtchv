"""Curating on the pages (edit mode): blocks, choices, links, people, cover."""
import json

from django.contrib.auth import get_user_model
from django.urls import reverse

from core.models import Tag
from people.models import Person, PersonGroup
from places.models import Location
from .models import Album, Appearance, Photo
from .test_pages import PageTestCase

User = get_user_model()


class CurationTestCase(PageTestCase):
  def setUp(self):
    super().setUp()
    self.editor = User.objects.create_superuser('editor', password='x')

  def edit_mode(self, user):
    self.client.logout()
    self.client.force_login(user)
    self.client.post(reverse('cmnsd_ui:edit_mode'), {'on': '1', 'next': '/'})

  def form_url(self, obj, model, block):
    return reverse('cmnsd_api:object_form', args=[model, obj.token, block])

  def save_block(self, obj, model, block, data):
    obj.refresh_from_db()
    payload = {f'{block}-{key}': value for key, value in data.items()}
    payload['_modified'] = obj.date_modified.isoformat()
    return self.client.post(self.form_url(obj, model, block), payload)

  def action(self, obj, model, action, data=None):
    return self.client.post(
      reverse('cmnsd_api:object_field', args=[model, obj.token, action]),
      json.dumps(data or {}), content_type='application/json',
    )


class EditModeTests(CurationTestCase):
  def test_switch_only_for_editors(self):
    self.client.force_login(self.editor)
    self.assertContains(self.client.get('/'), 'ph-edit-toggle')
    self.client.force_login(self.stranger)
    self.assertNotContains(self.client.get('/'), 'ph-edit-toggle')

  def test_no_edit_controls_without_edit_mode(self):
    self.client.force_login(self.editor)
    response = self.client.get(self.album.get_absolute_url())
    self.assertNotContains(response, 'edit-block__open')
    self.assertNotContains(response, 'data-cmnsd-picker')

  def test_album_page_in_edit_mode(self):
    self.edit_mode(self.editor)
    response = self.client.get(self.album.get_absolute_url())
    for block in ('title', 'date', 'location', 'description'):
      self.assertContains(response, self.form_url(self.album, 'album', block))
    self.assertContains(response, 'data-cmnsd-picker=persongroup')
    self.assertContains(response, 'data-cmnsd-picker=tag')
    self.assertContains(response, 'edit-choices')

  def test_photo_page_in_edit_mode(self):
    photo = self.photo()
    self.edit_mode(self.editor)
    response = self.client.get(photo.get_absolute_url())
    self.assertContains(response, 'data-cmnsd-picker=person')
    self.assertContains(response, 'data-cmnsd-action=tag_person')
    self.assertContains(response, 'data-cmnsd-action=set_cover')


class AlbumBlockTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_every_form_opens(self):
    for block in ('title', 'date', 'location', 'description'):
      response = self.client.get(self.form_url(self.album, 'album', block))
      self.assertEqual(response.status_code, 200, block)
      self.assertIn('<form', response.json()['html'])
    photo = self.photo()
    for block in ('caption', 'location'):
      self.assertEqual(self.client.get(self.form_url(photo, 'photo', block)).status_code, 200, block)

  def test_title(self):
    response = self.save_block(self.album, 'album', 'title', {'title': 'Sonar Kollektiv Night'})
    self.assertEqual(response.status_code, 200)
    self.album.refresh_from_db()
    self.assertEqual(self.album.title, 'Sonar Kollektiv Night')

  def test_partial_date(self):
    self.save_block(self.album, 'album', 'date', {'year': '2008', 'month': '', 'day': '', 'end_date': ''})
    self.album.refresh_from_db()
    self.assertEqual((self.album.year, self.album.month, self.album.day), (2008, None, None))

  def test_end_date_before_start_refused(self):
    response = self.save_block(self.album, 'album', 'date', {'year': '2007', 'month': '12', 'day': '21', 'end_date': '2007-12-01'})
    self.assertEqual(response.status_code, 400)

  def test_location(self):
    paradiso = Location.objects.create(name='Paradiso', user=self.owner, status='p')
    self.save_block(self.album, 'album', 'location', {'location': paradiso.token})
    self.album.refresh_from_db()
    self.assertEqual(self.album.location, paradiso)

  def test_status_and_visibility(self):
    self.save_block(self.album, 'album', 'status', {'status': 'c'})
    self.save_block(self.album, 'album', 'visibility', {'visibility': 'f'})
    self.album.refresh_from_db()
    self.assertEqual((self.album.status, self.album.visibility), ('c', 'f'))

  def test_stale_save_refused(self):
    url = self.form_url(self.album, 'album', 'title')
    response = self.client.post(url, {'title-title': 'X', '_modified': '2000-01-01T00:00:00+00:00'})
    self.assertEqual(response.status_code, 409)

  def test_not_for_others(self):
    self.client.force_login(self.stranger)
    response = self.save_block(self.album, 'album', 'title', {'title': 'Hacked'})
    self.assertEqual(response.status_code, 403)
    self.album.refresh_from_db()
    self.assertEqual(self.album.title, 'Sonar Kollektiv')


class AlbumRelationTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_link_existing_tag(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    response = self.action(self.album, 'album', 'link', {'relation': 'tags', 'token': tag.token})
    self.assertEqual(response.status_code, 200)
    self.assertEqual(list(self.album.tags.all()), [tag])
    self.assertIn('Techno', response.json()['html'])

  def test_create_group_by_name(self):
    self.action(self.album, 'album', 'link', {'relation': 'groups', 'name': 'Sonar Kollektiv'})
    group = PersonGroup.objects.get()
    self.assertEqual((group.name, group.status), ('Sonar Kollektiv', 'p'))
    self.assertEqual(list(self.album.groups.all()), [group])

  def test_unlink(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    self.album.tags.add(tag)
    self.action(self.album, 'album', 'unlink', {'relation': 'tags', 'token': tag.token})
    self.assertFalse(self.album.tags.exists())
    self.assertTrue(Tag.objects.filter(pk=tag.pk).exists())

  def test_not_for_others(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.album, 'album', 'link', {'relation': 'tags', 'token': tag.token}).status_code, 403)


class PhotoCurationTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.photo_ = self.photo()
    self.edit_mode(self.editor)

  def test_tag_existing_person(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    response = self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token})
    self.assertEqual(response.status_code, 200)
    self.assertTrue(Appearance.objects.filter(photo=self.photo_, person=kim, user=self.editor).exists())
    self.assertIn('Kim', response.json()['html'])

  def test_tag_new_person_by_name(self):
    self.action(self.photo_, 'photo', 'tag_person', {'name': 'Jimmy Woo'})
    person = Person.objects.get()
    self.assertEqual((person.name, person.status), ('Jimmy Woo', 'p'))
    self.assertTrue(self.photo_.appearances.filter(person=person).exists())

  def test_tag_by_name_reuses_existing(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.action(self.photo_, 'photo', 'tag_person', {'name': 'kim'})
    self.assertEqual(Person.objects.count(), 1)
    self.assertTrue(self.photo_.appearances.filter(person=kim).exists())

  def test_tag_twice_refused(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token})
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token}).status_code, 400)

  def test_hidden_person_not_taggable(self):
    secret = Person.objects.create(name='Secret', user=self.stranger, status='p', visibility='q')
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': secret.token}).status_code, 400)
    self.assertFalse(Appearance.objects.exists())

  def test_untag(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Appearance.objects.create(photo=self.photo_, person=kim, user=self.owner)
    self.action(self.photo_, 'photo', 'untag_person', {'token': kim.token})
    self.assertFalse(Appearance.objects.exists())
    self.assertTrue(Person.objects.filter(pk=kim.pk).exists())

  def test_set_cover(self):
    first = Photo.objects.get(pk=self.photo_.pk)
    Photo.objects.filter(pk=first.pk).update(is_cover=True)
    second = self.photo()
    self.action(second, 'photo', 'set_cover', {})
    self.assertEqual(list(self.album.photos.filter(is_cover=True)), [second])

  def test_caption_and_tag(self):
    self.save_block(self.photo_, 'photo', 'caption', {'caption': 'Front row'})
    self.action(self.photo_, 'photo', 'link', {'relation': 'tags', 'name': 'Crowd'})
    self.photo_.refresh_from_db()
    self.assertEqual(self.photo_.caption, 'Front row')
    self.assertEqual(list(self.photo_.tags.values_list('name', flat=True)), ['Crowd'])

  def test_status_of_all_photos(self):
    draft = self.photo(status='c')
    revoked = self.photo(status='r')
    deleted = self.photo(status='x')
    self.action(self.album, 'album', 'set_photos', {'status': 'p'})
    statuses = dict(Photo.objects.values_list('pk', 'status'))
    self.assertEqual([statuses[self.photo_.pk], statuses[draft.pk], statuses[revoked.pk]], ['p', 'p', 'p'])
    self.assertEqual(statuses[deleted.pk], 'x')
    self.action(self.album, 'album', 'set_photos', {'status': 'c'})
    self.assertEqual(set(self.album.photos.exclude(pk=deleted.pk).values_list('status', flat=True)), {'c'})

  def test_visibility_of_all_photos(self):
    deleted = self.photo(status='x', visibility='c')
    self.action(self.album, 'album', 'set_photos', {'visibility': 'f'})
    self.photo_.refresh_from_db()
    deleted.refresh_from_db()
    self.assertEqual(self.photo_.visibility, 'f')
    self.assertEqual(deleted.visibility, 'c')

  def test_no_deleting_all_at_once(self):
    response = self.action(self.album, 'album', 'set_photos', {'status': 'x'})
    self.assertEqual(response.status_code, 400)
    self.photo_.refresh_from_db()
    self.assertEqual(self.photo_.status, 'p')

  def test_bulk_buttons_in_edit_mode_only(self):
    url = self.album.get_absolute_url()
    self.assertNotContains(self.get(url, self.editor), 'set_photos')
    self.photo(status='c')
    self.edit_mode(self.editor)
    response = self.client.get(url)
    # status: 1 published + 1 draft - nothing has all; visibility: all community
    self.assertContains(response, 'data-cmnsd-action=set_photos', count=6)
    self.assertContains(response, 'Friends')
    self.assertContains(response, 'Revoke 2 photos?')
    self.assertContains(response, 'class=ph-bulk__count>all<')
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertNotContains(self.client.get(url), 'set_photos')

  def test_not_for_others(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token}).status_code, 403)
    self.assertEqual(self.action(self.photo_, 'photo', 'set_cover', {}).status_code, 403)
    self.assertEqual(self.action(self.album, 'album', 'set_photos', {'status': 'r'}).status_code, 403)

  def test_pickers(self):
    Person.objects.create(name='Kim', user=self.owner, status='p')
    Location.objects.create(name='Paradiso', user=self.owner, status='p')
    response = self.client.get('/api/person/', {'q': 'ki', 'format': 'picker'})
    self.assertContains(response, 'Kim')
    response = self.client.get('/api/location/', {'q': 'para', 'format': 'picker'})
    self.assertContains(response, 'Paradiso')
