"""products/models.py — 商品資料表"""
from django.db import models
from django.core.validators import RegexValidator


# 品號驗證器：必須為 6 位數字
product_code_validator = RegexValidator(
    regex=r'^\d{6}$',
    message='品號必須為 6 位數字（例如：100001）'
)


class Product(models.Model):
    """商品主檔 — 品號為 6 碼數字"""

    class Category(models.TextChoices):
        FOOD       = 'FOOD',   '食品'
        BEVERAGE   = 'BEV',    '飲料'
        HOUSEHOLD  = 'HOUSE',  '家用品'
        CLOTHING   = 'CLOTH',  '服飾'
        ELECTRONIC = 'ELEC',   '電子'
        OTHER      = 'OTHER',  '其他'

    # 品號：6 位數字，設為主鍵
    product_code = models.CharField(
        max_length=6,
        primary_key=True,
        validators=[product_code_validator],
        verbose_name='品號',
        help_text='6 位數字，例如 100001',
    )
    name = models.CharField(max_length=120, verbose_name='品名')
    category = models.CharField(
        max_length=10,
        choices=Category.choices,
        default=Category.OTHER,
        verbose_name='分類',
    )
    unit = models.CharField(max_length=20, default='個', verbose_name='單位')
    cost_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='成本價',
    )
    list_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        verbose_name='定價',
    )
    is_active = models.BooleanField(default=True, verbose_name='是否上架')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='建立時間')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新時間')

    class Meta:
        db_table = 'product'
        verbose_name = '商品'
        verbose_name_plural = '商品列表'
        ordering = ['product_code']

    def __str__(self):
        return f'[{self.product_code}] {self.name}'

    @property
    def gross_margin(self):
        """毛利率"""
        if self.list_price:
            return round((self.list_price - self.cost_price) / self.list_price * 100, 2)
        return 0
