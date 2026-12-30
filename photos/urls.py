from django.urls import path

from . import views, views_housekeeping, views_pages

app_name = 'photos'

urlpatterns = [
  path('albums/', views_pages.AlbumListView.as_view(), name='album_list'),
  path('albums/<str:token>/<slug:slug>/', views_pages.AlbumDetailView.as_view(), name='album_detail'),
  path('albums/<str:token>/', views_pages.AlbumDetailView.as_view(), name='album_detail_by_token'),
  path('photos/<str:token>/', views_pages.PhotoDetailView.as_view(), name='photo_detail'),
  path('photos/<str:token>/image/', views.photo_image, name='image'),
  path('photos/<str:token>/thumb/<slug:size>/', views.photo_thumbnail, name='thumbnail'),
  path('housekeeping/', views_housekeeping.housekeeping_view, name='housekeeping'),
]
