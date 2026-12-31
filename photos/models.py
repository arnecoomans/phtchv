import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from django.urls import reverse

from django.contrib import messages
from django.utils.translation import gettext, ngettext

from cmnsd.api.registry import api_action, api_model
from cmnsd.edit.log import log_change
from cmnsd.edit.mode import require_can_edit
from cmnsd.models.access import filter_accessible
from cmnsd.models.mixins import (
  TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin, PartialDateMixin,
  EditableRelationsMixin,
)

from core.models import CommentableMixin


class AlbumQuerySet(models.QuerySet):
  def visible_to(self, request):
    """The albums this viewer may see (cmnsd status + visibility)."""
    return filter_accessible(self, request)

  def with_cover(self, request):
    """Annotates cover_token and cover_status (the cover if this viewer may
    see it, else the first photo they may see) and photo_count (the photos
    they may see) - one query for a whole list."""
    photos = Photo.objects.visible_to(request).filter(album=models.OuterRef('pk'))
    cover = photos.order_by('-is_cover', 'order', 'taken_at', 'pk')
    return self.annotate(
      cover_token=models.Subquery(cover.values('token')[:1]),
      cover_status=models.Subquery(cover.values('status')[:1]),
      photo_count=models.Subquery(
        photos.order_by().values('album').annotate(count=models.Count('pk')).values('count')[:1],
        output_field=models.IntegerField(),
      ),
    )


@api_model(search_fields=['title', 'description'])
class Album(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
            PartialDateMixin, EditableRelationsMixin, CommentableMixin, models.Model):
  """One occasion: a date, a location, a set of photos. What a site calls
  it comes from PHTCHV_TERMS['album'] (N8: event).

  The date is partial (PartialDateMixin): "2008", "2008-10" or a full day.
  `end_date` for an occasion over more days. The people in an album follow
  from its photos (people()), they're not stored.
  """

  title = models.CharField(max_length=255, verbose_name=_('title'))
  description = models.TextField(blank=True, verbose_name=_('description'))
  end_date = models.DateField(
    null=True, blank=True, verbose_name=_('end date'),
    help_text=_("The last day, for an occasion over more days"),
  )
  location = models.ForeignKey(
    'places.Location', null=True, blank=True, on_delete=models.SET_NULL,
    related_name='albums', verbose_name=_('location'),
  )
  groups = models.ManyToManyField(
    'people.PersonGroup', blank=True, related_name='albums', verbose_name=_('groups'),
    help_text=_("Organisers, series, acts"),
  )
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='albums', verbose_name=_('tags'))

  objects = AlbumQuerySet.as_manager()

  # Edit mode: the page's blocks (album/blocks/<name>.html) and their forms.
  api_edit_forms = {
    'title': 'photos.forms.AlbumTitleForm',
    'date': 'photos.forms.AlbumDateForm',
    'location': 'photos.forms.AlbumLocationForm',
    'description': 'photos.forms.AlbumDescriptionForm',
    'status': 'photos.forms.AlbumStatusForm',
    'visibility': 'photos.forms.AlbumVisibilityForm',
  }
  # Edit mode: linked on the page (EditableRelationsMixin); a name without a
  # match makes a new, published one.
  api_editable_relations = {
    'groups': {'create': {'status': 'p'}},
    'tags': {'create': {'status': 'p'}},
  }

  class Meta:
    ordering = ['-year', '-month', '-day', 'title']
    verbose_name = _('album')
    verbose_name_plural = _('albums')

  def __str__(self):
    date = self.partial_date_display()
    return f'{date} {self.title}' if date else self.title

  def get_slug_source(self):
    return f'{self.year or ""} {self.title}'

  def get_absolute_url(self):
    return reverse('photos:album_detail', kwargs={'token': self.token, 'slug': self.slug})

  def clean(self):
    super().clean()
    start = self.as_date()
    if self.end_date and start and self.end_date < start:
      raise ValidationError({'end_date': _("The end date can't be before the start.")})

  @property
  def looks_unpublished(self):
    """Draft or revoked - the album, or the photo on its card (with_cover):
    shown in gray to the few who see it."""
    return self.needs_attention or getattr(self, 'cover_status', None) in (StatusMixin.Status.CONCEPT, StatusMixin.Status.REVOKED)

  @api_action()
  def tag_photos(self, request, data):
    """data: {photos: "token,token,...", kind: person|tag|author, token | name} -
    one person or tag on the selected photos of this album, or their
    photographer (by token only: a person with an account)."""
    from .services.curation import tag_photos
    require_can_edit(self, request)
    obj, added, known = tag_photos(
      self, request, str(data.get('photos', '')).split(','), data.get('kind'),
      token=data.get('token'), name=data.get('name'),
    )
    log_change(request, self, f"{obj} on {added} photo(s)")
    text = ngettext("%(object)s added to %(count)s photo.", "%(object)s added to %(count)s photos.", added) % {'object': obj, 'count': added}
    if known:
      text += ' ' + ngettext("%(count)s had it already.", "%(count)s had it already.", known) % {'count': known}
    messages.success(request, text)
    return {'object': obj, 'added': added}

  @api_action()
  def set_photos(self, request, data):
    """data: {status: c/p/r} or {visibility: p/c/f/q} - for all this album's
    photos (deleted ones stay deleted)."""
    from .services.curation import set_photos
    require_can_edit(self, request)
    field = 'status' if 'status' in data else 'visibility'
    count, label = set_photos(self, field, data.get(field))
    log_change(request, self, f"All photos, {field}: {label} ({count})")
    messages.success(request, ngettext(
      "%(count)s photo set to %(value)s.", "%(count)s photos set to %(value)s.", count,
    ) % {'count': count, 'value': label.lower()})
    return {'album': self}

  def people(self, request):
    """The people in this album's photos that this viewer may see - photos
    they may see too."""
    from people.models import Person
    photos = Photo.objects.filter(album=self).visible_to(request)
    return Person.objects.visible_to(request).filter(appearances__photo__in=photos).distinct()

  def cover(self):
    """Its cover photo, or None. Not checked for the viewer: use within a
    page that already checked."""
    return self.photos.filter(is_cover=True).first()


