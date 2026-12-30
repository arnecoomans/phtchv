from django.conf import settings
from django.contrib import messages
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from cmnsd.api.registry import api_action, api_model
from cmnsd.models import BaseTag, BaseComment, BasePreferences
from cmnsd.models.access import filter_accessible
from cmnsd.models.mixins import TimestampMixin, StatusMixin, VisibilityMixin, SearchableMixin


class TagQuerySet(models.QuerySet):
  def visible_to(self, request):
    """The tags this viewer may see (cmnsd status + visibility)."""
    return filter_accessible(self, request)


@api_model(search_fields=['name'])
class Tag(TimestampMixin, StatusMixin, VisibilityMixin, SearchableMixin, BaseTag):
  """A tag on anything taggable: photos, albums, people, locations.
  Hierarchical (BaseTag): "Genre: Techno" saves as Techno under Genre."""

  objects = TagQuerySet.as_manager()

  # Django doesn't merge Meta across abstract bases: without this, Tag takes
  # TimestampMixin's empty Meta and loses BaseTag's ordering and its
  # unique-per-parent constraints.
  class Meta(BaseTag.Meta):
    pass


COMMENT_MAX_LENGTH = 5000

# Visibility from narrow to wide (VisibilityMixin): a comment is never wider
# than what it's on.
VISIBILITY_ORDER = ('q', 'f', 'c', 'p')


def comment_visibility_for(target):
  """(default, choices) for a comment on `target`: its visibility and every
  level narrower. A target without a visibility of its own: the comment
  default, every level."""
  levels = VisibilityMixin.Visibility.choices
  cap = getattr(target, 'visibility', None)
  if cap not in VISIBILITY_ORDER:
    return Comment._meta.get_field('visibility').default, levels
  allowed = VISIBILITY_ORDER[:VISIBILITY_ORDER.index(cap) + 1]
  return cap, [(value, label) for value, label in levels if value in allowed]


def clean_comment_visibility(value, target):
  """The visibility asked for, if the target allows it; empty: the default.

  Raises:
    ValidationError: when wider than the target.
  """
  default, choices = comment_visibility_for(target)
  if not value:
    return default
  if value not in dict(choices):
    raise ValidationError(_("A comment can't be more visible than what it's on."))
  return value


def clean_comment_text(text):
  """The comment's text, stripped.

  Raises:
    ValidationError: when empty or longer than COMMENT_MAX_LENGTH.
  """
  text = (text or '').strip()
  if not text:
    raise ValidationError(_("A comment can't be empty."))
  if len(text) > COMMENT_MAX_LENGTH:
    raise ValidationError(_("A comment can be at most %(max)s characters.") % {'max': COMMENT_MAX_LENGTH})
  return text


@api_model()
class Comment(VisibilityMixin, BaseComment):
  """A comment on any object (BaseComment's generic target). Visibility of
  its own, on top of its target's: it shows only where the viewer may see
  both. Published on creation; the author deletes their own (status x),
  staff hide any (revoked)."""

  class Meta(BaseComment.Meta):
    ordering = ['date_created']   # a thread reads as a conversation

  def get_absolute_url(self):
    target = self.target
    url = target.get_absolute_url() if target is not None and hasattr(target, 'get_absolute_url') else None
    return f'{url}#comment-{self.token}' if url else None

  @classmethod
  def filter_own(cls, queryset, request=None):
    """Status and its own visibility only - for a thread on a page whose
    target the viewer already may see."""
    return super().filter_visibility(cls.filter_status(queryset, request), request)

  @classmethod
  def filter_visibility(cls, queryset, request=None):
    """Its own visibility, and only on targets this viewer may see - one
    query per target model, not one per comment."""
    from django.contrib.contenttypes.models import ContentType
    queryset = super().filter_visibility(queryset, request)
    allowed = models.Q(pk__in=[])
    for content_type in ContentType.objects.filter(pk__in=queryset.values('target_content_type')):
      model = content_type.model_class()
      if model is None:
        continue
      # The model's own visible_to() when it has one: a photo also needs
      # its album visible - more than its own status and visibility.
      manager = model._default_manager
      targets = manager.visible_to(request) if hasattr(manager, 'visible_to') else filter_accessible(manager.all(), request)
      allowed |= models.Q(target_content_type=content_type, target_id__in=targets.values('pk'))
    return queryset.filter(allowed)

  def _require_author(self, request):
    if not (request.user.is_authenticated and request.user.pk == self.user_id):
      raise PermissionDenied(_("Only the author can change this comment."))

  @api_action(requires_auth=True)
  def edit_comment(self, request, data):
    self._require_author(request)
    self.content = clean_comment_text(data.get('content'))
    self.save()
    messages.success(request, _("Comment saved."))
    return {'comment': self}

  @api_action(requires_auth=True)
  def delete_comment(self, request, data):
    self._require_author(request)
    self.status = self.Status.DELETED
    self.save()
    messages.success(request, _("Comment deleted."))
    return {'comment': self}

  @api_action(requires_auth=True)
  def toggle_hidden(self, request, data):
    """Staff: hide (revoked) or unhide (published) any comment."""
    if not request.user.is_staff:
      raise PermissionDenied(_("Only staff can hide comments."))
    self.status = self.Status.PUBLISHED if self.status == self.Status.REVOKED else self.Status.REVOKED
    self.save()
    messages.success(request, _("Comment hidden.") if self.status == self.Status.REVOKED else _("Comment visible again."))
    return {'comment': self}


class CommentableMixin(models.Model):
  """Comments on a model: the relation, the thread a viewer may see, and
  the add_comment API action. Any signed-in user may comment."""

  comments = GenericRelation(Comment, content_type_field='target_content_type', object_id_field='target_id')

  class Meta:
    abstract = True

  def get_visible_comments(self, request):
    """Each comment's own status and visibility (Comment.filter_own) - not
    the target's again: the viewer already has it open."""
    return Comment.filter_own(self.comments.select_related('user'), request)

  @api_action(requires_auth=True)
  def add_comment(self, request, data):
    """Only reachable when the viewer may see this object: the action
    dispatcher looks it up in the visible queryset first."""
    comment = Comment(
      target=self, user=request.user, content=clean_comment_text(data.get('content')),
      status=Comment.Status.PUBLISHED,
      visibility=clean_comment_visibility(data.get('visibility'), self),
    )
    comment.save()
    messages.success(request, _("Comment posted."))
    return {'comment': comment}


class Preferences(BasePreferences):
  # Read by VisibilityMixin through CMNSD_VISIBILITY_FAMILY_LOOKUP_STORAGE =
  # 'user__preferences__family': the users this one shares 'family'
  # rows with. One-directional, as in fmly.
  family = models.ManyToManyField(
    settings.AUTH_USER_MODEL, blank=True, related_name='family_of',
    help_text=_("Users who may see what you share with this circle (visibility 'f': family, or the site's own word for it)"),
  )
