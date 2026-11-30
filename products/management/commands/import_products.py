"""
products/management/commands/import_products.py
------------------------------------------------
將 ItemBasic_A.csv 與 ItemPrice_A.csv 合併後，匯入 Product 資料表。
匯入全部品項，不做 CatID3 篩選。

欄位對應：
  ItemBasic_A  : ItemCode → product_code
                 ItemNM   → name
  ItemPrice_A  : ItemCost → cost_price   (取今日有效區間的價格)
                 ItemPrice → list_price

執行方式：
  python manage.py import_products \
      --basic  /path/to/ItemBasic_A.csv \
      --price  /path/to/ItemPrice_A.csv \
      [--batch 500]             # 每批寫入筆數，預設 500
      [--dry-run]               # 試跑，不實際寫入資料庫
"""

import csv
import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from products.models import Product

logger = logging.getLogger(__name__)

DATE_FMT = '%Y/%m/%d'   # CSV 日期格式


def _parse_date(s: str) -> date | None:
    """將 'YYYY/MM/DD' 字串轉為 date，失敗回傳 None。"""
    try:
        return date.fromisoformat(s.strip().replace('/', '-'))
    except (ValueError, AttributeError):
        return None


def _is_active_today(row: dict, today: date) -> bool:
    """判斷該列的 EffDateFrom ~ EffDateTo 是否涵蓋今日。"""
    date_from = _parse_date(row.get('EffDateFrom', ''))
    date_to   = _parse_date(row.get('EffDateTo', ''))
    if date_from is None or date_to is None:
        return False
    return date_from <= today <= date_to