def photo_upload_to(photo, filename):
  """photos/<first 2 of the token>/<token>.<ext>: unguessable, never the
  original name, and no folder with tens of thousands of files."""
  extension = os.path.splitext(filename)[1].lower() or '.jpg'
  return f'photos/{photo.token[:2]}/{photo.token}{extension}'


class PhotoQuerySet(models.QuerySet):
  def visible_to(self, request):
    """The photos this viewer may see: the photo AND its album - a photo
    in a hidden album stays hidden, whatever its own settings."""
    albums = Album.objects.visible_to(request)
    return filter_accessible(self, request).filter(album__in=albums)

  def in_order(self):
    return self.order_by('order', 'taken_at', 'pk')


@api_model(search_fields=['caption'])
class Photo(TimestampMixin, TokenMixin, StatusMixin, OwnershipMixin, VisibilityMixin, EditableRelationsMixin,
            CommentableMixin, models.Model):
  """One image in an album. Found by its token, no slug.

  `source_path` (where it was imported from) is never exposed: cmnsd's API
  only shows fields marked @api_field.
  """

  album = models.ForeignKey(Album, on_delete=models.CASCADE, related_name='photos', verbose_name=_('album'))
  image = models.ImageField(
    upload_to=photo_upload_to, width_field='width', height_field='height', verbose_name=_('image'),
  )
  width = models.PositiveIntegerField(null=True, blank=True, editable=False)
  height = models.PositiveIntegerField(null=True, blank=True, editable=False)
  sha256 = models.CharField(
    max_length=64, unique=True, editable=False,
    help_text=_("The original file's hash: the same image isn't imported twice"),
  )
  source_path = models.CharField(max_length=1024, blank=True, editable=False)

  caption = models.TextField(blank=True, verbose_name=_('caption'))
  taken_at = models.DateTimeField(null=True, blank=True, verbose_name=_('taken at'), help_text=_("From the camera, if it said"))
  camera = models.CharField(max_length=128, blank=True, verbose_name=_('camera'))
  # Who took it: a user (an act, not a description), shown as that user's
  # person (Person.account) to whoever may see that person. Not `user`,
  # which is who added the photo.
  author = models.ForeignKey(
    settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
    related_name='photos_authored', verbose_name=_('photographer'),
    help_text=_("Who took it - shown as their person"),
  )
  location = models.ForeignKey(
    'places.Location', null=True, blank=True, on_delete=models.SET_NULL,
    related_name='photos', verbose_name=_('location'),
    help_text=_("Only when it differs from the album's"),
  )
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='photos', verbose_name=_('tags'))
  order = models.PositiveIntegerField(default=0, verbose_name=_('order'))
  is_cover = models.BooleanField(default=False, verbose_name=_('cover'))

  objects = PhotoQuerySet.as_manager()

  api_edit_forms = {
    'caption': 'photos.forms.PhotoCaptionForm',
    'location': 'photos.forms.PhotoLocationForm',
    'status': 'photos.forms.PhotoStatusForm',
    'visibility': 'photos.forms.PhotoVisibilityForm',
  }
  api_editable_relations = {
    'tags': {'create': {'status': 'p'}},
  }

  class Meta:
    ordering = ['album', 'order', 'taken_at', 'pk']
    verbose_name = _('photo')
    verbose_name_plural = _('photos')
    constraints = [
      models.UniqueConstraint(fields=['album'], condition=models.Q(is_cover=True), name='photos_one_cover_per_album'),
    ]

  def __str__(self):
    return f'{self.album.title} #{self.order}'

  def get_absolute_url(self):
    return reverse('photos:photo_detail', kwargs={'token': self.token})

  def get_image_url(self):
    """The stored image, through the view that checks visibility."""
    return reverse('photos:image', kwargs={'token': self.token})

  def get_thumbnail_url(self, size):
    """A named thumbnail size (PHTCHV_THUMBNAILS), through the same check."""
    return reverse('photos:thumbnail', kwargs={'token': self.token, 'size': size})

  @property
  def effective_location(self):
    """Its own location, else the album's."""
    return self.location or self.album.location

  # --- curating (edit mode; photos/services/curation.py) ---------------

  @api_action()
  def set_cover(self, request, data):
    """This photo as its album's cover."""
    from .services.curation import set_cover
    require_can_edit(self.album, request)
    set_cover(self)
    log_change(request, self.album, f"Cover: photo {self.token}")
    messages.success(request, gettext("Cover set."))
    return {'photo': self}

  @api_action()
  def tag_person(self, request, data):
    """data: {token} - someone the viewer may see; or {name} - found by
    name, else made (people.add_person). Answers with their chip."""
    from .services.curation import person_for, tag_person
    require_can_edit(self, request)
    person, created = person_for(request, token=data.get('token'), name=data.get('name'))
    appearance = tag_person(self, person, request.user)
    log_change(request, self, f"Tagged: {person}")
    messages.success(request, gettext("%(person)s added.") % {'person': person} if not created else gettext("%(person)s created and added.") % {'person': person})
    return {'appearance': appearance, 'object': person}

  @api_action()
  def set_author(self, request, data):
    """data: {token} - a person the viewer may see, with an account: that
    account becomes the photographer."""
    from .services.curation import author_for
    require_can_edit(self, request)
    person, account = author_for(request, data.get('token'))
    self.author = account
    self.save(update_fields=['author', 'date_modified'])
    log_change(request, self, f"Photographer: {person}")
    messages.success(request, gettext("Photographer: %(person)s.") % {'person': person})
    return {'photo': self}

  @api_action()
  def clear_author(self, request, data):
    """No photographer."""
    require_can_edit(self, request)
    self.author = None
    self.save(update_fields=['author', 'date_modified'])
    log_change(request, self, "Photographer removed")
    messages.success(request, gettext("Removed."))
    return {}

  @api_action()
  def untag_person(self, request, data):
    """data: {token} - the person; their record stays."""
    from .services.curation import untag_person
    require_can_edit(self, request)
    untag_person(self, data.get('token'))
    log_change(request, self, f"Untagged: {data.get('token')}")
    messages.success(request, gettext("Removed."))
    return {}


