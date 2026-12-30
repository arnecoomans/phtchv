import datetime
import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from core.testing.images import image_bytes
from places.models import Location
from .models import Album, Photo
from .services import folders, importer

User = get_user_model()
SIZES = {'square': {'geometry': '20x20', 'crop': 'center'}}


class FolderNameTests(TestCase):
  def test_title_and_location(self):
    parsed = folders.parse('2007-12-21 Sonar Kollektiv --- Sugarfactory')
    self.assertEqual((parsed.date, parsed.title, parsed.location), (datetime.date(2007, 12, 21), 'Sonar Kollektiv', 'Sugarfactory'))

  def test_last_part_is_location(self):
    parsed = folders.parse('2008-09-30 dinsdag---legerdesstijls---jimmy-woo')
    self.assertEqual((parsed.title, parsed.location), ('Dinsdag Legerdesstijls', 'Jimmy Woo'))

  def test_title_only_tidied(self):
    parsed = folders.parse('2008-10-01 parijs')
    self.assertEqual((parsed.title, parsed.location), ('Parijs', ''))

  def test_capitals_kept(self):
    self.assertEqual(folders.parse('2010-01-01 DJ McFly').title, 'DJ McFly')

  def test_date_only(self):
    parsed = folders.parse('2010-08-21')
    self.assertEqual((parsed.title, parsed.location), ('2010-08-21', ''))

  def test_does_not_fit(self):
    self.assertIsNone(folders.parse('holiday pictures'))
    self.assertIsNone(folders.parse('2010-13-45 Not a date'))


