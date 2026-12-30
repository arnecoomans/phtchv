"""Forms for editing people and groups on their pages (edit mode) - one per
block (api_edit_forms; cmnsd/views/api/object_form.py)."""
from django.utils.translation import gettext_lazy as _

from core.forms import choice_forms, text_form
from .models import Person, PersonGroup

PersonNameForm = text_form(Person, 'name', _("name"))
PersonDescriptionForm = text_form(Person, 'description', _("description"), rows=8)
PersonStatusForm, PersonVisibilityForm = choice_forms(Person)

PersonGroupNameForm = text_form(PersonGroup, 'name', _("name"))
PersonGroupDescriptionForm = text_form(PersonGroup, 'description', _("description"), rows=8)
PersonGroupStatusForm, PersonGroupVisibilityForm = choice_forms(PersonGroup)
