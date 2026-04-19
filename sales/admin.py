"""sales/admin.py"""
from django.contrib import admin
from sales.models import DailySales


@admin.register(DailySales)
class DailySalesAdmin(admin.ModelAdmin):
    list_display  = ('product', 'sale_date', 'quantity_sold', 'unit_price', 'total_amount', 'is_promotion')
    list_filter   = ('is_promotion', 'sale_date')
    search_fields = ('product__product_code', 'product__name')
    date_hierarchy = 'sale_date'
    readonly_fields = ('total_amount', 'created_at')


# ── promotions/admin.py ──────────────────────────────────────────
# (放在同一檔案方便參考，實際請分開)
