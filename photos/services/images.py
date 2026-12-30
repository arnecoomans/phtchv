"""Image handling, without models: recognise, read, clean and resize.

Everything a stored copy keeps of the original is chosen here: the pixels
(turned upright), the colour profile - never EXIF, so no GPS position,
camera serial or thumbnail of the uncropped original leaves the server.
"""
import datetime
import hashlib
import io
from dataclasses import dataclass

from django.conf import settings
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

# Formats an import accepts, by content (Pillow's format name), not by extension.
ACCEPTED_FORMATS = {'JPEG', 'PNG', 'HEIF', 'WEBP', 'MPO'}   # MPO: some cameras' JPEGs

# EXIF tags (numbers from the EXIF standard).
EXIF_IFD = 0x8769
DATETIME = 0x0132
DATETIME_ORIGINAL = 0x9003
OFFSET_TIME_ORIGINAL = 0x9011
MAKE = 0x010F
MODEL = 0x0110

JPEG_QUALITY = 90


class NotAnImage(ValueError):
  """The file isn't an image in an accepted format."""


@dataclass
class ImageInfo:
  """What the original says about itself."""
  format: str
  taken_at: datetime.datetime | None
  camera: str


@dataclass
class PreparedImage:
  """A clean copy to store: upright, no EXIF."""
  content: bytes
  extension: str
  width: int
  height: int


def sha256_of(fileobj, chunk_size=1 << 20):
  """The SHA-256 of a file's bytes, read in chunks; leaves it at the start."""
  fileobj.seek(0)
  digest = hashlib.sha256()
  for chunk in iter(lambda: fileobj.read(chunk_size), b''):
    digest.update(chunk)
  fileobj.seek(0)
  return digest.hexdigest()


def open_image(fileobj):
  """Opens an image, checking it's one we accept.

  Raises:
    NotAnImage: for anything else - a text file named .jpg, a GIF, a broken file.
  """
  fileobj.seek(0)
  try:
    image = Image.open(fileobj)
    image.load()
  except (UnidentifiedImageError, OSError, SyntaxError) as error:
    raise NotAnImage(str(error)) from error
  if image.format not in ACCEPTED_FORMATS:
    raise NotAnImage(f'{image.format} is not accepted')
  return image


def _parse_exif_datetime(value, offset=None):
  """'2008:10:17 13:53:42' -> aware datetime. Without an offset the camera's
  clock is taken as the site's time zone - cameras rarely store one."""
  try:
    moment = datetime.datetime.strptime(str(value).strip().rstrip('\x00'), '%Y:%m:%d %H:%M:%S')
  except (TypeError, ValueError):
    return None
  if offset:
    try:
      return datetime.datetime.fromisoformat(f'{moment.isoformat()}{str(offset).strip()}')
    except ValueError:
      pass
  return timezone.make_aware(moment, timezone.get_default_timezone())


def read_info(image):
  """Format, when it was taken and with what camera - from EXIF, when there is any."""
  exif = image.getexif()
  details = exif.get_ifd(EXIF_IFD)
  taken_at = _parse_exif_datetime(details.get(DATETIME_ORIGINAL), details.get(OFFSET_TIME_ORIGINAL))
  if taken_at is None:
    taken_at = _parse_exif_datetime(exif.get(DATETIME))
  make = str(exif.get(MAKE, '')).strip().rstrip('\x00')
  model = str(exif.get(MODEL, '')).strip().rstrip('\x00')
  # "NIKON CORPORATION" + "NIKON D80": the model alone says it.
  camera = model if model.split(' ')[0].lower() in make.lower() else f'{make} {model}'.strip()
  return ImageInfo(format=image.format, taken_at=taken_at, camera=camera[:128])


def prepare(image):
  """A copy to store: turned upright by its EXIF orientation, saved without
  EXIF; PNG stays PNG (transparency), everything else becomes JPEG (HEIC
  too: browsers can't show it)."""
  icc_profile = image.info.get('icc_profile')
  upright = ImageOps.exif_transpose(image)
  buffer = io.BytesIO()
  if image.format == 'PNG':
    upright.save(buffer, 'PNG', icc_profile=icc_profile)
    extension = '.png'
  else:
    if upright.mode not in ('RGB', 'L'):
      upright = upright.convert('RGB')
    upright.save(buffer, 'JPEG', quality=JPEG_QUALITY, optimize=True, icc_profile=icc_profile)
    extension = '.jpg'
  return PreparedImage(content=buffer.getvalue(), extension=extension, width=upright.width, height=upright.height)


def thumbnail_sizes():
  """{name: (width, height, crop)} from settings.PHTCHV_THUMBNAILS."""
  return getattr(settings, 'PHTCHV_THUMBNAILS', {})


def resize(image, width, height, crop):
  """A JPEG of at most width x height: cropped to exactly that (centered)
  when crop, else fitted within it - never enlarged."""
  image = image if image.mode in ('RGB', 'L') else image.convert('RGB')
  if crop:
    result = ImageOps.fit(image, (min(width, image.width), min(height, image.height)), Image.Resampling.LANCZOS)
  else:
    result = image.copy()
    result.thumbnail((width, height), Image.Resampling.LANCZOS)
  buffer = io.BytesIO()
  result.save(buffer, 'JPEG', quality=85, optimize=True)
  return buffer.getvalue()
