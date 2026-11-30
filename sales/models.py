"""sales/models.py — 每日銷售資料"""
from django.db import models
from products.models import Product


class SalesImportLog(models.Model):
    """CSV 匯入紀錄，避免重複處理同一檔案"""

    class Status(models.TextChoices):
        SUCCESS = 'success', '成功'
        FAILED  = 'failed',  '失敗'

    filename     = models.CharField(max_length=200, unique=True, verbose_name='檔名')
    imported_at  = models.DateTimeField(auto_now_add=True, verbose_name='匯入時間')
    rows_created = models.IntegerField(default=0, verbose_name='新增筆數')
    rows_updated = models.IntegerField(default=0, verbose_name='更新筆數')
    rows_skipped = models.IntegerField(default=0, verbose_name='略過筆數')
    status       = models.CharField(
        max_length=10, choices=Status.choices,
        default=Status.SUCCESS, verbose_name='狀態',
    )
    error_msg    = models.TextField(blank=True, verbose_name='錯誤訊息')

    class Meta:
        db_table = 'sales_import_log'
        verbose_name = '銷售匯入紀錄'
        verbose_name_plural = '銷售匯入紀錄'
        ordering = ['-imported_at']

    def __str__(self):
        return f'{self.filename} [{self.status}]'


class DailySales(models.Model):
    """每日實際銷售記錄"""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='daily_sales',
        verbose_name='商品',
    )
    sale_date = models.DateField(verbose_name='銷售日期', db_index=True)

    # 銷售數量（負數代表退貨）
    quantity_sold = models.IntegerField(default=0, verbose_name='銷售數量')

    # 銷售金額（當日實際售價 × 數量）
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='當日售價',
        help_text='活動期間為活動價，否則為定價',
    )
    total_amount = models.DecimalField(
        max_digits=14, decimal_places=2,
        verbose_name='銷售金額',
    )

    # 成本（用於計算毛利）
    unit_cost = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='當日成本',
    )

    # 是否為活動期間銷售
    is_promotion = models.BooleanField(default=False, verbose_name='活動銷售')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'daily_sales'
        verbose_name = '每日銷售'
        verbose_name_plural = '每日銷售記錄'
        unique_together = ('product', 'sale_date')
        ordering = ['-sale_date']
        indexes = [
            models.Index(fields=['product', 'sale_date'], name='idx_product_date'),
            models.Index(fields=['sale_date'], name='idx_sale_date'),
        ]

    def __str__(self):
        return f'{self.product_id} | {self.sale_date} | 售出 {self.quantity_sold}'

    def save(self, *args, **kwargs):
        # 自動計算銷售金額
        self.total_amount = self.unit_price * self.quantity_sold
        super().save(*args, **kwargs)

    @property
    def gross_profit(self):
        """毛利金額"""
        return self.total_amount - (self.unit_cost * self.quantity_sold)

    @property
    def gross_margin_rate(self):
        """毛利率"""
        if self.total_amount:
            return round(float(self.gross_profit) / float(self.total_amount) * 100, 2)
        return 0
