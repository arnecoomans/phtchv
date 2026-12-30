"""Shared edit-mode forms (cmnsd object_form): status and visibility as
choice blocks - buttons that save on click. Per model:

  AlbumStatusForm, AlbumVisibilityForm = choice_forms(Album)

and in the model: api_edit_forms = {'status': 'photos.forms.AlbumStatusForm', ...}.

A one-field text block (a name, a description):

  PersonNameForm = text_form(Person, 'name', _("name"))
  PersonDescriptionForm = text_form(Person, 'description', _("description"), rows=8)
"""
from django import forms
from django.utils.translation import gettext_lazy as _


class StatusForm(forms.ModelForm):
  choice = True
  confirm = {
    'x': _("Delete this? It's hidden from everyone - it can be recovered in the admin."),
    'r': _("Revoke this? Only staff will see it until it's restored."),
  }
  choice_hints = {
    'c': _("A draft: only you and staff see it"),
    'p': _("Published: seen by whoever its visibility allows"),
    'r': _("Pulled back: only staff see it"),
    'x': _("Gone from the site, kept in the database"),
  }


class VisibilityForm(forms.ModelForm):
  choice = True


def text_form(model, field, label, rows=None):
  """A ModelForm for one text field of `model`: a line, or with `rows` a
  textarea. Validation is the model's own."""
  widget = forms.Textarea(attrs={'rows': rows}) if rows else forms.TextInput(attrs={'autocomplete': 'off'})
  return type(f'{model.__name__}{field.title()}Form', (forms.ModelForm,), {
    '__module__': model.__module__,
    'Meta': type('Meta', (), {'model': model, 'fields': [field], 'labels': {field: label}, 'widgets': {field: widget}}),
  })


def choice_forms(model):
  """(StatusForm, VisibilityForm) subclasses for `model`."""
  status = type(f'{model.__name__}StatusForm', (StatusForm,), {
    '__module__': model.__module__,
    'Meta': type('Meta', (), {'model': model, 'fields': ['status'], 'labels': {'status': _("status")}}),
  })
  visibility = type(f'{model.__name__}VisibilityForm', (VisibilityForm,), {
    '__module__': model.__module__,
    'Meta': type('Meta', (), {'model': model, 'fields': ['visibility'], 'labels': {'visibility': _("visible to")}}),
  })
  return status, visibility
