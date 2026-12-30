from django.contrib import admin

from cmnsd.admin.mixins import TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin
from .models import Album, Appearance, Photo

ACTIONS = [
  'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
  'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
]


class PhotoInline(admin.TabularInline):
  model = Photo
  fields = ('order', 'is_cover', 'caption', 'status', 'visibility')
  extra = 0
  show_change_link = True


@admin.register(Album)
class AlbumAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('__str__', 'location', 'status', 'visibility')
  list_filter = ('status', 'visibility', 'year')
  search_fields = ('title', 'description')
  filter_horizontal = ('groups', 'tags')
  raw_id_fields = ('location',)
  inlines = [PhotoInline]
  actions = ACTIONS


class AppearanceInline(admin.TabularInline):
  model = Appearance
  fields = ('person', 'note', 'user')
  raw_id_fields = ('person',)
  extra = 0


@admin.register(Photo)
class PhotoAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('__str__', 'taken_at', 'camera', 'is_cover', 'status', 'visibility')
  list_filter = ('status', 'visibility', 'is_cover')
  search_fields = ('caption', 'album__title')
  readonly_fields = ('width', 'height', 'sha256', 'source_path')
  raw_id_fields = ('album', 'location')
  filter_horizontal = ('tags',)
  inlines = [AppearanceInline]
  actions = ACTIONS
