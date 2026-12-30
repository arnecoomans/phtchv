"""Serving photo files - only through these views, never directly.

Files live in private/ (MEDIA_ROOT = SENDFILE_ROOT), which the web server
doesn't serve: a view checks that the viewer may see the photo (its own
status and visibility, and its album's), then hands the file over with
sendfile (nginx X-Accel-Redirect in production). Hidden and nonexistent
both 404, so a response says nothing about whether a token exists.
"""
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET
from django_sendfile import sendfile

from .models import Photo
from .services import thumbnails

# The viewer's browser may keep a file a while; not shared caches - who may
# see it depends on who asks.
CACHE_CONTROL = 'private, max-age=3600'


def _visible_photo(request, token):
  return get_object_or_404(Photo.objects.visible_to(request), token=token)


def _stored_path(file):
  if not file or not file.storage.exists(file.name):
    raise Http404("No file.")
  return file.storage.path(file.name)


def _send(request, path):
  response = sendfile(request, path, attachment=False)
  response['Cache-Control'] = CACHE_CONTROL
  # An image is all it may be: no script runs from it, whatever it holds.
  response['Content-Security-Policy'] = 'sandbox'
  response['X-Content-Type-Options'] = 'nosniff'
  return response


@require_GET
def photo_image(request, token):
  """photos/<token>/image/ - the stored image: full size, upright, no EXIF."""
  photo = _visible_photo(request, token)
  return _send(request, _stored_path(photo.image))


@require_GET
def photo_thumbnail(request, token, size):
  """photos/<token>/thumb/<size>/ - a named size (PHTCHV_THUMBNAILS) only,
  so a URL can't make the server render arbitrary variants. Made now if
  it wasn't yet."""
  if size not in thumbnails.presets():
    raise Http404("Unknown size.")
  photo = _visible_photo(request, token)
  _stored_path(photo.image)   # no source: 404 before sorl tries
  # sorl swallows errors and returns a thumbnail it never wrote: 404 then.
  return _send(request, _stored_path(thumbnails.thumbnail(photo, size)))
