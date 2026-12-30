import io
import shutil
import tempfile
import zoneinfo

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.test import TestCase, TransactionTestCase, override_settings
from PIL import Image

from core.testing.images import image_bytes
from .models import Album, Photo
from .services import images
from .services.photos import add_photo, thumbnail_name

User = get_user_model()
SIZES = {'square': (20, 20, True), 'large': (50, 50, False)}


def as_file(data):
  return io.BytesIO(data)


class ImageTests(TestCase):
  """images.py: no models, no storage."""

  def test_recognised_by_content_not_name(self):
    self.assertEqual(images.open_image(as_file(image_bytes())).format, 'JPEG')
    self.assertEqual(images.open_image(as_file(image_bytes(format='PNG'))).format, 'PNG')

  def test_heic_accepted(self):
    self.assertEqual(images.open_image(as_file(image_bytes(format='HEIF'))).format, 'HEIF')

  def test_not_an_image(self):
    with self.assertRaises(images.NotAnImage):
      images.open_image(as_file(b'not an image at all'))

  def test_gif_not_accepted(self):
    with self.assertRaises(images.NotAnImage):
      images.open_image(as_file(image_bytes(format='GIF')))

  def test_reads_date_and_camera(self):
    image = images.open_image(as_file(image_bytes(exif={
      'taken': '2008:10:17 13:53:42', 'make': 'NIKON CORPORATION', 'model': 'NIKON D80',
    })))
    info = images.read_info(image)
    self.assertEqual(info.camera, 'NIKON D80')
    amsterdam = info.taken_at.astimezone(zoneinfo.ZoneInfo('Europe/Amsterdam'))
    self.assertEqual((amsterdam.year, amsterdam.month, amsterdam.day, amsterdam.hour), (2008, 10, 17, 13))

  def test_make_and_model_combined_when_model_lacks_make(self):
    image = images.open_image(as_file(image_bytes(exif={'make': 'Canon', 'model': 'PowerShot G9'})))
    self.assertEqual(images.read_info(image).camera, 'Canon PowerShot G9')

  def test_no_exif(self):
    info = images.read_info(images.open_image(as_file(image_bytes())))
    self.assertEqual((info.taken_at, info.camera), (None, ''))

  def test_turned_upright(self):
    """Orientation 6: stored sideways, shown turned 90 degrees."""
    image = images.open_image(as_file(image_bytes(width=40, height=30, exif={'orientation': 6})))
    prepared = images.prepare(image)
    self.assertEqual((prepared.width, prepared.height), (30, 40))

  def test_exif_stripped(self):
    image = images.open_image(as_file(image_bytes(exif={'gps': True, 'model': 'NIKON D80', 'taken': '2008:10:17 13:53:42'})))
    stored = Image.open(as_file(images.prepare(image).content))
    self.assertEqual(dict(stored.getexif()), {})
    self.assertNotIn('exif', stored.info)

  def test_heic_becomes_jpeg_png_stays_png(self):
    heic = images.prepare(images.open_image(as_file(image_bytes(format='HEIF'))))
    png = images.prepare(images.open_image(as_file(image_bytes(format='PNG'))))
    self.assertEqual((heic.extension, png.extension), ('.jpg', '.png'))
    self.assertEqual(Image.open(as_file(heic.content)).format, 'JPEG')

  def test_resize_crop_and_fit(self):
    image = Image.new('RGB', (400, 200))
    self.assertEqual(Image.open(as_file(images.resize(image, 100, 100, True))).size, (100, 100))
    self.assertEqual(Image.open(as_file(images.resize(image, 100, 100, False))).size, (100, 50))

  def test_resize_never_enlarges(self):
    image = Image.new('RGB', (40, 30))
    self.assertEqual(Image.open(as_file(images.resize(image, 100, 100, False))).size, (40, 30))

  def test_sha256_leaves_file_at_start(self):
    fileobj = as_file(b'abc')
    self.assertEqual(images.sha256_of(fileobj), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    self.assertEqual(fileobj.tell(), 0)


class MediaMixin:
  def setUp(self):
    super().setUp()
    self.media = tempfile.mkdtemp(prefix='phtchv-test-media-')
    override = override_settings(MEDIA_ROOT=self.media, PHTCHV_THUMBNAILS=SIZES)
    override.enable()
    self.addCleanup(override.disable)
    self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
    self.owner = User.objects.create_user('owner')
    self.album = Album.objects.create(title='Parijs', year=2008, user=self.owner)


class AddPhotoTests(MediaMixin, TestCase):
  def add(self, data, **kwargs):
    return add_photo(self.album, as_file(data), user=self.owner, **kwargs)

  def test_adds_clean_copy_with_details(self):
    result = self.add(
      image_bytes(width=40, height=30, exif={'orientation': 6, 'model': 'NIKON D80', 'taken': '2008:10:17 13:53:42', 'gps': True}),
      source_path='/import/2008-10-01 parijs/DSC_1813.JPG', status='p',
    )
    photo = result.photo
    self.assertTrue(result.created)
    self.assertEqual((photo.width, photo.height), (30, 40))
    self.assertEqual(photo.camera, 'NIKON D80')
    self.assertIsNotNone(photo.taken_at)
    self.assertEqual(photo.status, 'p')
    self.assertTrue(photo.source_path.endswith('DSC_1813.JPG'))
    with photo.image.open('rb') as stored:
      self.assertEqual(dict(Image.open(stored).getexif()), {})

  def test_hash_is_of_the_original(self):
    data = image_bytes()
    photo = self.add(data).photo
    self.assertEqual(photo.sha256, images.sha256_of(as_file(data)))

  def test_same_image_twice_returns_the_first(self):
    data = image_bytes()
    first = self.add(data)
    second = self.add(data)
    self.assertFalse(second.created)
    self.assertEqual(second.photo, first.photo)
    self.assertEqual(Photo.objects.count(), 1)

  def test_thumbnails_made(self):
    photo = self.add(image_bytes(width=200, height=100)).photo
    with default_storage.open(thumbnail_name(photo, 'square')) as square:
      self.assertEqual(Image.open(square).size, (20, 20))
    with default_storage.open(thumbnail_name(photo, 'large')) as large:
      self.assertEqual(Image.open(large).size, (50, 25))

  def test_not_an_image_adds_nothing(self):
    with self.assertRaises(images.NotAnImage):
      self.add(b'just text')
    self.assertFalse(Photo.objects.exists())


class DeleteFilesTests(MediaMixin, TransactionTestCase):
  """on_commit needs a real commit: TransactionTestCase."""

  def test_deleting_photo_deletes_its_files(self):
    photo = add_photo(self.album, as_file(image_bytes()), user=self.owner).photo
    names = [photo.image.name, thumbnail_name(photo, 'square'), thumbnail_name(photo, 'large')]
    self.assertTrue(all(default_storage.exists(name) for name in names))
    photo.delete()
    self.assertFalse(any(default_storage.exists(name) for name in names))

  def test_status_deleted_keeps_files(self):
    photo = add_photo(self.album, as_file(image_bytes()), user=self.owner).photo
    photo.status = Photo.Status.DELETED
    photo.save()
    self.assertTrue(default_storage.exists(photo.image.name))
