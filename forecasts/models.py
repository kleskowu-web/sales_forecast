"""forecasts/models.py — 銷售預測結果資料表"""
from django.db import models
from products.models import Product


class SalesForecast(models.Model):
    """銷售預測結果 — 每個月份一筆記錄"""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='forecasts',
        verbose_name='商品',
    )
    forecast_year  = models.PositiveSmallIntegerField(verbose_name='預測年份')
    forecast_month = models.PositiveSmallIntegerField(verbose_name='預測月份')

    # ── 預測結果 ──
    forecast_qty = models.PositiveIntegerField(verbose_name='預測銷量')
    lower_bound  = models.PositiveIntegerField(verbose_name='預測下界（-信心區間）')
    upper_bound  = models.PositiveIntegerField(verbose_name='預測上界（+信心區間）')

    # ── 計算依據 ──
    seasonal_index   = models.FloatField(verbose_name='季節指數')
    trend_qty        = models.FloatField(verbose_name='趨勢預測值')
    has_promotion    = models.BooleanField(default=False, verbose_name='有活動')
    promotion_price  = models.DecimalField(
        max_digits=10, decimal_places=2,
        null=True, blank=True,
        verbose_name='活動售價',
    )
    price_elasticity = models.FloatField(
        default=-1.5,
        verbose_name='價格彈性',
    )

    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新時間')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='建立時間')

    class Meta:
        db_table = 'sales_forecast'
        verbose_name = '銷售預測'
        verbose_name_plural = '銷售預測列表'
        unique_together = ('product', 'forecast_year', 'forecast_month')
        ordering = ['product', 'forecast_year', 'forecast_month']
        indexes = [
            models.Index(
                fields=['forecast_year', 'forecast_month'],
                name='idx_forecast_period',
            ),
        ]

    def __str__(self):
        return (
            f'{self.product_id} | '
            f'{self.forecast_year}/{self.forecast_month:02d} | '
            f'預測 {self.forecast_qty}'
        )

    @property
    def period_label(self):
        return f'{self.forecast_year}/{self.forecast_month:02d}'
