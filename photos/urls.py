from django.urls import path

from . import views

app_name = 'photos'

urlpatterns = [
  path('<str:token>/image/', views.photo_image, name='image'),
  path('<str:token>/thumb/<slug:size>/', views.photo_thumbnail, name='thumbnail'),
]
