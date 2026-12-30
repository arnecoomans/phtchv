from django import template

from ..locations import if_visible, visible_name, visible_path

register = template.Library()


@register.filter
def location_name(location, request):
  """{{ location|location_name:request }} - with only the parents this viewer may see."""
  return visible_name(location, request) if location else ''


@register.filter
def visible_location(location, request):
  """{% with location=album.location|visible_location:request %} - the
  location, or None when this viewer may not see it."""
  return if_visible(location, request)


@register.filter
def visible_parents(location, request):
  """{% for parent in location|visible_parents:request %} - what it lies
  within, outermost first, only the ones this viewer may see."""
  return visible_path(location, request)[:-1] if location else []
