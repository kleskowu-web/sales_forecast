"""products/admin.py"""
from django.contrib import admin
from products.models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display  = ('product_code', 'name', 'category', 'cost_price', 'list_price', 'gross_margin', 'is_active')
    list_filter   = ('category', 'is_active')
    search_fields = ('product_code', 'name')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('基本資料', {'fields': ('product_code', 'name', 'category', 'unit', 'is_active')}),
        ('價格', {'fields': ('cost_price', 'list_price')}),
        ('時間戳記', {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )
