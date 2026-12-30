from django import template

register = template.Library()


@register.filter
def thumb_url(photo, size):
  """{{ photo|thumb_url:'square' }} - the address of a named thumbnail size."""
  return photo.get_thumbnail_url(size) if photo else ''
