from django.urls import path

from . import views

app_name = 'places'

urlpatterns = [
  path('locations/', views.LocationListView.as_view(), name='location_list'),
  path('locations/<str:token>/<slug:slug>/', views.LocationDetailView.as_view(), name='location_detail'),
  path('locations/<str:token>/', views.LocationDetailView.as_view(), name='location_detail_by_token'),
]
