"""
forecasts/management/commands/run_forecast.py
─────────────────────────────────────────────
手動觸發預測更新的管理命令。

使用方式：
  # 預測所有商品
  python manage.py run_forecast

  # 預測單一品號
  python manage.py run_forecast --product 100001

  # 強制重算（即使近期已跑過）
  python manage.py run_forecast --force
"""
import logging
from django.core.management.base import BaseCommand

logger = logging.getLogger('forecasts')


class Command(BaseCommand):
    help = '手動執行銷售預測更新'

    def add_arguments(self, parser):
        parser.add_argument(
            '--product',
            type=str,
            default=None,
            help='指定單一品號（6 碼數字），不指定則跑全部',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            default=False,
            help='強制重新計算（忽略排程間隔）',
        )

    def handle(self, *args, **options):
        product_code = options['product']

        if product_code:
            self._run_single(product_code)
        else:
            self._run_all()

    def _run_single(self, product_code: str):
        from forecasts.services import ForecastService
        self.stdout.write(f'開始預測品號 {product_code} ...')
        try:
            svc     = ForecastService(product_code)
            results = svc.run()
            self.stdout.write(
                self.style.SUCCESS(
                    f'✓ 品號 {product_code} 預測完成，共 {len(results)} 個月'
                )
            )
            for r in results:
                self.stdout.write(
                    f"  {r['year']}/{r['month']:02d}：預測 {r['forecast_qty']} "
                    f"（{r['lower_bound']} ~ {r['upper_bound']}）"
                    f"{'  [活動月]' if r['has_promotion'] else ''}"
                )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'✗ 品號 {product_code} 失敗：{e}'))

    def _run_all(self):
        from forecasts.services import run_all_forecasts
        self.stdout.write('開始批次預測所有商品 ...')
        result = run_all_forecasts()
        self.stdout.write(
            self.style.SUCCESS(
                f'✓ 批次預測完成 — 成功：{result["success"]}，失敗：{result["error"]}'
            )
        )
