"""Changes made while curating: who's in a photo, which is the cover,
the status or visibility of all photos in an album at once."""
from django.contrib.admin.models import ADDITION, LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext as _

from people.models import Person
from ..models import Appearance, Photo


def set_cover(photo):
  """Makes `photo` its album's cover - the one before stops being it."""
  with transaction.atomic():
    Photo.objects.filter(album=photo.album_id, is_cover=True).exclude(pk=photo.pk).update(is_cover=False)
    Photo.objects.filter(pk=photo.pk).update(is_cover=True)
  photo.is_cover = True


def bulk_photo_choices():
  """{field: [(value, label)]} - what all of an album's photos can be set to
  at once. Deleting goes one by one. Labels from the fields' choices (level
  'f' as the site calls it)."""
  def choices(field):
    return [(value, str(label)) for value, label in Photo._meta.get_field(field).flatchoices]
  return {
    'status': [choice for choice in choices('status') if choice[0] != Photo.Status.DELETED],
    'visibility': choices('visibility'),
  }


def bulk_photo_state(album):
  """[(field, [{value, label, count, changes}])] for the album page: per
  value, how many of the album's photos (deleted ones left out) have it
  now, and how many setting all to it would change."""
  photos = album.photos.exclude(status=Photo.Status.DELETED)
  total = photos.count()
  state = []
  for field, choices in bulk_photo_choices().items():
    counts = dict(photos.values_list(field).annotate(n=Count('pk')).values_list(field, 'n'))
    state.append((field, [
      {'value': value, 'label': label, 'count': counts.get(value, 0), 'changes': total - counts.get(value, 0)}
      for value, label in choices
    ]))
  return state


def photos_to_change(album, field, value):
  """The album's photos that setting all to `value` would change - deleted
  photos left out: those are on their way to housekeeping."""
  return album.photos.exclude(status=Photo.Status.DELETED).exclude(**{field: value})


def set_photos(album, field, value):
  """Sets `field` (status or visibility) of all the album's photos, but
  deleted ones, to `value`.

  Raises:
    ValidationError: for a field or value not in bulk_photo_choices().

  Returns:
    (number of photos changed, the value's label).
  """
  label = dict(bulk_photo_choices().get(field, [])).get(value)
  if label is None:
    raise ValidationError(_("That can't be set for all photos at once."))
  count = photos_to_change(album, field, value).update(**{field: value, 'date_modified': timezone.now()})
  return count, label


def person_for(request, token=None, name=None):
  """The person to tag: one the viewer may see, by token - or, by name, the
  visible one called that, else a new one (needs people.add_person).

  Returns:
    (person, created).
  """
  visible = Person.objects.visible_to(request)
  if token:
    person = visible.filter(token=token).first()
    if person is None:
      raise ValidationError(_("That wasn't found."))
    return person, False
  name = (name or '').strip()
  if not name:
    raise ValidationError(_("That wasn't found."))
  existing = visible.filter(name__iexact=name).first()
  if existing:
    return existing, False
  if not request.user.has_perm('people.add_person'):
    raise PermissionDenied(_("You may not add someone new."))
  person = Person.objects.create(name=name, user=request.user, status=Person.Status.PUBLISHED)
  LogEntry.objects.log_actions(request.user.pk, [person], ADDITION, change_message="Created while tagging", single_object=True)
  return person, True


def tag_person(photo, person, user):
  """Records that `person` is in `photo`.

  Raises:
    ValidationError: when they're tagged already.
  """
  appearance, created = Appearance.objects.get_or_create(photo=photo, person=person, defaults={'user': user})
  if not created:
    raise ValidationError(_("%(person)s is tagged already.") % {'person': person})
  return appearance


def author_for(request, token):
  """The photographer to set: a person the viewer may see, by token, who
  has an account - the account is what's stored (Photo.author). No new
  person by name: a photographer needs an account.

  Raises:
    ValidationError: not found, or no account.

  Returns:
    (person, account).
  """
  person = Person.objects.visible_to(request).filter(token=token).select_related('account').first() if token else None
  if person is None:
    raise ValidationError(_("That wasn't found."))
  if person.account is None:
    raise ValidationError(_("%(person)s has no account: link one first (the person's Account, in the admin).") % {'person': person})
  return person, person.account


MAX_SELECTED = 1000   # bounds one request


def tag_photos(album, request, tokens, kind, token=None, name=None):
  """Tags the album's photos `tokens` (those the viewer may see, deleted
  ones left out) with one person (kind 'person', as person_for), one tag
  (kind 'tag': a visible one by token, or by name - made when the photos'
  tags relation allows it) or a photographer (kind 'author', as
  author_for - replacing another). Already tagged: skipped.

  Raises:
    ValidationError: no photos, too many, or an unknown kind.

  Returns:
    (the person or tag, number of photos newly tagged, number already tagged).
  """
  tokens = [value for value in tokens if value][:MAX_SELECTED + 1]
  if len(tokens) > MAX_SELECTED:
    raise ValidationError(_("Select at most %(count)s photos at once.") % {'count': MAX_SELECTED})
  photos = list(album.photos.visible_to(request).exclude(status=Photo.Status.DELETED).filter(token__in=tokens))
  if not photos:
    raise ValidationError(_("Select one or more photos first."))
  if kind == 'author':
    obj, account = author_for(request, token)
    changed = [photo.pk for photo in photos if photo.author_id != account.pk]
    Photo.objects.filter(pk__in=changed).update(author=account, date_modified=timezone.now())
    return obj, len(changed), len(photos) - len(changed)
  if kind == 'person':
    obj, _created = person_for(request, token=token, name=name)
    through, field = Appearance, 'person'
    known = set(Appearance.objects.filter(person=obj, photo__in=photos).values_list('photo', flat=True))
    rows = [Appearance(photo=photo, person=obj, user=request.user) for photo in photos if photo.pk not in known]
  elif kind == 'tag':
    # The photos' own tags relation (EditableRelationsMixin): who may see
    # or make which tag is decided there, as for one photo.
    manager, config = photos[0]._relation('tags')
    obj = photos[0]._related(manager, request, token) if token else photos[0]._create_related(manager, config, request, name)
    through = Photo.tags.through
    known = set(through.objects.filter(tag=obj, photo__in=photos).values_list('photo', flat=True))
    rows = [through(photo=photo, tag=obj) for photo in photos if photo.pk not in known]
  else:
    raise ValidationError(_("That can't be added to photos."))
  through.objects.bulk_create(rows, ignore_conflicts=True)
  return obj, len(rows), len(known)


def untag_person(photo, person_token):
  deleted, _rows = Appearance.objects.filter(photo=photo, person__token=person_token or '').delete()
  if not deleted:
    raise ValidationError(_("That isn't tagged."))
