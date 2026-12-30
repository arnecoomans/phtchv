from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from cmnsd.api.registry import api_model
from cmnsd.models.access import filter_accessible
from cmnsd.models.mixins import (
  TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin, HierarchyMixin,
  EditableRelationsMixin,
)

from core.models import CommentableMixin


class LocationQuerySet(models.QuerySet):
  def visible_to(self, request):
    """The locations this viewer may see (cmnsd status + visibility)."""
    return filter_accessible(self, request)


@api_model(search_fields=['name', 'address'])
class Location(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
               HierarchyMixin, EditableRelationsMixin, CommentableMixin, models.Model):
  """Where photos were taken. What a site calls it comes from
  PHTCHV_TERMS['location'] (N8: venue). Can lie within another location
  (HierarchyMixin): "Amsterdam: Paradiso" saves as Paradiso in Amsterdam.
  """

  name = models.CharField(max_length=255, verbose_name=_('name'))
  description = models.TextField(blank=True, verbose_name=_('description'))
  address = models.CharField(max_length=255, blank=True, verbose_name=_('address'))
  latitude = models.FloatField(
    null=True, blank=True, verbose_name=_('latitude'),
    validators=[MinValueValidator(-90), MaxValueValidator(90)],
  )
  longitude = models.FloatField(
    null=True, blank=True, verbose_name=_('longitude'),
    validators=[MinValueValidator(-180), MaxValueValidator(180)],
  )
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='locations', verbose_name=_('tags'))

  objects = LocationQuerySet.as_manager()

  api_edit_forms = {
    'name': 'places.forms.LocationNameForm',
    'parent': 'places.forms.LocationParentForm',
    'address': 'places.forms.LocationAddressForm',
    'description': 'places.forms.LocationDescriptionForm',
    'status': 'places.forms.LocationStatusForm',
    'visibility': 'places.forms.LocationVisibilityForm',
  }
  api_editable_relations = {
    'tags': {'create': {'status': 'p'}},
  }

  class Meta:
    ordering = ['name']
    verbose_name = _('location')
    verbose_name_plural = _('locations')

  def __str__(self):
    return self.display_name()

  def get_slug_source(self):
    return self.name

  def get_absolute_url(self):
    return reverse('places:location_detail', kwargs={'token': self.token, 'slug': self.slug})

  def clean(self):
    super().clean()
    if (self.latitude is None) != (self.longitude is None):
      raise ValidationError(_("Give both latitude and longitude, or neither."))
    # Not within itself or one of its own locations: that would be a loop.
    node = self.parent
    while node is not None:
      if self.pk and node.pk == self.pk:
        raise ValidationError({'parent': _("A location can't lie within itself or one of its own locations.")})
      node = node.parent

  def save(self, *args, **kwargs):
    self._split_compounded_name()
    self.full_clean()
    super().save(*args, **kwargs)
