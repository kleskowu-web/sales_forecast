"""promotions/models.py — 檔期活動"""
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone
from products.models import Product


class Promotion(models.Model):
    """檔期活動主檔 — 含活動價格、成本及時間區間"""

    class PromotionType(models.TextChoices):
        DISCOUNT     = 'DISCOUNT',  '折扣活動'
        BUNDLE       = 'BUNDLE',    '組合優惠'
        CLEARANCE    = 'CLEAR',     '清倉特賣'
        SEASONAL     = 'SEASON',    '季節活動'
        MEMBER       = 'MEMBER',    '會員限定'

    name = models.CharField(max_length=120, verbose_name='活動名稱')
    promotion_type = models.CharField(
        max_length=10,
        choices=PromotionType.choices,
        default=PromotionType.DISCOUNT,
        verbose_name='活動類型',
    )
    description = models.TextField(blank=True, verbose_name='活動說明')

    # ── 時間區間 ──
    start_date = models.DateField(verbose_name='活動開始日', db_index=True)
    end_date   = models.DateField(verbose_name='活動結束日', db_index=True)

    is_active = models.BooleanField(default=True, verbose_name='是否啟用')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'promotion'
        verbose_name = '檔期活動'
        verbose_name_plural = '檔期活動列表'
        ordering = ['-start_date']
        indexes = [
            models.Index(fields=['start_date', 'end_date'], name='idx_promo_dates'),
        ]

    def __str__(self):
        return f'{self.name} ({self.start_date} ~ {self.end_date})'

    def clean(self):
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise ValidationError('活動開始日不能晚於結束日')

    @property
    def is_current(self):
        """是否為進行中活動"""
        today = timezone.localdate()
        return self.start_date <= today <= self.end_date

    @property
    def duration_days(self):
        return (self.end_date - self.start_date).days + 1


class PromotionProduct(models.Model):
    """活動商品明細 — 記錄各品號的活動價格與成本"""

    promotion = models.ForeignKey(
        Promotion,
        on_delete=models.CASCADE,
        related_name='products',
        verbose_name='所屬活動',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='promotions',
        verbose_name='商品',
    )

    # ── 活動期間定價 ──
    promotion_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='活動售價',
    )
    promotion_cost = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='活動成本',
        help_text='活動期間實際進貨成本（可能因批量採購而不同）',
    )

    # 折扣率（自動計算，存入方便查詢）
    discount_rate = models.DecimalField(
        max_digits=5, decimal_places=4,
        null=True, blank=True,
        verbose_name='折扣率',
        help_text='活動價 / 定價，自動計算',
    )

    # 活動目標銷量（人工設定，供預測參考）
    target_quantity = models.PositiveIntegerField(
        default=0,
        verbose_name='目標銷量',
    )

    class Meta:
        db_table = 'promotion_product'
        verbose_name = '活動商品'
        verbose_name_plural = '活動商品明細'
        unique_together = ('promotion', 'product')

    def __str__(self):
        return f'{self.promotion.name} — {self.product_id}'

    def save(self, *args, **kwargs):
        # 自動計算折扣率
        if self.promotion_price and self.product.list_price:
            self.discount_rate = self.promotion_price / self.product.list_price
        super().save(*args, **kwargs)

    @property
    def promotion_margin(self):
        """活動毛利率"""
        if self.promotion_price:
            return round(
                float(self.promotion_price - self.promotion_cost)
                / float(self.promotion_price) * 100, 2
            )
        return 0
