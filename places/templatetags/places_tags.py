from django import template

from ..locations import visible_name

register = template.Library()


@register.filter
def location_name(location, request):
  """{{ location|location_name:request }} - with only the parents this viewer may see."""
  return visible_name(location, request) if location else ''
