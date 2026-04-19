"""sales/urls.py"""
from django.urls import path
from sales import views

app_name = 'sales'

urlpatterns = [
    path('',                           views.SalesDashboardView.as_view(), name='dashboard'),
    path('<str:product_code>/',        views.ProductSalesView.as_view(),   name='product'),
]
