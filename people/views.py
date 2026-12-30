from django.views.generic import ListView

from core.models import Tag
from core.views import TokenDetailView
from photos.models import Album, Photo
from .models import Person, PersonGroup


class PersonListView(ListView):
  """people/ - everyone this viewer may see, by name."""
  template_name = 'people/person_list.html'
  context_object_name = 'people'

  def get_queryset(self):
    return Person.objects.visible_to(self.request)


class PersonDetailView(TokenDetailView):
  """people/<token>/<slug>/ - a person, their groups, and the photos they're
  in that this viewer may see, newest album first."""
  model = Person
  template_name = 'people/person_detail.html'
  context_object_name = 'person'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    person, request = self.object, self.request
    context.update({
      'photos': Photo.objects.visible_to(request).filter(appearances__person=person)
        .select_related('album').order_by('-album__year', '-album__month', '-album__day', 'album', 'order', 'pk'),
      'groups': person.groups.visible_to(request),
      'tags': Tag.objects.visible_to(request).filter(people=person),
    })
    return context


class GroupListView(ListView):
  """groups/ - every group this viewer may see."""
  template_name = 'people/group_list.html'
  context_object_name = 'groups'

  def get_queryset(self):
    return PersonGroup.objects.visible_to(self.request)


class GroupDetailView(TokenDetailView):
  """groups/<token>/<slug>/ - a group's members and albums."""
  model = PersonGroup
  template_name = 'people/group_detail.html'
  context_object_name = 'group'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    group, request = self.object, self.request
    context.update({
      'members': group.members.visible_to(request),
      'albums': Album.objects.visible_to(request).filter(groups=group).with_cover(request),
      'tags': Tag.objects.visible_to(request).filter(person_groups=group),
    })
    return context
