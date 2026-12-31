"""Importing folders of photos from disk (manage.py import_photos).

One folder is one album; its name says the date, title and location
(folders.py). Images inside, at any depth, go into that album. Safe to run
again: a known image (by hash) is skipped, an album with the same date and
title is reused, the order and cover of photos already there are kept.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from django.db.models import Max

from places.models import Location
from ..models import Album, Photo
from . import folders, images, thumbnails
from .photos import add_photo


@dataclass
class FolderReport:
  folder: str
  album: str = ''
  added: int = 0
  known: int = 0
  not_images: int = 0
  errors: list = field(default_factory=list)
  skipped: str = ''   # why the whole folder was skipped


def inside(path, root):
  """Whether path lies within root (or is it), after resolving links and '..'."""
  path, root = Path(path).resolve(), Path(root).resolve()
  return path == root or root in path.parents


def natural_key(text):
  """'img-2' before 'img-10'."""
  return [int(part) if part.isdigit() else part.lower() for part in re.split(r'(\d+)', str(text))]


def image_files(folder):
  """Candidate files in a folder, at any depth, in natural order - hidden
  files (.DS_Store) and folders left out. Content decides later."""
  return sorted(
    (path for path in Path(folder).rglob('*')
     if path.is_file() and not any(part.startswith('.') for part in path.relative_to(folder).parts)),
    key=lambda path: natural_key(path.relative_to(folder)),
  )


IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp'}


def pending_files(directory):
  """{album folder name: count} of image files (by extension) whose path no
  photo was imported from. A cheap hint, no file is opened: an image
  imported before from elsewhere still counts here, and is skipped as
  known when imported."""
  known = set(Photo.objects.exclude(source_path='').values_list('source_path', flat=True))
  pending = {}
  for folder in album_folders(directory):
    count = sum(
      1 for path in image_files(folder)
      if path.suffix.lower() in IMAGE_EXTENSIONS and str(path) not in known
    )
    if count:
      pending[folder.name] = count
  return pending


def album_folders(directory):
  """The album folders in `directory`: itself when it holds files directly,
  else each folder in it."""
  directory = Path(directory)
  if any(path.is_file() and not path.name.startswith('.') for path in directory.iterdir()):
    return [directory]
  return sorted(
    (path for path in directory.iterdir() if path.is_dir() and not path.name.startswith('.')),
    key=lambda path: natural_key(path.name),
  )


def find_location(name, *, user, status, visibility):
  """A location by name (case aside), made with the import's status and
  visibility when there's none. An existing one is left as it is."""
  location = Location.objects.filter(name__iexact=name).first()
  if location is None:
    location = Location.objects.create(name=name, user=user, status=status, visibility=visibility)
  return location


def find_album(parsed, *, user, status, visibility, location=None):
  """The album with this date and title, or a new one. Returns (album, created)."""
  date = parsed.date
  album = Album.objects.filter(year=date.year, month=date.month, day=date.day, title__iexact=parsed.title).first()
  if album:
    return album, False
  if location is None and parsed.location:
    location = find_location(parsed.location, user=user, status=status, visibility=visibility)
  album = Album.objects.create(
    title=parsed.title, year=date.year, month=date.month, day=date.day,
    location=location, user=user, status=status, visibility=visibility,
  )
  return album, True


def order_new_photos(album, new_photos):
  """New photos after the ones already there: by the time taken when every
  new photo has one, else by file name. Then a cover, if there's none."""
  if not new_photos:
    return
  if all(photo.taken_at for photo in new_photos):
    new_photos = sorted(new_photos, key=lambda photo: (photo.taken_at, natural_key(photo.source_path)))
  else:
    new_photos = sorted(new_photos, key=lambda photo: natural_key(photo.source_path))
  start = (album.photos.exclude(pk__in=[photo.pk for photo in new_photos]).aggregate(Max('order'))['order__max'] or 0) + 1
  for number, photo in enumerate(new_photos, start=start):
    photo.order = number
  Photo.objects.bulk_update(new_photos, ['order'])
  if not album.photos.filter(is_cover=True).exists():
    Photo.objects.filter(pk=album.photos.in_order().values('pk')[:1]).update(is_cover=True)


def import_folder(folder, *, user, status, visibility, album=None, location=None, author=None,
                  dry_run=False, make_thumbnails=True, progress=None):
  """Imports one album folder. Returns its FolderReport.

  Args:
    album: an existing Album to import into - else the folder's name decides.
    location: a Location for a new album, over the folder name's.
    author: the photographer (a user) of the new photos; known ones keep theirs.
    dry_run: read and report, write nothing.
    progress: called with (report, path, outcome) per file - for output.
  """
  folder = Path(folder)
  report = FolderReport(folder=folder.name)
  parsed = folders.parse(folder.name)
  if album is None and parsed is None:
    report.skipped = "name doesn't fit 'YYYY-MM-DD title [--- location]' (use --album)"
    return report
  if album is not None:
    report.album = str(album)
  elif dry_run:
    existing = Album.objects.filter(year=parsed.date.year, month=parsed.date.month, day=parsed.date.day, title__iexact=parsed.title).first()
    where = f' @ {location or parsed.location}' if (location or parsed.location) else ''
    report.album = f'{parsed.date} {parsed.title}{where}' + (' (exists)' if existing else ' (new)')
  else:
    album, _created = find_album(parsed, user=user, status=status, visibility=visibility, location=location)
    report.album = str(album)

  new_photos = []
  for path in image_files(folder):
    outcome = None
    try:
      with path.open('rb') as fileobj:
        if dry_run:
          images.open_image(fileobj)
          known = Photo.objects.filter(sha256=images.sha256_of(fileobj)).exists()
          outcome = 'known' if known else 'added'
        else:
          result = add_photo(album, fileobj, user=user, source_path=path, status=status, visibility=visibility, author=author)
          outcome = 'added' if result.created else 'known'
          if result.created:
            new_photos.append(result.photo)
    except images.NotAnImage:
      outcome = 'not_image'
    except Exception as error:   # one bad file doesn't stop the folder
      outcome = 'error'
      report.errors.append(f'{path.name}: {error}')
    if outcome == 'added':
      report.added += 1
    elif outcome == 'known':
      report.known += 1
    elif outcome == 'not_image':
      report.not_images += 1
    if progress:
      progress(report, path, outcome)

  if not dry_run:
    order_new_photos(album, new_photos)
    if make_thumbnails:
      for photo in new_photos:
        try:
          thumbnails.generate(photo)
        except Exception as error:
          report.errors.append(f'{Path(photo.source_path).name}: thumbnails: {error}')
  return report
