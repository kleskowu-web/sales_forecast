"""
sales/management/commands/clear_sales.py
-----------------------------------------
清除 DailySales 資料表所有資料。

執行方式：
  python manage.py clear_sales            # 執行前會要求確認
  python manage.py clear_sales --yes      # 跳過確認直接清除
"""

from django.core.management.base import BaseCommand
from sales.models import DailySales


class Command(BaseCommand):
    help = '清除 DailySales 資料表所有資料'

    def add_arguments(self, parser):
        parser.add_argument(
            '--yes',
            action='store_true',
            help='跳過確認，直接清除',
        )

    def handle(self, *args, **options):
        count = DailySales.objects.count()

        if count == 0:
            self.stdout.write('DailySales 資料表已無資料。')
            return

        self.stdout.write(f'目前 DailySales 共 {count:,} 筆資料。')

        if not options['yes']:
            confirm = input('確定要清除所有資料？輸入 yes 確認：')
            if confirm.strip().lower() != 'yes':
                self.stdout.write('已取消。')
                return

        DailySales.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(f'已清除 {count:,} 筆 DailySales 資料。'))
