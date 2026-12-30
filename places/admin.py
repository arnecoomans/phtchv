from django.contrib import admin

from cmnsd.admin.mixins import (
  TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, HierarchyAdminMixin,
)
from .models import Location


@admin.register(Location)
class LocationAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin,
                    HierarchyAdminMixin, admin.ModelAdmin):
  list_display = ('__str__', 'address', 'status', 'visibility')
  list_filter = ('status', 'visibility')
  search_fields = ('name', 'address', 'description')
  filter_horizontal = ('tags',)
  actions = [
    'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
    'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
  ]
