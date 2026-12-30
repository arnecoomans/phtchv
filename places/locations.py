"""Location names as a viewer may see them."""
from django.conf import settings

from .models import Location


def visible_path(location, request):
  """The locations from the top down to this one that the viewer may see -
  a hidden parent left out: "Amsterdam: Paradiso", or "Paradiso" when
  Amsterdam is private to someone else. One query."""
  chain = location.ancestors()
  visible = set(Location.objects.visible_to(request).filter(pk__in=[node.pk for node in chain]).values_list('pk', flat=True))
  return [node for node in chain if node.pk in visible]


def visible_name(location, request):
  compounder = getattr(settings, 'CMNSD_PARENT_COMPOUNDER', ': ')
  return compounder.join(node.name for node in visible_path(location, request))


def if_visible(location, request):
  """The location, or None when this viewer may not see it."""
  if location is None:
    return None
  return location if Location.objects.visible_to(request).filter(pk=location.pk).exists() else None
