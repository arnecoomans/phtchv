import datetime
import os
import time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Comment
from people.models import Person
from places.models import Location
from .models import Album, Photo
from .services import housekeeping
from .test_pages import PageFixture

User = get_user_model()
URL = reverse('photos:housekeeping')


def age(obj, days):
  """Pretend obj was last changed `days` ago (date_modified is auto_now)."""
  type(obj).objects.filter(pk=obj.pk).update(date_modified=timezone.now() - datetime.timedelta(days=days))


class HousekeepingTestCase(PageFixture, TransactionTestCase):
  """Transactions committed for real: a photo's files go on commit."""

  def setUp(self):
    super().setUp()
    self.staff = User.objects.create_superuser('staff', password='x')


class AccessTests(HousekeepingTestCase):
  def test_staff_only(self):
    self.assertEqual(self.get(URL, self.staff).status_code, 200)
    self.assertNotEqual(self.get(URL, self.stranger).status_code, 200)
    self.assertNotEqual(self.get(URL).status_code, 200)

  def test_others_cannot_purge(self):
    photo = self.photo(status='x')
    age(photo, 60)
    self.client.force_login(self.stranger)
    self.client.post(URL)
    self.assertTrue(Photo.objects.filter(pk=photo.pk).exists())

  def test_link_in_menu_for_staff(self):
    self.assertContains(self.get('/', self.staff), URL)
    self.assertNotContains(self.get('/', self.stranger), URL)


class ReportTests(HousekeepingTestCase):
  def test_lists_all_deleted(self):
    old = Person.objects.create(name='Old Gone', user=self.owner, status='x')
    Person.objects.create(name='Just Gone', user=self.owner, status='x')
    age(old, 60)
    response = self.get(URL, self.staff)
    self.assertContains(response, 'Old Gone')
    self.assertContains(response, 'Just Gone')

  def test_purge_just_deleted_photo(self):
    photo = self.photo(status='x')
    self.client.force_login(self.staff)
    self.assertRedirects(self.client.post(URL), URL)
    self.assertFalse(Photo.objects.filter(pk=photo.pk).exists())

  def test_report_changes_nothing(self):
    photo = self.photo(status='x')
    age(photo, 60)
    self.get(URL, self.staff)
    self.assertTrue(Photo.objects.filter(pk=photo.pk).exists())

  def test_missing_file_reported(self):
    photo = self.photo()
    default_storage.delete(photo.image.name)
    self.assertContains(self.get(URL, self.staff), photo.source_path or str(photo.album))

  def test_empty_album_reported(self):
    Album.objects.create(title='Nothing in here', year=2010, user=self.owner)
    self.assertContains(self.get(URL, self.staff), 'Nothing in here')


class PurgeTests(HousekeepingTestCase):
  def test_purges_old_deleted_photo_with_its_files(self):
    photo = self.photo(status='x')
    name = photo.image.name
    age(photo, 60)
    self.client.force_login(self.staff)
    response = self.client.post(URL)
    self.assertRedirects(response, URL)
    self.assertFalse(Photo.objects.filter(pk=photo.pk).exists())
    self.assertFalse(default_storage.exists(name))

  def test_keeps_what_isnt_deleted(self):
    published = self.photo()
    draft = self.photo(status='c')
    self.client.force_login(self.staff)
    self.client.post(URL)
    self.assertEqual(Photo.objects.filter(pk__in=[published.pk, draft.pk]).count(), 2)

  def test_comments_go_with_their_target(self):
    person = Person.objects.create(name='Gone', user=self.owner, status='x')
    Comment.objects.create(target=person, user=self.owner, content='hi', status='p')
    age(person, 60)
    self.client.force_login(self.staff)
    self.client.post(URL)
    self.assertFalse(Comment.objects.exists())

  def test_orphan_comments_removed(self):
    """A model without comments of its own (no CommentableMixin, e.g. a
    tag) doesn't take them along when deleted."""
    from core.models import Tag
    tag = Tag.objects.create(name='Deleted in the admin', user=self.owner, status='p')
    Comment.objects.create(target=tag, user=self.owner, content='hi', status='p')
    Tag.objects.filter(pk=tag.pk).delete()
    self.assertEqual(housekeeping.orphan_comments().count(), 1)
    self.client.force_login(self.staff)
    self.client.post(URL)
    self.assertFalse(Comment.objects.exists())

  def test_location_with_children_kept(self):
    venue = Location.objects.create(name='Utrecht: Tivoli', user=self.owner, status='p')
    city = venue.parent
    city.status = 'x'
    city.save()
    age(city, 60)
    self.client.force_login(self.staff)
    response = self.client.post(URL, follow=True)
    self.assertTrue(Location.objects.filter(pk=city.pk).exists())
    self.assertContains(response, 'others lie within it')

  def test_unused_files_removed_only_when_old(self):
    old = default_storage.save('photos/zz/leftover.jpg', open(os.devnull, 'rb'))
    new = default_storage.save('photos/zz/being-imported.jpg', open(os.devnull, 'rb'))
    two_days_ago = time.time() - 2 * 86400
    os.utime(default_storage.path(old), (two_days_ago, two_days_ago))
    used = self.photo()
    self.client.force_login(self.staff)
    self.client.post(URL)
    self.assertFalse(default_storage.exists(old))
    self.assertTrue(default_storage.exists(new))
    self.assertTrue(default_storage.exists(used.image.name))
