from django.contrib.staticfiles import finders
from django.http import Http404
from django.shortcuts import redirect
from django.templatetags.static import static
from django.views.generic import DetailView, TemplateView


def favicon(request):
  """/favicon.ico, which browsers ask for on their own: the theme's, if it
  has one (themes/<THEME>/static/favicon.ico)."""
  if not finders.find('theme/favicon.ico'):
    raise Http404
  return redirect(static('theme/favicon.ico'), permanent=True)


class HomeView(TemplateView):
  """The front page: the newest albums this viewer may see, and how many
  more there are (more_albums)."""
  template_name = 'core/home.html'
  NEWEST = 12

  def get_context_data(self, **kwargs):
    from photos.models import Album
    context = super().get_context_data(**kwargs)
    visible = Album.objects.visible_to(self.request)
    context['albums'] = visible.with_cover(self.request)[:self.NEWEST]
    context['more_albums'] = max(0, visible.count() - self.NEWEST)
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

  def get_context_data(self, **kwargs):
    """`editing`: edit mode on, and this viewer may change the object -
    the page then shows its edit controls."""
    from cmnsd.edit.mode import can_edit, is_edit_mode
    context = super().get_context_data(**kwargs)
    context['editing'] = is_edit_mode(self.request) and can_edit(self.object, self.request.user)
    return context

  def get(self, request, *args, **kwargs):
    self.object = self.get_object()
    slug = getattr(self.object, 'slug', None)
    if slug and kwargs.get('slug') != slug:
      return redirect(self.object.get_absolute_url(), permanent=True)
    return self.render_to_response(self.get_context_data(object=self.object))
