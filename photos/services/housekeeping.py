"""Housekeeping: what deleting and importing leave behind.

Status "deleted" (x) hides a row from everyone but keeps it, and its
files: it can still be restored in the admin. After a while that's just
weight. Here: finding it, and removing it for good - with the files (a
photo's post_delete signal), the comments on it, and sorl's records of
thumbnails that are gone. Also files no photo uses, and photos whose file
is missing.

Reports are safe; only purge_*() and delete_*() remove anything.
"""
import datetime
from pathlib import Path

from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone

from core.models import Comment, Tag
from people.models import Person, PersonGroup
from places.models import Location
from ..models import Album, Photo

# Purged in this order: what hangs from something goes before it.
DELETABLE = [Comment, Photo, Album, Person, PersonGroup, Tag, Location]


def deleted_rows():
  """{model: queryset} of rows with status deleted, newest deletion first."""
  return {
    model: model.objects.filter(status=model.Status.DELETED).order_by('-date_modified')
    for model in DELETABLE
  }


def purge_deleted():
  """Removes those rows for good, with what hangs from them.

  A location or tag with others below it (PROTECT) stays - reported as
  skipped; purge it again after its children.

  Returns:
    ({model verbose name plural: count}, [skipped rows]).
  """
  removed, skipped = {}, []
  for model, rows in deleted_rows().items():
    count = 0
    for row in rows.iterator():
      try:
        with transaction.atomic():
          remove_comments_on(row)
          row.delete()   # a photo's files go on commit (photos/signals.py)
        count += 1
      except ProtectedError:
        skipped.append(row)
    if count:
      removed[str(model._meta.verbose_name_plural)] = count
  return removed, skipped


def remove_comments_on(row):
  """The comments on a row. Commentable models (CommentableMixin) take
  theirs along anyway; this covers the others (a tag)."""
  if isinstance(row, Comment):
    return 0
  content_type = ContentType.objects.get_for_model(row)
  deleted, _rows = Comment.objects.filter(target_content_type=content_type, target_id=row.pk).delete()
  return deleted


def orphan_comments():
  """Comments whose target is gone - one without CommentableMixin, deleted
  some other way (the admin)."""
  orphans = []
  for content_type in ContentType.objects.filter(pk__in=Comment.objects.values('target_content_type')):
    model = content_type.model_class()
    comments = Comment.objects.filter(target_content_type=content_type)
    if model is None:
      orphans.extend(comments.values_list('pk', flat=True))
      continue
    existing = model._default_manager.filter(pk__in=comments.values('target_id')).values('pk')
    orphans.extend(comments.exclude(target_id__in=existing).values_list('pk', flat=True))
  return Comment.objects.filter(pk__in=orphans)


def missing_files():
  """Photos whose stored image isn't there - a restore without media, a
  file removed by hand. Report only: what's right depends on why."""
  return [photo for photo in Photo.objects.select_related('album').iterator() if not photo.image or not default_storage.exists(photo.image.name)]


def orphan_files(min_age=datetime.timedelta(days=1)):
  """Files in photos/ that no photo uses - left by an import that broke off.
  Only older than min_age: not a file an import is writing right now."""
  root = Path(default_storage.path('photos'))
  if not root.is_dir():
    return []
  used = set(Photo.objects.exclude(image='').values_list('image', flat=True))
  before = (timezone.now() - min_age).timestamp()
  orphans = []
  for path in root.rglob('*'):
    if path.is_file() and path.stat().st_mtime < before:
      name = path.relative_to(default_storage.path('')).as_posix()
      if name not in used:
        orphans.append(name)
  return sorted(orphans)


def delete_files(names):
  for name in names:
    default_storage.delete(name)
  return len(names)


def empty_albums():
  """Albums without any photo - a folder that held none, or all purged."""
  return Album.objects.exclude(status=Album.Status.DELETED).filter(photos__isnull=True)


def cleanup_thumbnail_records():
  """sorl's records of thumbnails (and sources) whose file is gone."""
  from sorl.thumbnail import default
  default.kvstore.cleanup()
