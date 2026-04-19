"""forecasts/admin.py"""
from django.contrib import admin
from forecasts.models import SalesForecast


@admin.register(SalesForecast)
class SalesForecastAdmin(admin.ModelAdmin):
    list_display   = (
        'product', 'forecast_year', 'forecast_month',
        'forecast_qty', 'lower_bound', 'upper_bound',
        'seasonal_index', 'has_promotion', 'updated_at',
    )
    list_filter    = ('forecast_year', 'forecast_month', 'has_promotion')
    search_fields  = ('product__product_code', 'product__name')
    readonly_fields = ('created_at', 'updated_at')
    ordering       = ('product', 'forecast_year', 'forecast_month')
