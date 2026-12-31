from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from cmnsd.admin.mixins import TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin
from .models import Album, Appearance, Photo

ACTIONS = [
  'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
  'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
]


def preview(photo, size='square', height=80):
  """A thumbnail for the admin - through the view that checks visibility."""
  if not photo or not photo.pk or not photo.image:
    return ''
  return format_html('<img src="{}" alt="" style="height:{}px;width:auto;border-radius:4px">', photo.get_thumbnail_url(size), height)


class PhotoInline(admin.TabularInline):
  model = Photo
  fields = ('thumbnail', 'order', 'is_cover', 'caption', 'status', 'visibility')
  readonly_fields = ('thumbnail',)
  extra = 0
  show_change_link = True

  @admin.display(description=_('photo'))
  def thumbnail(self, photo):
    return preview(photo)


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
  list_display = ('thumbnail', '__str__', 'taken_at', 'camera', 'is_cover', 'status', 'visibility')
  list_filter = ('status', 'visibility', 'is_cover')
  search_fields = ('caption', 'album__title')
  readonly_fields = ('large_preview', 'width', 'height', 'sha256', 'source_path')
  raw_id_fields = ('album', 'location', 'author')
  filter_horizontal = ('tags',)
  inlines = [AppearanceInline]
  actions = ACTIONS

  @admin.display(description=_('photo'))
  def thumbnail(self, photo):
    return preview(photo, height=60)

  @admin.display(description=_('preview'))
  def large_preview(self, photo):
    return preview(photo, 'large', height=400)
