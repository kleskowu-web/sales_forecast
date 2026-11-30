"""config/urls.py — 主路由"""
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('products/', include('products.urls', namespace='products')),
    path('sales/', include('sales.urls', namespace='sales')),
    path('promotions/', include('promotions.urls', namespace='promotions')),
    path('forecasts/', include('forecasts.urls', namespace='forecasts')),
    path('', include('products.urls', namespace='home')),  # 首頁導向商品列表
]
