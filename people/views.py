from collections import Counter
from itertools import groupby
from operator import attrgetter

from django.views.generic import ListView

from core.models import Tag
from core.views import TokenDetailView
from photos.models import Album, Appearance, Photo
from .models import Person, PersonGroup, Role


class PersonListView(ListView):
  """people/ - everyone this viewer may see, A-Z, each with the albums
  they're in (newest first; albums and photos as far as the viewer may see
  them) as `seen_in`. ?role=<slug>: only those with that role; `roles`:
  the visible roles that visible people have, for the filter (an unknown
  or hidden role: everyone)."""
  template_name = 'people/person_list.html'
  context_object_name = 'people'

  def get_queryset(self):
    people = Person.objects.visible_to(self.request)
    self.roles = Role.objects.visible_to(self.request).filter(people__in=people).distinct()
    slug = self.request.GET.get('role')
    self.role = self.roles.filter(slug=slug).first() if slug else None
    return people.filter(roles=self.role) if self.role else people

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    pairs = set(Appearance.objects.visible_to(self.request).values_list('person', 'photo__album'))
    albums = Album.objects.visible_to(self.request).filter(pk__in={album for _person, album in pairs})
    for person in context['people']:
      person.seen_in = [album for album in albums if (person.pk, album.pk) in pairs]
    context.update({'roles': self.roles, 'role': self.role})
    return context


class PersonDetailView(TokenDetailView):
  """people/<token>/<slug>/ - a person, their groups, and the photos they're
  in that this viewer may see, per album (`albums`: [(album, photos)]),
  newest album first."""
  model = Person
  template_name = 'people/person_detail.html'
  context_object_name = 'person'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    person, request = self.object, self.request
    photos = (Photo.objects.visible_to(request).filter(appearances__person=person)
      .select_related('album', 'album__location')
      .order_by('-album__year', '-album__month', '-album__day', 'album', 'order', 'pk'))
    context.update({
      'albums': [(album, list(group)) for album, group in groupby(photos, key=attrgetter('album'))],
      'groups': person.groups.visible_to(request),
      'tags': Tag.objects.visible_to(request).filter(people=person),
      'roles': person.roles.visible_to(request),
    })
    return context


class GroupListView(ListView):
  """groups/ - every group this viewer may see, with how many albums."""
  template_name = 'people/group_list.html'
  context_object_name = 'groups'

  def get_queryset(self):
    return PersonGroup.objects.visible_to(self.request)

  def get_context_data(self, **kwargs):
    """Each group with album_count: the albums of theirs this viewer may see."""
    context = super().get_context_data(**kwargs)
    counts = Counter(Album.objects.visible_to(self.request).values_list('groups', flat=True))
    for group in context['groups']:
      group.album_count = counts[group.pk]
    return context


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
