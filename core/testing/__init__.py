"""Helpers for tests across apps."""
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory


def request_for(user=None):
  """A GET request as `user` (None: signed out) - for visible_to()/filter_accessible()."""
  request = RequestFactory().get('/')
  request.user = user or AnonymousUser()
  return request
