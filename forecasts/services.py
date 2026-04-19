"""
forecasts/services.py
─────────────────────
銷售預測核心服務：
  - 使用 3 年歷史銷售記錄
  - 考量季節因素（月份季節指數）
  - 考量活動價格影響（價格彈性）
  - 預測未來 3 個月的銷量
"""
import logging
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Avg, Q
from django.utils import timezone

logger = logging.getLogger('forecasts')


class ForecastService:
    """銷售預測服務"""

    HISTORY_YEARS   = getattr(settings, 'FORECAST_HISTORY_YEARS', 3)
    MONTHS_AHEAD    = getattr(settings, 'FORECAST_MONTHS_AHEAD', 3)

    # 月份季節指數（1月~12月），預設值可透過歷史資料自動校正
    # 值 > 1.0 = 旺季，< 1.0 = 淡季
    DEFAULT_SEASONAL_INDEX = {
        1:  0.85,   # 農曆年後淡季
        2:  1.20,   # 農曆新年旺季
        3:  0.90,
        4:  0.95,
        5:  1.05,
        6:  1.10,   # 年中慶
        7:  0.95,
        8:  0.90,
        9:  1.00,
        10: 1.05,
        11: 1.25,   # 雙11
        12: 1.30,   # 雙12 / 耶誕
    }

    def __init__(self, product_code: str):
        # 延遲 import 避免循環依賴
        from sales.models import DailySales
        from promotions.models import Promotion, PromotionProduct
        from forecasts.models import SalesForecast

        self.product_code = product_code
        self.DailySales = DailySales
        self.Promotion = Promotion
        self.PromotionProduct = PromotionProduct
        self.SalesForecast = SalesForecast

        self.today = timezone.localdate()
        self.history_start = self.today - relativedelta(years=self.HISTORY_YEARS)

    # ──────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────

    def run(self) -> list[dict]:
        """
        執行完整預測流程，回傳未來 N 個月的預測結果。
        Returns:
            [{'year': int, 'month': int, 'forecast_qty': int,
              'lower_bound': int, 'upper_bound': int,
              'has_promotion': bool, 'seasonal_index': float}, ...]
        """
        logger.info(f'[Forecast] 開始預測品號 {self.product_code}')

        monthly_history = self._get_monthly_history()
        if monthly_history.empty:
            logger.warning(f'[Forecast] 品號 {self.product_code} 無歷史資料，跳過')
            return []

        seasonal_index = self._calculate_seasonal_index(monthly_history)
        trend          = self._calculate_trend(monthly_history)
        price_elasticity = self._estimate_price_elasticity(monthly_history)

        results = []
        for i in range(1, self.MONTHS_AHEAD + 1):
            target_date = self.today + relativedelta(months=i)
            forecast    = self._predict_month(
                target_date, trend, seasonal_index,
                price_elasticity, monthly_history
            )
            results.append(forecast)

        self._save_forecasts(results)
        logger.info(f'[Forecast] 品號 {self.product_code} 預測完成，共 {len(results)} 個月')
        return results

    # ──────────────────────────────────────────────────────────────
    # 資料準備
    # ──────────────────────────────────────────────────────────────

    def _get_monthly_history(self) -> pd.DataFrame:
        """取得月度歷史銷售聚合資料"""
        qs = (
            self.DailySales.objects
            .filter(
                product_id=self.product_code,
                sale_date__gte=self.history_start,
                sale_date__lt=self.today,
            )
            .values('sale_date__year', 'sale_date__month')
            .annotate(
                total_qty=Sum('quantity_sold'),
                avg_price=Avg('unit_price'),
                avg_cost=Avg('unit_cost'),
            )
            .order_by('sale_date__year', 'sale_date__month')
        )

        if not qs.exists():
            return pd.DataFrame()

        df = pd.DataFrame(list(qs))
        df.rename(columns={
            'sale_date__year':  'year',
            'sale_date__month': 'month',
        }, inplace=True)

        df['period'] = pd.to_datetime(
            df[['year', 'month']].assign(day=1)
        )
        df['month_index'] = range(len(df))   # 趨勢用線性索引
        return df

    # ──────────────────────────────────────────────────────────────
    # 季節指數計算
    # ──────────────────────────────────────────────────────────────

    def _calculate_seasonal_index(self, df: pd.DataFrame) -> dict[int, float]:
        """
        以歷史資料計算各月季節指數。
        方法：各月平均銷量 / 全期月均銷量
        """
        if len(df) < 12:
            # 資料不足 12 個月，使用預設指數
            return self.DEFAULT_SEASONAL_INDEX

        monthly_avg = df.groupby('month')['total_qty'].mean()
        overall_avg = df['total_qty'].mean()

        if overall_avg == 0:
            return self.DEFAULT_SEASONAL_INDEX

        seasonal_index = {}
        for m in range(1, 13):
            if m in monthly_avg.index:
                seasonal_index[m] = float(monthly_avg[m] / overall_avg)
            else:
                seasonal_index[m] = self.DEFAULT_SEASONAL_INDEX[m]

        # 正規化：確保年度季節指數總和 = 12
        total = sum(seasonal_index.values())
        return {m: v / total * 12 for m, v in seasonal_index.items()}

    # ──────────────────────────────────────────────────────────────
    # 趨勢計算（線性回歸）
    # ──────────────────────────────────────────────────────────────

    def _calculate_trend(self, df: pd.DataFrame) -> dict:
        """
        線性回歸計算趨勢斜率。
        使用去季節化後的銷量資料進行回歸。
        Returns: {'slope': float, 'intercept': float, 'last_index': int}
        """
        if len(df) < 3:
            return {'slope': 0.0, 'intercept': float(df['total_qty'].mean()), 'last_index': 0}

        x = df['month_index'].values.astype(float)
        y = df['total_qty'].values.astype(float)

        # 簡單線性回歸：y = slope * x + intercept
        coeffs     = np.polyfit(x, y, 1)
        slope      = float(coeffs[0])
        intercept  = float(coeffs[1])
        last_index = int(df['month_index'].iloc[-1])

        logger.debug(
            f'[Trend] {self.product_code} slope={slope:.2f}, '
            f'intercept={intercept:.2f}'
        )
        return {'slope': slope, 'intercept': intercept, 'last_index': last_index}

    # ──────────────────────────────────────────────────────────────
    # 價格彈性估算
    # ──────────────────────────────────────────────────────────────

    def _estimate_price_elasticity(self, df: pd.DataFrame) -> float:
        """
        估算價格彈性（Price Elasticity of Demand）。
        彈性 < 0：價格上漲 → 需求下降（正常商品）
        使用活動期間 vs 非活動期間的價量資料估算。
        """
        # 取促銷與非促銷月份的平均值
        promo_months = (
            self.DailySales.objects
            .filter(
                product_id=self.product_code,
                is_promotion=True,
                sale_date__gte=self.history_start,
            )
            .values('sale_date__year', 'sale_date__month')
            .annotate(avg_qty=Avg('quantity_sold'), avg_price=Avg('unit_price'))
        )
        normal_months = (
            self.DailySales.objects
            .filter(
                product_id=self.product_code,
                is_promotion=False,
                sale_date__gte=self.history_start,
            )
            .values('sale_date__year', 'sale_date__month')
            .annotate(avg_qty=Avg('quantity_sold'), avg_price=Avg('unit_price'))
        )

        if not promo_months.exists() or not normal_months.exists():
            return -1.5  # 預設彈性（一般消費品典型值）

        promo_qty   = float(sum(r['avg_qty']   for r in promo_months)  / promo_months.count())
        promo_price = float(sum(r['avg_price'] for r in promo_months)  / promo_months.count())
        norm_qty    = float(sum(r['avg_qty']   for r in normal_months) / normal_months.count())
        norm_price  = float(sum(r['avg_price'] for r in normal_months) / normal_months.count())

        if norm_price == 0 or norm_qty == 0:
            return -1.5

        pct_qty_change   = (promo_qty   - norm_qty)   / norm_qty
        pct_price_change = (promo_price - norm_price) / norm_price

        if pct_price_change == 0:
            return -1.5

        elasticity = pct_qty_change / pct_price_change
        # 限制彈性範圍避免異常值
        return float(np.clip(elasticity, -5.0, 0.0))

    # ──────────────────────────────────────────────────────────────
    # 月份預測
    # ──────────────────────────────────────────────────────────────

    def _predict_month(
        self,
        target_date: date,
        trend: dict,
        seasonal_index: dict,
        price_elasticity: float,
        df: pd.DataFrame,
    ) -> dict:
        """
        預測指定月份的銷量。

        公式：
          base_qty  = trend_qty × seasonal_index
          if promotion:
            adj_qty = base_qty × (1 + elasticity × price_change_pct)
        """
        from products.models import Product

        target_year  = target_date.year
        target_month = target_date.month

        # 趨勢預測值
        future_index = trend['last_index'] + (target_date.month - self.today.month
                                               + 12 * (target_date.year - self.today.year))
        trend_qty = trend['slope'] * future_index + trend['intercept']
        trend_qty = max(trend_qty, 0)  # 不可為負

        # 季節調整
        s_idx      = seasonal_index.get(target_month, 1.0)
        base_qty   = trend_qty * s_idx

        # 檢查是否有活動
        promo = self._get_promotion_for_month(target_year, target_month)
        has_promotion   = promo is not None
        promotion_price = None
        adj_qty         = base_qty

        if promo:
            try:
                product     = Product.objects.get(pk=self.product_code)
                list_price  = float(product.list_price)
                promo_price = float(promo.promotion_price)
                promotion_price = promo_price

                if list_price > 0:
                    price_change_pct = (promo_price - list_price) / list_price
                    adj_qty = base_qty * (1 + price_elasticity * price_change_pct)
                    adj_qty = max(adj_qty, 0)
            except Exception as e:
                logger.warning(f'[Forecast] 活動調整計算失敗: {e}')

        # 信心區間（±15% 基準，可依資料量縮小）
        confidence = 0.15 if len(df) >= 24 else 0.25
        forecast_qty = max(round(adj_qty), 0)
        lower_bound  = max(round(adj_qty * (1 - confidence)), 0)
        upper_bound  = max(round(adj_qty * (1 + confidence)), 0)

        return {
            'product_code':    self.product_code,
            'year':            target_year,
            'month':           target_month,
            'forecast_qty':    forecast_qty,
            'lower_bound':     lower_bound,
            'upper_bound':     upper_bound,
            'seasonal_index':  round(s_idx, 4),
            'trend_qty':       round(trend_qty, 2),
            'has_promotion':   has_promotion,
            'promotion_price': promotion_price,
            'price_elasticity': round(price_elasticity, 4),
        }

    def _get_promotion_for_month(self, year: int, month: int):
        """取得指定月份的活動商品資料（若有多個取最低價）"""
        month_start = date(year, month, 1)
        # 計算月末
        if month == 12:
            month_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(year, month + 1, 1) - timedelta(days=1)

        promo_product = (
            self.PromotionProduct.objects
            .filter(
                product_id=self.product_code,
                promotion__is_active=True,
                promotion__start_date__lte=month_end,
                promotion__end_date__gte=month_start,
            )
            .order_by('promotion_price')
            .select_related('promotion')
            .first()
        )
        return promo_product

    # ──────────────────────────────────────────────────────────────
    # 儲存預測結果
    # ──────────────────────────────────────────────────────────────

    @transaction.atomic
    def _save_forecasts(self, results: list[dict]):
        """將預測結果寫入資料庫（upsert）"""
        from forecasts.models import SalesForecast
        from products.models import Product

        product = Product.objects.get(pk=self.product_code)
        for r in results:
            SalesForecast.objects.update_or_create(
                product=product,
                forecast_year=r['year'],
                forecast_month=r['month'],
                defaults={
                    'forecast_qty':    r['forecast_qty'],
                    'lower_bound':     r['lower_bound'],
                    'upper_bound':     r['upper_bound'],
                    'seasonal_index':  r['seasonal_index'],
                    'trend_qty':       r['trend_qty'],
                    'has_promotion':   r['has_promotion'],
                    'promotion_price': r.get('promotion_price'),
                    'price_elasticity': r['price_elasticity'],
                    'updated_at':      timezone.now(),
                },
            )


# ──────────────────────────────────────────────────────────────────
# 批次預測（所有商品）
# ──────────────────────────────────────────────────────────────────

def run_all_forecasts():
    """對所有上架商品執行預測（供排程呼叫）"""
    from products.models import Product

    products = Product.objects.filter(is_active=True).values_list('product_code', flat=True)
    success_count = 0
    error_count   = 0

    logger.info(f'[BatchForecast] 開始批次預測，共 {len(products)} 個商品')

    for code in products:
        try:
            svc = ForecastService(code)
            svc.run()
            success_count += 1
        except Exception as e:
            logger.error(f'[BatchForecast] 品號 {code} 預測失敗: {e}', exc_info=True)
            error_count += 1

    logger.info(
        f'[BatchForecast] 批次預測完成 — 成功: {success_count}, 失敗: {error_count}'
    )
    return {'success': success_count, 'error': error_count}
