"""
sales/management/commands/import_sales.py
------------------------------------------
掃描 ORDS_IN_EC3 目錄，將尚未匯入的 CSV 檔案資料寫入 DailySales。

CSV 格式（ORDS_IN_EC3_yyyyMMddHHmmss.csv）：
  orderDate   YYYYMMDD      銷售日期
  storeId                   門市（不使用）
  supplierId                廠商（不使用）
  itemCode    6碼品號
  orderQty                  銷售數量（負數=退貨）

匯入邏輯：
  1. 以 (orderDate, itemCode) 加總 orderQty（含退貨）
  2. 加總後數量 <= 0 → 略過
  3. 品號不存在於 Product → 略過
  4. 價格/成本：先查當日 PromotionProduct，無活動則取 Product 定價
  5. DailySales unique_together=(product, sale_date)，已存在則更新

執行方式：
  python manage.py import_sales                          # 處理所有新檔
  python manage.py import_sales --dir /other/path       # 自訂目錄
  python manage.py import_sales --reprocess             # 強制重新處理已匯入檔案
  python manage.py import_sales --dry-run               # 試跑，不寫入 DB
"""

import csv
import logging
import traceback
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from products.models import Product
from promotions.models import PromotionProduct
from sales.models import DailySales, SalesImportLog

logger = logging.getLogger(__name__)

CSV_DIR     = Path('/home/klesko/projects/ＧitHub/import_data/ORDS_IN_EC3')
DATE_FORMAT = '%Y%m%d'


