"""Adding a photo to an album, and keeping its files in step with it."""
from dataclasses import dataclass

from django.core.files.base import ContentFile

from ..models import Photo
from . import images, thumbnails


@dataclass
class AddResult:
  photo: Photo
  created: bool


def delete_files(photo):
  """The stored image and its thumbnails - when the photo is deleted for good."""
  thumbnails.delete_all(photo)


def add_photo(album, fileobj, *, user, source_path='', **fields):
  """Adds an image file to an album: a clean copy and its details.
  Thumbnails: thumbnails.generate(photo) after, or on first view.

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
  photo.save()
  return AddResult(photo, True)