class ImportTestCase(TestCase):
  """A temporary IMPORT_ROOT and MEDIA_ROOT, filled with generated images."""

  def setUp(self):
    self.root = Path(tempfile.mkdtemp(prefix='phtchv-test-import-'))
    self.media = tempfile.mkdtemp(prefix='phtchv-test-media-')
    override = override_settings(IMPORT_ROOT=self.root, MEDIA_ROOT=self.media, PHTCHV_THUMBNAILS=SIZES)
    override.enable()
    self.addCleanup(override.disable)
    self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
    self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
    self.owner = User.objects.create_superuser('owner', password='x')
    self._colour = 0

  def image(self, folder, name, **kwargs):
    self._colour += 1
    path = self.root / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image_bytes(color=(self._colour, 0, 0), **kwargs))
    return path

  def run_import(self, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    call_command('import_photos', *args, stdout=out, stderr=err, **kwargs)
    return out.getvalue(), err.getvalue()


class ImportTests(ImportTestCase):
  def test_folder_becomes_album_with_location(self):
    self.image('2007-12-21 Sonar Kollektiv --- Sugarfactory', 'a-01.jpg')
    self.image('2007-12-21 Sonar Kollektiv --- Sugarfactory', 'a-02.jpg')
    self.run_import()
    album = Album.objects.get()
    self.assertEqual((album.title, album.year, album.month, album.day), ('Sonar Kollektiv', 2007, 12, 21))
    self.assertEqual(album.location.name, 'Sugarfactory')
    self.assertEqual(album.photos.count(), 2)

  def test_new_rows_are_concept_and_community_by_default(self):
    self.image('2008-10-01 parijs', 'DSC_1.JPG')
    self.run_import()
    album, photo, location = Album.objects.get(), Photo.objects.get(), None
    self.assertEqual((album.status, album.visibility, album.user), ('c', 'c', self.owner))
    self.assertEqual((photo.status, photo.visibility), ('c', 'c'))

  def test_status_and_visibility_options(self):
    self.image('2008-10-01 parijs', 'DSC_1.JPG')
    self.run_import(status='p', visibility='f')
    self.assertEqual((Photo.objects.get().status, Photo.objects.get().visibility), ('p', 'f'))

  def test_new_location_follows_status_and_visibility(self):
    self.image('2007-12-21 Sonar --- Sugarfactory', 'a.jpg')
    self.run_import(status='p', visibility='f')
    location = Location.objects.get()
    self.assertEqual((location.status, location.visibility), ('p', 'f'))

  def test_second_run_changes_nothing_existing(self):
    self.image('2007-12-21 Sonar --- Sugarfactory', 'a.jpg')
    self.run_import()
    self.run_import(status='p')
    self.assertEqual({Album.objects.get().status, Photo.objects.get().status, Location.objects.get().status}, {'c'})

  def test_existing_location_reused(self):
    venue = Location.objects.create(name='Sugarfactory', user=self.owner, status='p')
    self.image('2007-12-21 Sonar --- sugarfactory', 'a.jpg')
    self.run_import()
    self.assertEqual(Album.objects.get().location, venue)

  def test_order_by_file_name_naturally(self):
    for name in ('img-10.jpg', 'img-2.jpg', 'img-1.jpg'):
      self.image('2008-10-01 parijs', name)
    self.run_import()
    names = [Path(photo.source_path).name for photo in Album.objects.get().photos.in_order()]
    self.assertEqual(names, ['img-1.jpg', 'img-2.jpg', 'img-10.jpg'])

  def test_order_by_time_taken_when_all_have_one(self):
    self.image('2008-10-01 parijs', 'a.jpg', exif={'taken': '2008:10:17 23:00:00'})
    self.image('2008-10-01 parijs', 'b.jpg', exif={'taken': '2008:10:17 21:00:00'})
    self.run_import()
    names = [Path(photo.source_path).name for photo in Album.objects.get().photos.in_order()]
    self.assertEqual(names, ['b.jpg', 'a.jpg'])

  def test_first_photo_becomes_cover(self):
    self.image('2008-10-01 parijs', 'img-1.jpg')
    self.image('2008-10-01 parijs', 'img-2.jpg')
    self.run_import()
    self.assertEqual(Path(Album.objects.get().cover().source_path).name, 'img-1.jpg')

  def test_run_again_adds_only_new_and_keeps_order_and_cover(self):
    self.image('2008-10-01 parijs', 'img-1.jpg')
    self.image('2008-10-01 parijs', 'img-2.jpg')
    self.run_import()
    album = Album.objects.get()
    first, second = album.photos.get(order=1), album.photos.get(order=2)
    album.photos.update(is_cover=False)
    Photo.objects.filter(pk=first.pk).update(order=2)                   # curated by hand: swapped,
    Photo.objects.filter(pk=second.pk).update(is_cover=True, order=1)   # and another cover
    self.image('2008-10-01 parijs', 'img-3.jpg')
    out, _err = self.run_import()
    self.assertEqual(Album.objects.count(), 1)
    self.assertEqual(album.photos.count(), 3)
    self.assertEqual(album.cover().pk, second.pk)
    self.assertEqual(album.photos.get(pk=second.pk).order, 1)
    self.assertEqual(album.photos.get(source_path__endswith='img-3.jpg').order, 3)

  def test_same_image_in_two_folders_imported_once(self):
    data = image_bytes(color=(9, 9, 9))
    for folder in ('2008-10-01 parijs', '2008-10-02 parijs again'):
      (self.root / folder).mkdir()
      (self.root / folder / 'same.jpg').write_bytes(data)
    self.run_import()
    self.assertEqual(Photo.objects.count(), 1)

  def test_nested_folders_go_into_the_album(self):
    self.image('2008-10-01 parijs', 'day 2/img.jpg')
    self.run_import()
    self.assertEqual(Album.objects.get().photos.count(), 1)

  def test_hidden_files_and_non_images(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    (self.root / '2008-10-01 parijs' / '.DS_Store').write_bytes(b'junk')
    (self.root / '2008-10-01 parijs' / 'notes.txt').write_text('hello')
    out, _err = self.run_import()
    self.assertEqual(Photo.objects.count(), 1)
    self.assertIn('-', out.splitlines()[1])   # the .txt: one "not an image" mark

  def test_folder_that_does_not_fit_is_skipped(self):
    self.image('holiday', 'img.jpg')
    self.image('2008-10-01 parijs', 'img.jpg')
    out, _err = self.run_import()
    self.assertEqual(Album.objects.count(), 1)
    self.assertIn("skipped: name doesn't fit", out)

  def test_album_option_for_such_a_folder(self):
    album = Album.objects.create(title='Holiday', year=2009, user=self.owner)
    self.image('holiday', 'img.jpg')
    self.run_import(str(self.root / 'holiday'), album=album.slug)
    self.assertEqual(album.photos.count(), 1)

  def test_one_album_folder_directly(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.image('2009-05-02 ponaka---ekko', 'img.jpg')
    self.run_import(str(self.root / '2008-10-01 parijs'))
    self.assertEqual(list(Album.objects.values_list('title', flat=True)), ['Parijs'])

  def test_thumbnails_made(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import()
    self.assertTrue((Path(self.media) / 'thumbs').is_dir())

  def test_no_thumbnails_option(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import(no_thumbnails=True)
    self.assertFalse((Path(self.media) / 'thumbs').exists())

  def test_dry_run_writes_nothing(self):
    self.image('2007-12-21 Sonar --- Sugarfactory', 'img.jpg')
    out, _err = self.run_import(dry_run=True)
    self.assertFalse(Album.objects.exists() or Photo.objects.exists() or Location.objects.exists())
    self.assertIn('2007-12-21 Sonar @ Sugarfactory (new)', out)

  def test_outside_import_root_refused(self):
    elsewhere = Path(tempfile.mkdtemp(prefix='phtchv-test-elsewhere-'))
    self.addCleanup(shutil.rmtree, elsewhere, ignore_errors=True)
    with self.assertRaises(CommandError):
      self.run_import(str(elsewhere))
    with self.assertRaises(CommandError):
      self.run_import(str(self.root / '..'))

  def test_owner_needed_with_several_superusers(self):
    User.objects.create_superuser('second', password='x')
    self.image('2008-10-01 parijs', 'img.jpg')
    with self.assertRaises(CommandError):
      self.run_import()
    self.run_import(user='second')
    self.assertEqual(Photo.objects.get().user.username, 'second')


class ThumbnailsCommandTests(ImportTestCase):
  def test_makes_missing_thumbnails(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import(no_thumbnails=True)
    out = io.StringIO()
    call_command('thumbnails', stdout=out)
    self.assertTrue((Path(self.media) / 'thumbs').is_dir())
    self.assertIn('Thumbnails for 1 photo(s)', out.getvalue())

  def test_unknown_album(self):
    with self.assertRaises(CommandError):
      call_command('thumbnails', album='nope', stdout=io.StringIO())


class PendingTests(ImportTestCase):
  def test_import_pending_counts_new_files_only(self):
    self.image('2008-10-01 parijs', 'img-1.jpg')
    self.run_import(no_thumbnails=True)
    self.image('2008-10-01 parijs', 'img-2.jpg')
    self.image('2009-05-02 ponaka---ekko', 'img.jpg')
    (self.root / '2009-05-02 ponaka---ekko' / 'notes.txt').write_text('not an image')
    out, _err = self.run_import(pending=True)
    self.assertIn('2 file(s) in 2 folder(s)', out)
    self.assertEqual(Photo.objects.count(), 1)   # nothing imported

  def test_import_pending_silent_when_nothing_new(self):
    self.image('2008-10-01 parijs', 'img-1.jpg')
    self.run_import(no_thumbnails=True)
    out, _err = self.run_import(pending=True)
    self.assertEqual(out, '')

  def test_import_pending_silent_without_import_folder(self):
    shutil.rmtree(self.root)
    out, _err = self.run_import(pending=True)
    self.assertEqual(out, '')

  def test_thumbnails_pending(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import(no_thumbnails=True)
    out = io.StringIO()
    call_command('thumbnails', pending=True, stdout=out)
    self.assertIn('1 photo(s) without all thumbnails', out.getvalue())
    self.assertFalse((Path(self.media) / 'thumbs').exists())   # made nothing
    call_command('thumbnails', stdout=io.StringIO())
    out = io.StringIO()
    call_command('thumbnails', pending=True, stdout=out)
    self.assertEqual(out.getvalue(), '')

  def test_changed_size_counts_as_pending(self):
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import()
    with override_settings(PHTCHV_THUMBNAILS={'square': {'geometry': '30x30', 'crop': 'center'}}):
      out = io.StringIO()
      call_command('thumbnails', pending=True, stdout=out)
    self.assertIn('1 photo(s)', out.getvalue())

  def test_generate_raises_on_broken_image(self):
    from .services import thumbnails
    self.image('2008-10-01 parijs', 'img.jpg')
    self.run_import(no_thumbnails=True)
    photo = Photo.objects.get()
    Path(photo.image.path).write_bytes(b'broken')
    with self.assertRaises(Exception):
      thumbnails.generate(photo)