class Command(BaseCommand):
    help = '從 ItemBasic_A.csv + ItemPrice_A.csv 匯入商品主資料'

    # ──────────────────────────────────────────
    # 參數定義
    # ──────────────────────────────────────────
    def add_arguments(self, parser):
        parser.add_argument(
            '--basic',
            default='/home/klesko/projects/ＧitHub/import_data/ItemBasic_A.csv',
            help='ItemBasic_A.csv 路徑',
        )
        parser.add_argument(
            '--price',
            default='/home/klesko/projects/ＧitHub/import_data/ItemPrice_A.csv',
            help='ItemPrice_A.csv 路徑',
        )
        parser.add_argument(
            '--batch',
            type=int,
            default=500,
            help='每批寫入筆數（預設 500）',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='試跑模式：僅顯示統計，不寫入資料庫',
        )

    # ──────────────────────────────────────────
    # 主流程
    # ──────────────────────────────────────────
    def handle(self, *args, **options):
        basic_path = Path(options['basic'])
        price_path = Path(options['price'])
        batch_size  = options['batch']
        dry_run     = options['dry_run']

        # 檔案存在檢查
        for p in (basic_path, price_path):
            if not p.exists():
                raise CommandError(f'找不到檔案：{p}')

        today = date.today()
        self.stdout.write(f'基準日期：{today}')

        self.stdout.write(f'[1/3] 讀取價格檔：{price_path.name}')
        price_map = self._load_price(price_path, today)
        self.stdout.write(f'      有效價格筆數：{len(price_map):,}')

        self.stdout.write(f'[2/3] 讀取商品基本檔（全部品項）')
        products = self._load_basic(basic_path, price_map, today)
        self.stdout.write(f'      符合條件筆數：{len(products):,}')

        if dry_run:
            self.stdout.write(self.style.WARNING('*** dry-run 模式，不寫入資料庫 ***'))
            self._preview(products[:10])
            return

        self.stdout.write(f'[3/3] 寫入資料庫（每批 {batch_size} 筆）…')
        created, updated = self._upsert(products, batch_size)

        self.stdout.write(self.style.SUCCESS(
            f'完成！新增 {created:,} 筆，更新 {updated:,} 筆，'
            f'共處理 {created + updated:,} 筆。'
        ))

    # ──────────────────────────────────────────
    # 步驟一：載入有效價格 → dict{ ItemCode: (cost, price) }
    # ──────────────────────────────────────────
    def _load_price(self, path: Path, today: date) -> dict:
        """
        取每個品號今日有效（EffDateFrom <= today <= EffDateTo）的一筆價格。
        """
        price_map = {}
        with open(path, encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                if _is_active_today(row, today):
                    price_map[row['ItemCode'].strip()] = (
                        self._to_decimal(row.get('ItemCost', '0')),
                        self._to_decimal(row.get('ItemPrice', '0')),
                    )
        return price_map

    # ──────────────────────────────────────────
    # 步驟二：載入並篩選商品基本資料
    # ──────────────────────────────────────────
    def _load_basic(self, path: Path, price_map: dict, today: date) -> list:
        """
        讀取全部品項，篩選今日有效（EffDateFrom <= today <= EffDateTo），
        與價格資料合併，回傳 Product 物件清單（尚未寫入 DB）。
        """
        products = []
        skipped_no_price = 0
        skipped_bad_code = 0

        with open(path, encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                # 只取今日有效的版本
                if not _is_active_today(row, today):
                    continue

                code = row['ItemCode'].strip()
                name = row['ItemNM'].strip()

                # 品號必須為 6 位數字
                if not (len(code) == 6 and code.isdigit()):
                    skipped_bad_code += 1
                    logger.warning('品號格式錯誤，略過：%s', code)
                    continue

                cost, price = price_map.get(code, (Decimal('0.00'), Decimal('0.00')))
                if code not in price_map:
                    skipped_no_price += 1

                products.append(Product(
                    product_code=code,
                    name=name[:120],          # 對應欄位 max_length
                    category=Product.Category.OTHER,
                    cost_price=cost,
                    list_price=price,
                    is_active=True,
                ))

        if skipped_no_price:
            self.stdout.write(self.style.WARNING(
                f'      警告：{skipped_no_price:,} 筆在價格檔中找不到有效價格，成本/定價設為 0。'
            ))
        if skipped_bad_code:
            self.stdout.write(self.style.WARNING(
                f'      警告：{skipped_bad_code:,} 筆品號格式不符（非6位數字），已略過。'
            ))
        return products

    # ──────────────────────────────────────────
    # 步驟三：批次 upsert（新增或更新）
    # ──────────────────────────────────────────
    def _upsert(self, products: list, batch_size: int) -> tuple[int, int]:
        """
        MariaDB 相容的 upsert：
          - 新品號 → bulk_create
          - 已存在 → bulk_update（name/category/cost_price/list_price/is_active）
        """
        update_fields = ['name', 'category', 'cost_price', 'list_price', 'is_active']
        created = updated = 0
        total = len(products)

        for start in range(0, total, batch_size):
            batch = products[start:start + batch_size]
            batch_codes = [p.product_code for p in batch]

            # 找出本批中已存在的品號
            existing_codes = set(
                Product.objects.filter(product_code__in=batch_codes)
                               .values_list('product_code', flat=True)
            )

            new_objs = [p for p in batch if p.product_code not in existing_codes]
            upd_objs = [p for p in batch if p.product_code in existing_codes]

            with transaction.atomic():
                if new_objs:
                    Product.objects.bulk_create(new_objs)
                if upd_objs:
                    Product.objects.bulk_update(upd_objs, update_fields)

            created += len(new_objs)
            updated += len(upd_objs)

            done = min(start + batch_size, total)
            self.stdout.write(f'      進度：{done:,} / {total:,}', ending='\r')
            self.stdout.flush()

        self.stdout.write('')   # 換行
        return created, updated

    # ──────────────────────────────────────────
    # 工具函式
    # ──────────────────────────────────────────
    @staticmethod
    def _to_decimal(value: str) -> Decimal:
        try:
            return Decimal(value.strip())
        except (InvalidOperation, AttributeError):
            return Decimal('0.00')

    def _preview(self, products: list):
        """dry-run 時印出前幾筆預覽"""
        self.stdout.write('\n前 10 筆預覽：')
        self.stdout.write(f'{"品號":<8} {"品名":<30} {"成本":>8} {"定價":>8}')
        self.stdout.write('-' * 60)
        for p in products:
            self.stdout.write(
                f'{p.product_code:<8} {p.name[:28]:<30} '
                f'{p.cost_price:>8} {p.list_price:>8}'
            )
