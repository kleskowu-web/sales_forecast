"""sales/views.py"""
import json
from django.views import View
from django.views.generic import ListView
from django.shortcuts import get_object_or_404, render
from django.db.models import Sum, Avg, Count
from django.utils import timezone
from dateutil.relativedelta import relativedelta

from sales.models import DailySales
from products.models import Product


class SalesDashboardView(View):
    """銷售總覽 Dashboard"""
    template_name = 'sales/dashboard.html'

    def get(self, request):
        today      = timezone.localdate()
        month_start = today.replace(day=1)

        # 本月銷售摘要
        this_month = (
            DailySales.objects
            .filter(sale_date__gte=month_start)
            .aggregate(
                total_qty=Sum('quantity_sold'),
                total_amount=Sum('total_amount'),
            )
        )

        # 近 30 天每日銷售（供圖表）
        daily_qs = (
            DailySales.objects
            .filter(sale_date__gte=today - relativedelta(days=30))
            .values('sale_date')
            .annotate(qty=Sum('quantity_sold'), amount=Sum('total_amount'))
            .order_by('sale_date')
        )
        daily_data = [
            {'date': str(r['sale_date']), 'qty': r['qty'], 'amount': float(r['amount'])}
            for r in daily_qs
        ]

        # 本月銷售 Top 10 商品
        top_products = (
            DailySales.objects
            .filter(sale_date__gte=month_start)
            .values('product_id', 'product__name')
            .annotate(total_qty=Sum('quantity_sold'), total_amt=Sum('total_amount'))
            .order_by('-total_qty')[:10]
        )

        return render(request, self.template_name, {
            'this_month':   this_month,
            'daily_json':   json.dumps(daily_data, ensure_ascii=False),
            'top_products': list(top_products),
            'today':        today,
        })


class ProductSalesView(View):
    """單一商品銷售歷史"""
    template_name = 'sales/product_sales.html'

    def get(self, request, product_code):
        product  = get_object_or_404(Product, pk=product_code)
        today    = timezone.localdate()
        history_start = today - relativedelta(years=1)

        monthly_qs = (
            DailySales.objects
            .filter(product=product, sale_date__gte=history_start)
            .values('sale_date__year', 'sale_date__month')
            .annotate(
                total_qty=Sum('quantity_sold'),
                avg_price=Avg('unit_price'),
                total_amount=Sum('total_amount'),
            )
            .order_by('sale_date__year', 'sale_date__month')
        )

        monthly_data = [
            {
                'label':  f"{r['sale_date__year']}/{r['sale_date__month']:02d}",
                'qty':    r['total_qty'],
                'price':  float(r['avg_price']),
                'amount': float(r['total_amount']),
            }
            for r in monthly_qs
        ]

        return render(request, self.template_name, {
            'product':      product,
            'monthly_json': json.dumps(monthly_data, ensure_ascii=False),
        })
