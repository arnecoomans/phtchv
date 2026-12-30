"""Small generated images for tests - never real photos."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def image_bytes(width=40, height=30, color=(200, 30, 90), format='JPEG', exif=None):
  """An image in `format`. exif: {'orientation': 6, 'taken': '2008:10:17 13:53:42',
  'make': 'NIKON CORPORATION', 'model': 'NIKON D80', 'gps': True}."""
  image = Image.new('RGB', (width, height), color)
  buffer = io.BytesIO()
  options = {}
  if exif:
    data = image.getexif()
    if 'orientation' in exif:
      data[0x0112] = exif['orientation']
    if 'make' in exif:
      data[0x010F] = exif['make']
    if 'model' in exif:
      data[0x0110] = exif['model']
    if 'taken' in exif:
      data.get_ifd(0x8769)[0x9003] = exif['taken']
    if exif.get('gps'):
      data.get_ifd(0x8825).update({1: 'N', 2: (52.0, 22.0, 0.0), 3: 'E', 4: (4.0, 53.0, 0.0)})
    options['exif'] = data.tobytes()
  image.save(buffer, format, **options)
  return buffer.getvalue()


def jpeg_bytes(**kwargs):
  return image_bytes(**kwargs)


def jpeg_file(name='test.jpg', **kwargs):
  return SimpleUploadedFile(name, jpeg_bytes(**kwargs), content_type='image/jpeg')
