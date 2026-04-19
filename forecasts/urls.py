"""forecasts/urls.py"""
from django.urls import path
from forecasts import views

app_name = 'forecasts'

urlpatterns = [
    path('',                              views.ForecastListView.as_view(),  name='list'),
    path('<str:product_code>/',           views.ForecastDetailView.as_view(), name='detail'),
    path('<str:product_code>/run/',       views.RunForecastView.as_view(),    name='run'),
    path('<str:product_code>/api/',       views.ForecastApiView.as_view(),    name='api'),
]