class Command(BaseCommand):
    help = '掃描 ORDS_IN_EC3 目錄，將新 CSV 檔案匯入 DailySales'

    # ──────────────────────────────────────────
    # 參數定義
    # ──────────────────────────────────────────
    def add_arguments(self, parser):
        parser.add_argument(
            '--dir',
            default=str(CSV_DIR),
            help=f'CSV 目錄路徑（預設 {CSV_DIR}）',
        )
        parser.add_argument(
            '--reprocess',
            action='store_true',
            help='強制重新處理已匯入過的檔案',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='試跑模式，不寫入資料庫',
        )

    # ──────────────────────────────────────────
    # 主流程
    # ──────────────────────────────────────────
    def handle(self, *args, **options):
        csv_dir   = Path(options['dir'])
        reprocess = options['reprocess']
        dry_run   = options['dry_run']

        if not csv_dir.exists():
            self.stderr.write(f'目錄不存在：{csv_dir}')
            return

        # 取得所有 CSV 檔案，依檔名排序（時間序）
        all_files = sorted(csv_dir.glob('*.csv'))
        if not all_files:
            self.stdout.write('目錄內無 CSV 檔案。')
            return

        # 已處理過的檔名集合
        done_set = set() if reprocess else set(
            SalesImportLog.objects.values_list('filename', flat=True)
        )

        pending = [f for f in all_files if f.name not in done_set]
        self.stdout.write(
            f'共 {len(all_files)} 個檔案，待處理 {len(pending)} 個'
            + (' (dry-run)' if dry_run else '')
        )

        if not pending:
            self.stdout.write('無新檔案需要處理。')
            return

        # 預載商品與活動資料（避免迴圈內重複查詢）
        self.stdout.write('[準備] 載入商品主資料…')
        product_map = self._load_products()
        self.stdout.write(f'      商品數：{len(product_map):,}')

        self.stdout.write('[準備] 載入活動商品資料…')
        promo_map = self._load_promotions()
        self.stdout.write(f'      活動商品筆數：{len(promo_map):,}')

        # 逐檔處理
        total_created = total_updated = total_skipped = 0
        for idx, csv_file in enumerate(pending, 1):
            self.stdout.write(f'[{idx}/{len(pending)}] {csv_file.name}', ending=' → ')
            self.stdout.flush()
            try:
                c, u, s = self._process_file(
                    csv_file, product_map, promo_map, dry_run
                )
                self.stdout.write(f'新增 {c}，更新 {u}，略過 {s}')
                total_created += c
                total_updated += u
                total_skipped += s
                if not dry_run:
                    SalesImportLog.objects.update_or_create(
                        filename=csv_file.name,
                        defaults={
                            'rows_created': c,
                            'rows_updated': u,
                            'rows_skipped': s,
                            'status': SalesImportLog.Status.SUCCESS,
                            'error_msg': '',
                        },
                    )
            except Exception as e:
                err = traceback.format_exc()
                self.stderr.write(f'錯誤：{e}')
                logger.error('[import_sales] 處理 %s 失敗：%s', csv_file.name, err)
                if not dry_run:
                    SalesImportLog.objects.update_or_create(
                        filename=csv_file.name,
                        defaults={
                            'status': SalesImportLog.Status.FAILED,
                            'error_msg': str(e),
                        },
                    )

        self.stdout.write(self.style.SUCCESS(
            f'\n完成！新增 {total_created:,}，更新 {total_updated:,}，略過 {total_skipped:,}'
        ))

    # ──────────────────────────────────────────
    # 處理單一 CSV 檔案
    # ──────────────────────────────────────────
    def _process_file(
        self,
        csv_file: Path,
        product_map: dict,
        promo_map: dict,
        dry_run: bool,
    ) -> tuple[int, int, int]:
        """
        回傳 (created, updated, skipped)
        """
        # Step1: 讀取並加總 (sale_date, itemCode) → qty
        agg: dict[tuple, int] = defaultdict(int)
        with open(csv_file, encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                order_date = row.get('orderDate', '').strip()
                item_code  = row.get('itemCode', '').strip()
                qty_str    = row.get('orderQty', '0').strip()
                try:
                    qty = int(qty_str)
                except ValueError:
                    continue
                agg[(order_date, item_code)] += qty

        # Step2: 逐筆建立 DailySales 物件
        to_create: list[DailySales] = []
        to_update: list[DailySales] = []
        skipped = 0

        # 取本檔已存在於 DB 的 (product_code, sale_date) 集合
        all_codes   = {item_code for _, item_code in agg}
        all_dates   = {order_date for order_date, _ in agg}
        parsed_dates = {}
        for d in all_dates:
            try:
                parsed_dates[d] = datetime.strptime(d, DATE_FORMAT).date()
            except ValueError:
                pass

        existing = set(
            DailySales.objects.filter(
                product_id__in=all_codes,
                sale_date__in=parsed_dates.values(),
            ).values_list('product_id', 'sale_date')
        )

        for (order_date, item_code), total_qty in agg.items():
            # 數量為 0 且無實際異動 → 略過
            if total_qty == 0:
                skipped += 1
                continue

            # 日期格式驗證
            sale_date = parsed_dates.get(order_date)
            if sale_date is None:
                skipped += 1
                continue

            # 品號須存在於 Product
            product_info = product_map.get(item_code)
            if product_info is None:
                skipped += 1
                continue

            # 查活動價格（依 sale_date 判斷）
            promo_info = promo_map.get((item_code, sale_date))
            if promo_info:
                unit_price   = promo_info['price']
                unit_cost    = promo_info['cost']
                is_promotion = True
            else:
                unit_price   = product_info['list_price']
                unit_cost    = product_info['cost_price']
                is_promotion = False

            obj = DailySales(
                product_id     = item_code,
                sale_date      = sale_date,
                quantity_sold  = total_qty,
                unit_price     = unit_price,
                unit_cost      = unit_cost,
                total_amount   = unit_price * total_qty,
                is_promotion   = is_promotion,
            )

            if (item_code, sale_date) in existing:
                to_update.append(obj)
            else:
                to_create.append(obj)

        if not dry_run:
            update_fields = [
                'quantity_sold', 'unit_price', 'unit_cost',
                'total_amount', 'is_promotion',
            ]
            with transaction.atomic():
                if to_create:
                    DailySales.objects.bulk_create(to_create, batch_size=500)
                if to_update:
                    DailySales.objects.bulk_update(
                        to_update, update_fields, batch_size=500
                    )

        return len(to_create), len(to_update), skipped

    # ──────────────────────────────────────────
    # 預載商品主資料
    # ──────────────────────────────────────────
    def _load_products(self) -> dict:
        """回傳 { product_code: {list_price, cost_price} }"""
        return {
            p.product_code: {
                'list_price': p.list_price,
                'cost_price': p.cost_price,
            }
            for p in Product.objects.only('product_code', 'list_price', 'cost_price')
        }

    # ──────────────────────────────────────────
    # 預載活動商品資料（展開日期區間）
    # ──────────────────────────────────────────
    def _load_promotions(self) -> dict:
        """
        回傳 { (product_code, sale_date): {price, cost} }
        將每個活動商品的日期區間展開為逐日 key，方便 O(1) 查詢。
        """
        from datetime import timedelta
        promo_map = {}
        qs = PromotionProduct.objects.select_related('promotion').filter(
            promotion__is_active=True
        ).only(
            'product_id',
            'promotion_price', 'promotion_cost',
            'promotion__start_date', 'promotion__end_date',
        )
        for pp in qs:
            start = pp.promotion.start_date
            end   = pp.promotion.end_date
            delta = (end - start).days
            for i in range(delta + 1):
                d = start + timedelta(days=i)
                promo_map[(pp.product_id, d)] = {
                    'price': pp.promotion_price,
                    'cost':  pp.promotion_cost,
                }
        return promo_map