class AppearanceQuerySet(models.QuerySet):
  def visible_to(self, request):
    """Appearances where the viewer may see both the photo and the person."""
    from people.models import Person
    return self.filter(
      photo__in=Photo.objects.visible_to(request),
      person__in=Person.objects.visible_to(request),
    )


class Appearance(TimestampMixin, OwnershipMixin, models.Model):
  """A person in a photo. Its own model, not a bare many-to-many: room for
  a note now, and a position or a "this is me" confirmation later.
  `user` is who tagged them."""

  photo = models.ForeignKey(Photo, on_delete=models.CASCADE, related_name='appearances', verbose_name=_('photo'))
  person = models.ForeignKey('people.Person', on_delete=models.CASCADE, related_name='appearances', verbose_name=_('person'))
  note = models.CharField(max_length=255, blank=True, verbose_name=_('note'), help_text=_('e.g. "on stage", "left"'))

  objects = AppearanceQuerySet.as_manager()

  class Meta:
    ordering = ['photo', 'person__name']
    verbose_name = _('appearance')
    verbose_name_plural = _('appearances')
    constraints = [
      models.UniqueConstraint(fields=['photo', 'person'], name='photos_person_once_per_photo'),
    ]

  def __str__(self):
    return f'{self.person} in {self.photo}'
