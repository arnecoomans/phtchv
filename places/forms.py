"""Forms for editing locations on their pages (edit mode) - one per block
(api_edit_forms; cmnsd/views/api/object_form.py) - and location_field, the
location picker other apps' forms use."""
from django import forms
from django.utils.translation import gettext_lazy as _

from cmnsd.forms.widgets import PickerInput

from core.forms import choice_forms, text_form
from .models import Location


def location_field(label, empty_label, field_name='location'):
  """A location picker (by token), for a form field that may stay empty."""
  return forms.ModelChoiceField(
    Location.objects.select_related('parent'), to_field_name='token', required=False, label=label,
    widget=PickerInput(
      'location', label=lambda location: location.display_name(),
      placeholder=_("search"), empty_label=empty_label, clear_label=_("remove"),
    ),
  )


LocationNameForm = text_form(Location, 'name', _("name"))
LocationDescriptionForm = text_form(Location, 'description', _("description"), rows=8)
LocationStatusForm, LocationVisibilityForm = choice_forms(Location)


class LocationParentForm(forms.ModelForm):
  """What it lies within - not itself or below itself (Location.clean)."""
  parent = location_field(_("lies within"), _("nothing"))

  class Meta:
    model = Location
    fields = ['parent']


class LocationAddressForm(forms.ModelForm):
  class Meta:
    model = Location
    fields = ['address', 'latitude', 'longitude']
    labels = {'address': _("address"), 'latitude': _("latitude"), 'longitude': _("longitude")}
    widgets = {'address': forms.TextInput(attrs={'autocomplete': 'off'})}
