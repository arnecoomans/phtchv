from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from cmnsd.api.registry import api_model
from cmnsd.models.access import filter_accessible
from cmnsd.models.mixins import (
  TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
  EditableRelationsMixin,
)

from core.models import CommentableMixin


class PeopleQuerySet(models.QuerySet):
  """Shared by Person and PersonGroup."""

  def visible_to(self, request):
    """The rows this viewer may see (cmnsd status + visibility)."""
    return filter_accessible(self, request)


@api_model(search_fields=['name'])
class PersonGroup(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
                  EditableRelationsMixin, CommentableMixin, models.Model):
  """A set of people: a band, a collective, a crew, organisers. What a
  site calls it comes from PHTCHV_TERMS['person_group']. Flat for now."""

  name = models.CharField(max_length=255, verbose_name=_('name'))
  description = models.TextField(blank=True, verbose_name=_('description'))
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='person_groups', verbose_name=_('tags'))

  objects = PeopleQuerySet.as_manager()

  api_edit_forms = {
    'name': 'people.forms.PersonGroupNameForm',
    'description': 'people.forms.PersonGroupDescriptionForm',
    'status': 'people.forms.PersonGroupStatusForm',
    'visibility': 'people.forms.PersonGroupVisibilityForm',
  }
  api_editable_relations = {
    'tags': {'create': {'status': 'p'}},
  }

  class Meta:
    ordering = ['name']
    verbose_name = _('group of people')
    verbose_name_plural = _('groups of people')

  def __str__(self):
    return self.name

  def get_absolute_url(self):
    return reverse('people:group_detail', kwargs={'token': self.token, 'slug': self.slug})

  def get_slug_source(self):
    return self.name


@api_model(search_fields=['name'])
class Role(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin, models.Model):
  """What someone is - artist, staff, visitor, friend - on the person
  (Person.roles, several at once), not per photo: a role is current, so a
  photographer in a photo is still a photographer. Made by name in the
  person page's picker."""

  name = models.CharField(max_length=64, verbose_name=_('name'))
  description = models.TextField(blank=True, verbose_name=_('description'))

  objects = PeopleQuerySet.as_manager()

  class Meta:
    ordering = ['name']
    verbose_name = _('role')
    verbose_name_plural = _('roles')

  def __str__(self):
    return self.name

  def get_absolute_url(self):
    """No page of its own: the people list, filtered to this role."""
    return f"{reverse('people:person_list')}?role={self.slug}"

  def get_slug_source(self):
    return self.name


@api_model(search_fields=['name'])
class Person(TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
             EditableRelationsMixin, CommentableMixin, models.Model):
  """Someone who appears in photos. What a site calls them comes from
  PHTCHV_TERMS['person'] (N8: person; in a photo: 'appearance', "pictured").

  A person doesn't need an account. `account` links one when they have
  (or get) one; the account's actions (comments, favorites) stay on the
  User. `user` (OwnershipMixin) is who added this person, not who they are.
  """

  name = models.CharField(max_length=255, verbose_name=_('name'))
  description = models.TextField(blank=True, verbose_name=_('description'))
  account = models.OneToOneField(
    settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
    related_name='person', verbose_name=_('account'),
    help_text=_("The account of this person, if they have one"),
  )
  groups = models.ManyToManyField(PersonGroup, blank=True, related_name='members', verbose_name=_('groups'))
  roles = models.ManyToManyField(Role, blank=True, related_name='people', verbose_name=_('roles'))
  tags = models.ManyToManyField('core.Tag', blank=True, related_name='people', verbose_name=_('tags'))

  objects = PeopleQuerySet.as_manager()

  api_edit_forms = {
    'name': 'people.forms.PersonNameForm',
    'description': 'people.forms.PersonDescriptionForm',
    'status': 'people.forms.PersonStatusForm',
    'visibility': 'people.forms.PersonVisibilityForm',
  }
  api_editable_relations = {
    'groups': {'create': {'status': 'p'}},
    'roles': {'create': {'status': 'p'}},
    'tags': {'create': {'status': 'p'}},
  }

  class Meta:
    ordering = ['name']
    verbose_name = _('person')
    verbose_name_plural = _('people')

  def __str__(self):
    return self.name

  def get_absolute_url(self):
    return reverse('people:person_detail', kwargs={'token': self.token, 'slug': self.slug})

  def get_slug_source(self):
    return self.name
