from django.conf import settings
from django.contrib import admin
from django.urls import include, path

handler400 = 'cmnsd.views.errors.bad_request'
handler403 = 'cmnsd.views.errors.permission_denied'
handler404 = 'cmnsd.views.errors.page_not_found'
handler500 = 'cmnsd.views.errors.server_error'

urlpatterns = [
  path('', include('core.urls')),
  path('', include('photos.urls')),
  path('', include('people.urls')),
  path('', include('places.urls')),
  path('api/', include('cmnsd.api_urls')),
  path('admin/', admin.site.urls),
  path('accounts/', include('cmnsd.auth_urls')),
  path('ui/', include('cmnsd.ui_urls')),
  path('pages/', include('cmnsd.urls')),
]

if settings.DEBUG and 'debug_toolbar' in settings.INSTALLED_APPS:
  import debug_toolbar
  urlpatterns = [path('__debug__/', include(debug_toolbar.urls))] + urlpatterns
