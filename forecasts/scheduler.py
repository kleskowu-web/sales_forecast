"""
forecasts/scheduler.py
──────────────────────
APScheduler 排程設定：每 10 天執行一次銷售預測更新。

使用方式：
  在 apps.py 的 ready() 鉤子中呼叫 start()，
  確保 Django 啟動時排程器自動啟動。
"""
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from django.conf import settings
from django_apscheduler.jobstores import DjangoJobStore
from django_apscheduler.models import DjangoJobExecution

logger = logging.getLogger('forecasts')

UPDATE_INTERVAL_DAYS = getattr(settings, 'FORECAST_UPDATE_INTERVAL_DAYS', 10)


def forecast_update_job():
    """
    排程任務主函數：呼叫批次預測服務。
    此函數會被 APScheduler 每 10 天呼叫一次。
    """
    logger.info('[Scheduler] 觸發銷售預測更新任務')
    try:
        from forecasts.services import run_all_forecasts
        result = run_all_forecasts()
        logger.info(f'[Scheduler] 預測更新完成: {result}')
    except Exception as e:
        logger.error(f'[Scheduler] 預測更新失敗: {e}', exc_info=True)


def sales_import_job():
    """
    排程任務：掃描 ORDS_IN_EC3 目錄，匯入新的銷售 CSV 檔案。
    每日 06:00 執行一次。
    """
    logger.info('[Scheduler] 觸發銷售 CSV 匯入任務')
    try:
        from django.core.management import call_command
        call_command('import_sales')
        logger.info('[Scheduler] 銷售 CSV 匯入完成')
    except Exception as e:
        logger.error('[Scheduler] 銷售 CSV 匯入失敗：%s', e, exc_info=True)


def delete_old_job_executions(max_age_days: int = 30):
    """
    清理超過 max_age_days 天的舊排程執行記錄，避免資料庫膨脹。
    """
    DjangoJobExecution.objects.delete_old_job_executions(max_age_days * 86400)


def start():
    """
    啟動背景排程器。
    在 forecasts/apps.py 的 AppConfig.ready() 中呼叫。
    """
    scheduler = BackgroundScheduler(timezone='Asia/Taipei')
    scheduler.add_jobstore(DjangoJobStore(), 'default')

    # ── 主任務：每 10 天更新預測 ──
    scheduler.add_job(
        forecast_update_job,
        trigger=IntervalTrigger(days=UPDATE_INTERVAL_DAYS),
        id='sales_forecast_update',
        name='銷售預測更新（每10天）',
        jobstore='default',
        replace_existing=True,
        misfire_grace_time=3600,   # 允許最多 1 小時的誤差執行
        coalesce=True,             # 若錯過多次只補跑一次
    )

    # ── 銷售匯入：每日 06:00 掃描新 CSV ──
    scheduler.add_job(
        sales_import_job,
        trigger=CronTrigger(hour=6, minute=0, timezone='Asia/Taipei'),
        id='sales_csv_import',
        name='銷售 CSV 匯入（每日 06:00）',
        jobstore='default',
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )

    # ── 維護任務：每天清理舊執行記錄 ──
    scheduler.add_job(
        delete_old_job_executions,
        trigger=IntervalTrigger(days=1),
        id='delete_old_forecast_job_executions',
        name='清理舊排程記錄',
        jobstore='default',
        replace_existing=True,
        misfire_grace_time=300,
    )

    logger.info(
        f'[Scheduler] 排程器啟動，預測更新間隔: {UPDATE_INTERVAL_DAYS} 天'
    )
    scheduler.start()
