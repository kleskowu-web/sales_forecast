"""forecasts/views.py — 預測 View 層"""
import json
from datetime import date

from dateutil.relativedelta import relativedelta
from django.contrib import messages
from django.db.models import Sum, Avg
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView

from forecasts.models import SalesForecast
from forecasts.services import ForecastService
from products.models import Product
from sales.models import DailySales


class ForecastListView(ListView):
    """所有商品的最新預測摘要"""
    template_name    = 'forecasts/forecast_list.html'
    context_object_name = 'forecasts'
    paginate_by      = 30

    def get_queryset(self):
        today      = timezone.localdate()
        next_month = today + relativedelta(months=1)
        return (
            SalesForecast.objects
            .filter(
                forecast_year=next_month.year,
                forecast_month=next_month.month,
            )
            .select_related('product')
            .order_by('product__product_code')
        )

    def get_context_data(self, **kwargs):
        ctx        = super().get_context_data(**kwargs)
        today      = timezone.localdate()
        next_month = today + relativedelta(months=1)
        ctx['current_year']  = next_month.year
        ctx['current_month'] = next_month.month
        return ctx


class ForecastDetailView(View):
    """單一商品的預測詳情（含歷史銷售圖表資料）"""
    template_name = 'forecasts/forecast_detail.html'

    def get(self, request, product_code):
        product   = get_object_or_404(Product, pk=product_code)
        forecasts = (
            SalesForecast.objects
            .filter(product=product)
            .order_by('forecast_year', 'forecast_month')
        )

        # 近 12 個月歷史銷售（供圖表）
        today       = timezone.localdate()
        history_qs  = (
            DailySales.objects
            .filter(
                product=product,
                sale_date__year__gte=today.year - 1,
            )
            .values('sale_date__year', 'sale_date__month')
            .annotate(total_qty=Sum('quantity_sold'), avg_price=Avg('unit_price'))
            .order_by('sale_date__year', 'sale_date__month')
        )

        history_data = [
            {
                'label':     f"{r['sale_date__year']}/{r['sale_date__month']:02d}",
                'qty':       r['total_qty'],
                'avg_price': float(r['avg_price']),
            }
            for r in history_qs
        ]

        forecast_data = [
            {
                'label':     f.period_label,
                'qty':       f.forecast_qty,
                'lower':     f.lower_bound,
                'upper':     f.upper_bound,
                'has_promo': f.has_promotion,
            }
            for f in forecasts
        ]

        return render(request, self.template_name, {
            'product':        product,
            'forecasts':      forecasts,
            'history_json':   json.dumps(history_data, ensure_ascii=False),
            'forecast_json':  json.dumps(forecast_data, ensure_ascii=False),
        })


class RunForecastView(View):
    """手動觸發單一商品預測（POST）"""

    def post(self, request, product_code):
        product = get_object_or_404(Product, pk=product_code)
        try:
            svc     = ForecastService(product_code)
            results = svc.run()
            messages.success(
                request,
                f'品號 {product_code} 預測完成，已更新 {len(results)} 個月的預測。'
            )
        except Exception as e:
            messages.error(request, f'預測失敗：{e}')
        return redirect('forecasts:detail', product_code=product_code)


class ForecastApiView(View):
    """REST-style API：回傳 JSON 格式預測資料（供前端圖表）"""

    def get(self, request, product_code):
        product   = get_object_or_404(Product, pk=product_code)
        forecasts = SalesForecast.objects.filter(product=product).order_by(
            'forecast_year', 'forecast_month'
        )
        data = [
            {
                'year':             f.forecast_year,
                'month':            f.forecast_month,
                'forecast_qty':     f.forecast_qty,
                'lower_bound':      f.lower_bound,
                'upper_bound':      f.upper_bound,
                'seasonal_index':   f.seasonal_index,
                'has_promotion':    f.has_promotion,
                'promotion_price':  str(f.promotion_price) if f.promotion_price else None,
            }
            for f in forecasts
        ]
        return JsonResponse({'product_code': product_code, 'forecasts': data})
