import datetime
import itertools
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from core.models import Preferences
from core.testing import request_for
from core.testing.images import jpeg_file
from people.models import Person
from places.models import Location
from .models import Album, Appearance, Photo

User = get_user_model()
MEDIA = tempfile.mkdtemp(prefix='phtchv-test-media-')
_hashes = itertools.count()


def make_photo(album, **kwargs):
  defaults = {'user': album.user, 'status': 'p', 'image': jpeg_file(), 'sha256': f'{next(_hashes):064x}'}
  return Photo.objects.create(album=album, **{**defaults, **kwargs})


@override_settings(MEDIA_ROOT=MEDIA)
class PhotoTestCase(TestCase):
  @classmethod
  def tearDownClass(cls):
    super().tearDownClass()
    shutil.rmtree(MEDIA, ignore_errors=True)

  def setUp(self):
    self.owner = User.objects.create_user('owner')
    self.stranger = User.objects.create_user('stranger')
    self.album = Album.objects.create(title='Sonar Kollektiv', year=2007, month=12, day=21, user=self.owner, status='p')


class AlbumTests(PhotoTestCase):
  def test_str_and_slug(self):
    self.assertIn('Sonar Kollektiv', str(self.album))
    self.assertEqual(self.album.slug, '2007-sonar-kollektiv')

  def test_partial_date(self):
    album = Album.objects.create(title='Somewhere in 2008', year=2008, user=self.owner)
    self.assertIsNone(album.month)

  def test_end_date_not_before_start(self):
    self.album.end_date = datetime.date(2007, 12, 20)
    with self.assertRaises(ValidationError):
      self.album.full_clean()

  def test_newest_first(self):
    older = Album.objects.create(title='Older', year=2005, user=self.owner)
    self.assertEqual(list(Album.objects.all()), [self.album, older])

  def test_people_follow_from_photos(self):
    photo = make_photo(self.album)
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Person.objects.create(name='Not in it', user=self.owner, status='p')
    Appearance.objects.create(photo=photo, person=kim, user=self.owner)
    self.assertEqual(list(self.album.people(request_for(self.owner))), [kim])

  def test_people_only_from_photos_the_viewer_may_see(self):
    photo = make_photo(self.album, visibility='q')
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Appearance.objects.create(photo=photo, person=kim, user=self.owner)
    self.assertEqual(list(self.album.people(request_for(self.stranger))), [])


class PhotoTests(PhotoTestCase):
  def test_file_named_by_token_not_original_name(self):
    photo = make_photo(self.album, image=jpeg_file('DSC_1813.JPG'))
    self.assertEqual(photo.image.name, f'photos/{photo.token[:2]}/{photo.token}.jpg')

  def test_dimensions_stored(self):
    photo = make_photo(self.album, image=jpeg_file(width=64, height=48))
    self.assertEqual((photo.width, photo.height), (64, 48))

  def test_same_hash_twice_refused(self):
    make_photo(self.album, sha256='a' * 64)
    with self.assertRaises(IntegrityError), transaction.atomic():
      make_photo(self.album, sha256='a' * 64)

  def test_one_cover_per_album(self):
    make_photo(self.album, is_cover=True)
    with self.assertRaises(IntegrityError), transaction.atomic():
      make_photo(self.album, is_cover=True)

  def test_cover(self):
    make_photo(self.album)
    cover = make_photo(self.album, is_cover=True)
    self.assertEqual(self.album.cover(), cover)

  def test_location_falls_back_to_album(self):
    venue = Location.objects.create(name='Sugarfactory', user=self.owner)
    other = Location.objects.create(name='Backyard', user=self.owner)
    self.album.location = venue
    self.album.save()
    self.assertEqual(make_photo(self.album).effective_location, venue)
    self.assertEqual(make_photo(self.album, location=other).effective_location, other)

  def test_in_order(self):
    second = make_photo(self.album, order=2)
    first = make_photo(self.album, order=1)
    self.assertEqual(list(self.album.photos.in_order()), [first, second])


class PhotoVisibilityTests(PhotoTestCase):
  def visible(self, photo, user):
    return photo in Photo.objects.visible_to(request_for(user))

  def test_community_photo(self):
    photo = make_photo(self.album)
    self.assertTrue(self.visible(photo, self.stranger))
    self.assertFalse(self.visible(photo, None))

  def test_public_photo_in_community_album_hidden_when_signed_out(self):
    """The album decides too: a public photo doesn't escape its album."""
    photo = make_photo(self.album, visibility='p')
    self.assertFalse(self.visible(photo, None))

  def test_photo_in_concept_album_only_for_owner(self):
    album = Album.objects.create(title='Draft', user=self.owner)
    photo = make_photo(album)
    self.assertTrue(self.visible(photo, self.owner))
    self.assertFalse(self.visible(photo, self.stranger))

  def test_private_photo_in_visible_album(self):
    photo = make_photo(self.album, visibility='q')
    self.assertFalse(self.visible(photo, self.stranger))

  def test_family_photo(self):
    relative = User.objects.create_user('relative')
    Preferences.objects.create(user=self.owner).family.add(relative)
    photo = make_photo(self.album, visibility='f')
    self.assertTrue(self.visible(photo, relative))
    self.assertFalse(self.visible(photo, self.stranger))


class PhotoCommentTests(PhotoTestCase):
  def test_comment_hidden_with_the_album(self):
    """A visible photo in a hidden album: its comments stay hidden too."""
    from core.models import Comment
    album = Album.objects.create(title='Draft', user=self.owner)
    photo = make_photo(album)
    comment = Comment.objects.create(target=photo, user=self.owner, content='hi', status='p')
    self.assertNotIn(comment, Comment.filter_visibility(Comment.objects.all(), request_for(self.stranger)))
    self.assertIn(comment, Comment.filter_visibility(Comment.objects.all(), request_for(self.owner)))


class AppearanceTests(PhotoTestCase):
  def setUp(self):
    super().setUp()
    self.photo = make_photo(self.album)
    self.kim = Person.objects.create(name='Kim', user=self.owner, status='p')

  def test_person_once_per_photo(self):
    Appearance.objects.create(photo=self.photo, person=self.kim, user=self.owner)
    with self.assertRaises(IntegrityError), transaction.atomic():
      Appearance.objects.create(photo=self.photo, person=self.kim, user=self.owner)

  def test_hidden_person_not_shown(self):
    hidden = Person.objects.create(name='Hidden', user=self.owner, status='p', visibility='q')
    Appearance.objects.create(photo=self.photo, person=self.kim, user=self.owner)
    Appearance.objects.create(photo=self.photo, person=hidden, user=self.owner)
    shown = Appearance.objects.visible_to(request_for(self.stranger))
    self.assertEqual([a.person for a in shown], [self.kim])

  def test_hidden_photo_hides_appearance(self):
    photo = make_photo(self.album, visibility='q')
    Appearance.objects.create(photo=photo, person=self.kim, user=self.owner)
    self.assertFalse(Appearance.objects.visible_to(request_for(self.stranger)).exists())

  def test_deleting_person_removes_appearance_not_photo(self):
    Appearance.objects.create(photo=self.photo, person=self.kim, user=self.owner)
    self.kim.delete()
    self.assertTrue(Photo.objects.filter(pk=self.photo.pk).exists())
    self.assertFalse(Appearance.objects.exists())
