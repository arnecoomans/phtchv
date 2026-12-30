from collections import Counter

from django.views.generic import ListView

from core.models import Tag
from core.views import TokenDetailView
from photos.models import Album
from .locations import visible_path
from .models import Location


class LocationListView(ListView):
  """locations/ - every location this viewer may see, by its visible name,
  with how many albums."""
  template_name = 'places/location_list.html'
  context_object_name = 'locations'

  def get_queryset(self):
    return Location.objects.visible_to(self.request).select_related('parent')

  def get_context_data(self, **kwargs):
    from django.conf import settings
    context = super().get_context_data(**kwargs)
    compounder = getattr(settings, 'CMNSD_PARENT_COMPOUNDER', ': ')
    visible = {location.pk for location in context['locations']}
    # Every location's name and parent (a small table): the path up, with
    # only the parts this viewer may see - as places.locations.visible_path.
    tree = dict((pk, (name, parent)) for pk, name, parent in Location.objects.values_list('pk', 'name', 'parent'))

    def path(pk):
      names = []
      while pk is not None:
        name, parent = tree[pk]
        if pk in visible:
          names.append(name)
        pk = parent
      return compounder.join(reversed(names))

    # album_count: the albums this viewer may see, at it or within it (as
    # its page shows them) - each album counted up its whole path.
    counts = Counter()
    for pk in Album.objects.visible_to(self.request).exclude(location=None).values_list('location', flat=True):
      while pk is not None:
        counts[pk] += 1
        pk = tree[pk][1]
    for location in context['locations']:
      location.album_count = counts[location.pk]

    context['locations'] = sorted(
      ((location, path(location.pk)) for location in context['locations']), key=lambda pair: pair[1].lower(),
    )
    return context


class LocationDetailView(TokenDetailView):
  """locations/<token>/<slug>/ - a location, the locations within it, and its
  albums - those within it too."""
  model = Location
  template_name = 'places/location_detail.html'
  context_object_name = 'location'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    location, request = self.object, self.request
    within = self._descendants(location)
    context.update({
      'children': Location.objects.visible_to(request).filter(parent=location),
      'albums': Album.objects.visible_to(request).filter(location__in=[location, *within]).with_cover(request).select_related('location'),
      'tags': Tag.objects.visible_to(request).filter(locations=location),
    })
    return context

  def _descendants(self, location):
    """All locations below it, a query per level."""
    found, level = [], [location.pk]
    while level:
      level = list(Location.objects.filter(parent__in=level).values_list('pk', flat=True))
      found.extend(level)
    return found
