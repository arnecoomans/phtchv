"""Thumbnails: sorl, at the named sizes in settings.PHTCHV_THUMBNAILS."""
from django.conf import settings
from sorl.thumbnail import default
from sorl.thumbnail import delete as sorl_delete
from sorl.thumbnail import get_thumbnail
from sorl.thumbnail.conf import defaults as sorl_defaults
from sorl.thumbnail.conf import settings as sorl_settings
from sorl.thumbnail.images import ImageFile


def presets():
  """{name: {'geometry': ..., **options}}."""
  return getattr(settings, 'PHTCHV_THUMBNAILS', {})


def _geometry_and_options(size):
  options = dict(presets()[size])
  return options.pop('geometry'), options


def thumbnail(photo, size):
  """The sorl thumbnail of a photo at a named size; made if it isn't yet.

  Raises:
    KeyError: for a size that isn't in PHTCHV_THUMBNAILS.
  """
  geometry, options = _geometry_and_options(size)
  return get_thumbnail(photo.image, geometry, **options)


def generate(photo, force=False):
  """Makes every size of a photo's thumbnails - ahead of the first view.

  Args:
    force: throw away the existing ones first.

  Returns:
    The number of sizes made or confirmed.

  Raises:
    Exception: when the image can't be read (sorl would otherwise hide it).
  """
  if force:
    sorl_delete(photo.image, delete_file=False)
  for size in presets():
    geometry, options = _geometry_and_options(size)
    get_thumbnail(photo.image, geometry, raise_errors=True, **options)
  return len(presets())


def is_made(photo, size):
  """Whether this size of the photo's thumbnail exists - without making it.

  sorl has no public call for this: its name is worked out as
  ThumbnailBackend.get_thumbnail() does (sorl/thumbnail/base.py), so a
  changed preset counts as not made (its options make another name).
  """
  geometry, options = _geometry_and_options(size)
  backend = default.backend
  source = ImageFile(photo.image)
  if sorl_settings.THUMBNAIL_PRESERVE_FORMAT:
    options.setdefault('format', backend._get_format(source))
  for key, value in backend.default_options.items():
    options.setdefault(key, value)
  for key, attr in backend.extra_options:
    value = getattr(sorl_settings, attr)
    if value != getattr(sorl_defaults, attr):
      options.setdefault(key, value)
  name = backend._get_thumbnail_filename(source, geometry, options)
  return default.storage.exists(name)


def missing(photos):
  """The photos among these with at least one size not made."""
  return [photo for photo in photos if not all(is_made(photo, size) for size in presets())]


def delete_all(photo):
  """The photo's thumbnails, their records, and the stored image itself."""
  if photo.image:
    sorl_delete(photo.image, delete_file=True)
