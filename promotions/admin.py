"""promotions/admin.py"""
from django.contrib import admin
from promotions.models import Promotion, PromotionProduct


class PromotionProductInline(admin.TabularInline):
    model       = PromotionProduct
    extra       = 1
    fields      = ('product', 'promotion_price', 'promotion_cost', 'discount_rate', 'target_quantity')
    readonly_fields = ('discount_rate',)


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display  = ('name', 'promotion_type', 'start_date', 'end_date', 'is_current', 'is_active')
    list_filter   = ('promotion_type', 'is_active')
    search_fields = ('name',)
    inlines       = [PromotionProductInline]
    readonly_fields = ('created_at', 'updated_at')


@admin.register(PromotionProduct)
class PromotionProductAdmin(admin.ModelAdmin):
    list_display  = ('promotion', 'product', 'promotion_price', 'promotion_cost', 'discount_rate', 'promotion_margin')
    list_filter   = ('promotion__promotion_type',)
    search_fields = ('product__product_code', 'product__name', 'promotion__name')
    readonly_fields = ('discount_rate',)
