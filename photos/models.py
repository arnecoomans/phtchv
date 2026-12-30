import os

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from django.urls import reverse

from cmnsd.api.registry import api_model
from cmnsd.models.access import filter_accessible
from cmnsd.models.mixins import (
  TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin, PartialDateMixin,
)

from core.models import CommentableMixin


class AlbumQuerySet(models.QuerySet):
  def visible_to(self, request):
    """The albums this viewer may see (cmnsd status + visibility)."""
    return filter_accessible(self, request)

  def with_cover(self, request):
    """Annotates cover_token (the cover if this viewer may see it, else
    the first photo they may see) and photo_count (the photos they may
    see) - one query for a whole list."""
    photos = Photo.objects.visible_to(request).filter(album=models.OuterRef('pk'))
    return self.annotate(
      cover_token=models.Subquery(photos.order_by('-is_cover', 'order', 'taken_at', 'pk').values('token')[:1]),
      photo_count=models.Subquery(
        photos.order_by().values('album').annotate(count=models.Count('pk')).values('count')[:1],
        output_field=models.IntegerField(),
      ),
    )


@api_model(search_fields=['title', 'description'])
class Album(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
            PartialDateMixin, CommentableMixin, models.Model):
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
class Photo(TimestampMixin, TokenMixin, StatusMixin, OwnershipMixin, VisibilityMixin, CommentableMixin, models.Model):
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
  location = models.ForeignKey(
    'places.Location', null=True, blank=True, on_delete=models.SET_NULL,
    related_name='photos', verbose_name=_('location'),
    help_text=_("Only when it differs from the album's"),
  )
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='photos', verbose_name=_('tags'))
  order = models.PositiveIntegerField(default=0, verbose_name=_('order'))
  is_cover = models.BooleanField(default=False, verbose_name=_('cover'))

  objects = PhotoQuerySet.as_manager()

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
