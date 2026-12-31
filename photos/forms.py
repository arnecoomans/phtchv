"""Forms for editing albums and photos on their pages (edit mode) - one per
block (api_edit_forms; cmnsd/views/api/object_form.py). Validation is the
models' own."""
from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import choice_forms
from places.forms import location_field
from .models import Album, Photo


class AlbumTitleForm(forms.ModelForm):
  class Meta:
    model = Album
    fields = ['title']
    labels = {'title': _("title")}
    widgets = {'title': forms.TextInput(attrs={'autocomplete': 'off'})}


class AlbumDateForm(forms.ModelForm):
  """A partial date: a year, a month or a full day - and a last day for
  more days."""
  class Meta:
    model = Album
    fields = ['day', 'month', 'year', 'end_date']
    labels = {'day': _("day"), 'month': _("month"), 'year': _("year"), 'end_date': _("until")}
    widgets = {'end_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class AlbumLocationForm(forms.ModelForm):
  location = location_field(_("where"), _("nowhere in particular"))

  class Meta:
    model = Album
    fields = ['location']


class AlbumDescriptionForm(forms.ModelForm):
  class Meta:
    model = Album
    fields = ['description']
    labels = {'description': _("description")}
    widgets = {'description': forms.Textarea(attrs={'rows': 5})}


AlbumStatusForm, AlbumVisibilityForm = choice_forms(Album)


class PhotoCaptionForm(forms.ModelForm):
  class Meta:
    model = Photo
    fields = ['caption']
    labels = {'caption': _("caption")}
    help_texts = {'caption': _("Markdown: *italic*, **bold**, [link](https://...).")}
    widgets = {'caption': forms.Textarea(attrs={'rows': 3})}


class PhotoLocationForm(forms.ModelForm):
  location = location_field(_("where, if not the album's"), _("the album's"))

  class Meta:
    model = Photo
    fields = ['location']


PhotoStatusForm, PhotoVisibilityForm = choice_forms(Photo)
