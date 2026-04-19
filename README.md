# 銷售預測系統 — Django 5 + MariaDB

## 專案目錄結構

```
sales_forecast/
├── config/
│   ├── settings.py          # Django 設定（MariaDB、APScheduler）
│   └── urls.py              # 主路由
├── products/                # 商品 App（品號 6 碼）
│   ├── models.py
│   ├── views.py
│   ├── urls.py
│   └── admin.py
├── sales/                   # 每日銷售 App
│   ├── models.py
│   ├── views.py
│   ├── urls.py
│   └── admin.py
├── promotions/              # 檔期活動 App
│   ├── models.py
│   ├── views.py
│   ├── urls.py
│   └── admin.py
├── forecasts/               # 銷售預測 App
│   ├── models.py
│   ├── views.py
│   ├── urls.py
│   ├── admin.py
│   ├── services.py          # 預測核心邏輯
│   ├── scheduler.py         # APScheduler 排程（每10天）
│   ├── apps.py              # ready() 啟動排程器
│   └── management/
│       └── commands/
│           └── run_forecast.py
├── templates/
│   ├── base.html
│   ├── products/
│   ├── sales/
│   ├── promotions/
│   └── forecasts/
└── requirements.txt
```

---

## 快速開始

### 1. 建立 MariaDB 資料庫

```sql
CREATE DATABASE sales_forecast_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER 'sf_user'@'localhost' IDENTIFIED BY 'your_password';
GRANT ALL PRIVILEGES ON sales_forecast_db.* TO 'sf_user'@'localhost';
FLUSH PRIVILEGES;
```

### 2. 安裝依賴

```bash
pip install -r requirements.txt
```

### 3. 設定環境變數（建議）

```bash
export DJANGO_SETTINGS_MODULE=config.settings
export DB_NAME=sales_forecast_db
export DB_USER=sf_user
export DB_PASSWORD=your_password
```

### 4. 執行 Migrations

```bash
python manage.py makemigrations products sales promotions forecasts
python manage.py migrate
```

### 5. 建立超級使用者

```bash
python manage.py createsuperuser
```

### 6. 啟動伺服器

```bash
python manage.py runserver
```
→ 排程器會在 Django 啟動時自動啟動（`forecasts/apps.py` 的 `ready()`）

---

## 手動觸發預測

```bash
# 所有商品
python manage.py run_forecast

# 單一品號
python manage.py run_forecast --product 100001
```

---

## 預測演算法說明

```
預測流程：
  1. 取近 3 年月度歷史銷售資料（DailySales 聚合）
  2. 計算各月季節指數（各月均值 / 全期均值）
  3. 線性回歸計算趨勢（slope & intercept）
  4. 估算價格彈性（促銷 vs 正常月份比較）
  5. 預測目標月份：
       base_qty = trend × seasonal_index
       if promotion:
         adj_qty = base_qty × (1 + elasticity × price_change%)
  6. 計算 ±15%（或 ±25%）信心區間
  7. Upsert 寫入 SalesForecast 資料表
```

## 排程設定

| 任務 | 間隔 | 說明 |
|------|------|------|
| `sales_forecast_update` | 每 10 天 | 批次更新所有商品預測 |
| `delete_old_forecast_job_executions` | 每天 | 清理 30 天前的排程記錄 |

排程狀態可在 Django Admin → `DjangoJob` / `DjangoJobExecution` 查看。

---

## 資料表對應

| Model | 資料表 | 說明 |
|-------|--------|------|
| `Product` | `product` | 品號（6碼）、定價、成本 |
| `DailySales` | `daily_sales` | 每日銷售量、實際售價 |
| `Promotion` | `promotion` | 活動名稱、時間區間 |
| `PromotionProduct` | `promotion_product` | 活動價格、活動成本 |
| `SalesForecast` | `sales_forecast` | 未來3個月預測結果 |
# sales_forecast
