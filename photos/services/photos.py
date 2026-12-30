"""Adding a photo to an album, and keeping its files in step with it."""
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from ..models import Photo
from . import images


@dataclass
class AddResult:
  photo: Photo
  created: bool


def thumbnail_name(photo, size):
  """thumbs/<size>/<ab>/<token>.jpg - next to, not inside, the photos/ tree."""
  return f'thumbs/{size}/{photo.token[:2]}/{photo.token}.jpg'


def make_thumbnails(photo):
  """(Re)writes every size in settings.PHTCHV_THUMBNAILS from the stored image."""
  with photo.image.open('rb') as stored:
    image = images.open_image(stored)
    image.load()
  for size, (width, height, crop) in images.thumbnail_sizes().items():
    name = thumbnail_name(photo, size)
    default_storage.delete(name)   # save() would pick another name if it existed
    default_storage.save(name, ContentFile(images.resize(image, width, height, crop)))


def delete_files(photo):
  """The stored image and its thumbnails - when the photo is deleted for good."""
  for size in images.thumbnail_sizes():
    default_storage.delete(thumbnail_name(photo, size))
  if photo.image:
    photo.image.storage.delete(photo.image.name)


def add_photo(album, fileobj, *, user, source_path='', **fields):
  """Adds an image file to an album: a clean copy, its details, thumbnails.

  The same image (by hash of the original) is never added twice: the photo
  that has it is returned instead, wherever it is.

  Args:
    album: the Album it goes into.
    fileobj: the original, opened in binary mode.
    user: who adds it (its owner).
    source_path: where the original came from, for the record.
    **fields: other Photo fields - status, visibility, order, caption.

  Returns:
    AddResult(photo, created).

  Raises:
    images.NotAnImage: when the file isn't an accepted image.
  """
  sha256 = images.sha256_of(fileobj)
  existing = Photo.objects.filter(sha256=sha256).first()
  if existing:
    return AddResult(existing, False)
  original = images.open_image(fileobj)
  info = images.read_info(original)
  prepared = images.prepare(original)
  photo = Photo(
    album=album, user=user, sha256=sha256, source_path=str(source_path),
    taken_at=info.taken_at, camera=info.camera, **fields,
  )
  photo.image = ContentFile(prepared.content, name=f'image{prepared.extension}')
  with transaction.atomic():
    photo.save()
    # No half photo on failure: the row goes (rollback), and so does the file.
    try:
      make_thumbnails(photo)
    except Exception:
      delete_files(photo)
      raise
  return AddResult(photo, True)
