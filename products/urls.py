"""products/urls.py"""
from django.urls import path
from products import views

app_name = 'products'

urlpatterns = [
    path('',                    views.ProductListView.as_view(),   name='list'),
    path('<str:product_code>/', views.ProductDetailView.as_view(), name='detail'),
]
