"""forecasts/apps.py"""
from django.apps import AppConfig


class ForecastsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'forecasts'
    verbose_name = '銷售預測'

    def ready(self):
        """Django 啟動時自動啟動排程器"""
        import os
        # 避免 Django dev server 重載時啟動兩次（runserver 會 fork 一個子程序）
        if os.environ.get('RUN_MAIN') != 'true':
            try:
                from forecasts.scheduler import start
                start()
            except Exception:
                # makemigrations / migrate 階段資料表尚未建立，跳過排程器啟動
                pass
