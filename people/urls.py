from django.urls import path

from . import views

app_name = 'people'

urlpatterns = [
  path('people/', views.PersonListView.as_view(), name='person_list'),
  path('people/<str:token>/<slug:slug>/', views.PersonDetailView.as_view(), name='person_detail'),
  path('people/<str:token>/', views.PersonDetailView.as_view(), name='person_detail_by_token'),
  path('groups/', views.GroupListView.as_view(), name='group_list'),
  path('groups/<str:token>/<slug:slug>/', views.GroupDetailView.as_view(), name='group_detail'),
  path('groups/<str:token>/', views.GroupDetailView.as_view(), name='group_detail_by_token'),
]
