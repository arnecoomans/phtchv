from django.conf import settings


def terms(request):
  """This site's words for phtchv's generic models (settings.PHTCHV_TERMS):
  {{ terms.person }} "artist", {{ terms.person_plural }} "artists".
  """
  words = {}
  for key, (singular, plural) in getattr(settings, 'PHTCHV_TERMS', {}).items():
    words[key] = singular
    words[f'{key}_plural'] = plural
  return {'terms': words}
