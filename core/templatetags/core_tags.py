from django import template
from django.conf import settings
from django.urls import NoReverseMatch, reverse

register = template.Library()

# A model's key in PHTCHV_TERMS - its word on this site.
TERM_KEYS = {'album': 'album', 'photo': 'photo', 'person': 'person', 'persongroup': 'person_group', 'location': 'location'}


@register.simple_tag
def admin_change(obj):
  """{% admin_change object as admin %} - {'url', 'label'} for the object's
  page in the admin ("event", "artist" - this site's word), or None for
  anything without one. The caller decides who sees it (staff)."""
  meta = getattr(obj, '_meta', None)
  if meta is None or not getattr(obj, 'pk', None):
    return None
  try:
    url = reverse(f'admin:{meta.app_label}_{meta.model_name}_change', args=[obj.pk])
  except NoReverseMatch:
    return None
  key = TERM_KEYS.get(meta.model_name)
  terms = getattr(settings, 'PHTCHV_TERMS', {})
  label = terms[key][0] if key in terms else meta.verbose_name
  return {'url': url, 'label': label}
