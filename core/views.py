from django.views.generic import TemplateView


class HomeView(TemplateView):
  """The front page. A placeholder until the album list (phase 3)."""
  template_name = 'core/home.html'
