from django.shortcuts import redirect
from django.views.generic import DetailView, TemplateView


class HomeView(TemplateView):
  """The front page: the newest albums this viewer may see."""
  template_name = 'core/home.html'
  NEWEST = 12

  def get_context_data(self, **kwargs):
    from photos.models import Album
    context = super().get_context_data(**kwargs)
    albums = Album.objects.visible_to(self.request).with_cover(self.request)
    context['albums'] = albums[:self.NEWEST]
    context['more_albums'] = albums.count() > self.NEWEST
    return context


class TokenDetailView(DetailView):
  """A page found by token: <prefix>/<token>/<slug>/.

  The token finds the row, the slug is for reading: a token-only or
  outdated address redirects to the current one. Only rows this viewer may
  see (Model.objects.visible_to): a hidden row 404s as a missing one.
  """
  slug_field = 'token'
  slug_url_kwarg = 'token'

  def get_queryset(self):
    return self.model.objects.visible_to(self.request)

  def get(self, request, *args, **kwargs):
    self.object = self.get_object()
    slug = getattr(self.object, 'slug', None)
    if slug and kwargs.get('slug') != slug:
      return redirect(self.object.get_absolute_url(), permanent=True)
    return self.render_to_response(self.get_context_data(object=self.object))
