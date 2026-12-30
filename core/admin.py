from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from cmnsd.admin.login_links import LoginLinkUserAdminMixin
from cmnsd.admin.registration import RegistrationUserAdminMixin
from cmnsd.admin.mixins import (
  TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin,
  HierarchyAdminMixin, TranslationAliasAdminMixin,
)
from .models import Tag, Comment, Preferences


@admin.register(Tag)
class TagAdmin(
  TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin,
  HierarchyAdminMixin, TranslationAliasAdminMixin,
  admin.ModelAdmin,
):
  list_display = ('name',)
  search_fields = ('name', 'slug', 'description')
  actions = [
    'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
    'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
    'refetch_translation_aliases',
  ]


@admin.register(Comment)
class CommentAdmin(TimestampAdminMixin, StatusAdminMixin, VisibilityAdminMixin, OwnershipAdminMixin, admin.ModelAdmin):
  list_display = ('__str__', 'target', 'status', 'visibility')
  actions = [
    'mark_status_c', 'mark_status_p', 'mark_status_r', 'mark_status_x',
    'mark_visibility_p', 'mark_visibility_c', 'mark_visibility_f', 'mark_visibility_q',
  ]


@admin.register(Preferences)
class PreferencesAdmin(TimestampAdminMixin, admin.ModelAdmin):
  list_display = ('user', 'language')
  filter_horizontal = ('family',)


# Users: Django's own admin, plus approving registrations and login links.
admin.site.unregister(get_user_model())


@admin.register(get_user_model())
class UserAdmin(RegistrationUserAdminMixin, LoginLinkUserAdminMixin, DjangoUserAdmin):
  pass
