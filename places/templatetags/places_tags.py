from django import template

from ..locations import if_visible, visible_name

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
