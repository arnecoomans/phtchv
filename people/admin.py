from django.contrib import admin

from cmnsd.admin.mixins import TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin
from .models import Person, PersonGroup, Role

ACTIONS = [
  'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
  'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
]


@admin.register(Person)
class PersonAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('name', 'account', 'status', 'visibility')
  list_filter = ('status', 'visibility', 'roles', 'groups')
  search_fields = ('name', 'description')
  filter_horizontal = ('roles', 'groups', 'tags')
  raw_id_fields = ('account',)
  actions = ACTIONS


@admin.register(PersonGroup)
class PersonGroupAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('name', 'status', 'visibility')
  list_filter = ('status', 'visibility')
  search_fields = ('name', 'description')
  filter_horizontal = ('tags',)
  actions = ACTIONS


@admin.register(Role)
class RoleAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('name', 'status', 'visibility')
  list_filter = ('status', 'visibility')
  search_fields = ('name', 'description')
  actions = ACTIONS
