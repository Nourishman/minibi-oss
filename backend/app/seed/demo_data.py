"""首次启动自动生成：内置 SQLite 演示库（销售数据 + 视图）与示例看板。"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import date, timedelta

from ..config import DEMO_DB_PATH
from ..database import SessionLocal
from ..models import Dashboard, DataSource, Dataset

PRODUCTS = [
    ("家电", "变频空调", 3299), ("家电", "智能电视", 4599), ("家电", "滚筒洗衣机", 2399), ("家电", "对开门冰箱", 2899),
    ("数码", "智能手机", 4999), ("数码", "平板电脑", 2999), ("数码", "蓝牙耳机", 599), ("数码", "智能手表", 1399),
    ("家居", "记忆棉床垫", 1599), ("家居", "实木茶几", 899), ("家居", "空气净化器", 1099), ("家居", "智能台灯", 199),
    ("服饰", "羽绒服", 799), ("服饰", "运动鞋", 499), ("服饰", "牛仔裤", 299), ("服饰", "纯棉衬衫", 199),
    ("食品", "坚果礼盒", 128), ("食品", "精品咖啡豆", 88), ("食品", "进口红酒", 299), ("食品", "有机牛奶", 69),
]
CATEGORY_WEIGHTS = {"家电": 0.18, "数码": 0.24, "家居": 0.16, "服饰": 0.22, "食品": 0.20}
REGION_WEIGHTS = {"华东": 0.35, "华南": 0.25, "华北": 0.25, "西南": 0.15}
REGION_PROVINCES = {
    "华东": ["上海", "江苏", "浙江", "山东"],
    "华南": ["广东", "广西", "福建"],
    "华北": ["北京", "天津", "河北"],
    "西南": ["四川", "重庆", "云南"],
}
CHANNEL_WEIGHTS = {"线上": 0.45, "线下": 0.35, "分销": 0.20}
SEASONAL = {3: 1.05, 6: 1.35, 9: 1.10, 11: 1.60, 12: 1.35}


def generate_demo_db() -> None:
    if DEMO_DB_PATH.exists():
        return
    random.seed(42)
    con = sqlite3.connect(str(DEMO_DB_PATH))
    con.executescript(
        """
        CREATE TABLE sales_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_no TEXT NOT NULL,
            order_date DATE NOT NULL,
            region TEXT NOT NULL,
            province TEXT NOT NULL,
            category TEXT NOT NULL,
            product TEXT NOT NULL,
            channel TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            discount REAL NOT NULL DEFAULT 1.0,
            sales_amount REAL NOT NULL,
            cost REAL NOT NULL,
            profit REAL NOT NULL
        );
        CREATE INDEX idx_sales_date ON sales_records(order_date);
        CREATE INDEX idx_sales_region ON sales_records(region);
        CREATE INDEX idx_sales_category ON sales_records(category);
        """
    )

    # 日期权重：整体增长 + 大促季节性
    start, end = date(2024, 1, 1), date(2025, 6, 30)
    days: list[tuple[date, float]] = []
    d = start
    while d <= end:
        month_idx = (d.year - 2024) * 12 + d.month - 1
        factor = SEASONAL.get(d.month, 1.0) * (1.0 + 0.02 * month_idx)
        days.append((d, factor))
        d += timedelta(days=1)
    weights = [w for _, w in days]

    by_cat: dict[str, list] = {}
    for cat, name, price in PRODUCTS:
        by_cat.setdefault(cat, []).append((name, price))
    cats = list(CATEGORY_WEIGHTS)
    cat_ws = [CATEGORY_WEIGHTS[c] for c in cats]
    regions = list(REGION_WEIGHTS)
    region_ws = [REGION_WEIGHTS[r] for r in regions]
    channels = list(CHANNEL_WEIGHTS)
    ch_ws = [CHANNEL_WEIGHTS[c] for c in channels]
    qty_opts, qty_ws = [1, 2, 3, 4, 5, 6, 8], [0.30, 0.25, 0.18, 0.12, 0.08, 0.04, 0.03]
    disc_opts, disc_ws = [1.0, 0.95, 0.9, 0.85, 0.7], [0.60, 0.20, 0.12, 0.05, 0.03]

    rows: list[tuple] = []
    seq = 0

    def make_order(order_date: date, bulk: bool = False) -> None:
        nonlocal seq
        cat = random.choices(cats, cat_ws)[0]
        product, price = random.choices(by_cat[cat], weights=[0.35, 0.3, 0.2, 0.15])[0]
        region = random.choices(regions, region_ws)[0]
        province = random.choice(REGION_PROVINCES[region])
        channel = random.choices(channels, ch_ws)[0]
        qty = random.choices(range(20, 51), None)[0] if bulk else random.choices(qty_opts, qty_ws)[0]
        discount = 0.7 if bulk else random.choices(disc_opts, disc_ws)[0]
        unit_price = round(price * random.uniform(0.95, 1.05), 2)
        sales = round(qty * unit_price * discount, 2)
        cost = round(qty * unit_price * random.uniform(0.55, 0.75), 2)
        profit = round(sales - cost, 2)
        seq += 1
        rows.append(
            (f"SO{order_date.strftime('%Y%m%d')}{seq:05d}", order_date.isoformat(), region, province,
             cat, product, channel, qty, unit_price, discount, sales, cost, profit)
        )

    for _ in range(7000):
        order_date = random.choices(days, weights)[0][0]
        make_order(order_date)

    # 异常注入：双11 / 618 大促尖峰
    for d0, n in [(date(2024, 11, 11), 60), (date(2025, 6, 18), 50)]:
        for _ in range(n):
            make_order(d0, bulk=True)
    # 异常注入：一笔成本录入错误（利润为大幅负值）
    seq += 1
    rows.append((f"SO20250315{seq:05d}", "2025-03-15", "华东", "上海", "家电", "智能电视", "线上",
                 2, 4599.0, 1.0, 9198.0, 54198.0, -45000.0))

    con.executemany(
        "INSERT INTO sales_records (order_no, order_date, region, province, category, product, "
        "channel, quantity, unit_price, discount, sales_amount, cost, profit) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    con.execute(
        """
        CREATE VIEW v_monthly_sales AS
        SELECT STRFTIME('%Y-%m', order_date) AS month,
               region,
               category,
               SUM(sales_amount) AS total_sales,
               SUM(cost)         AS total_cost,
               SUM(profit)       AS total_profit,
               SUM(quantity)     AS total_qty,
               COUNT(*)          AS order_count
        FROM sales_records
        GROUP BY month, region, category
        """
    )
    con.commit()
    con.close()


def _get_or_create_dataset(db, name: str, ds_id: int, kind: str, source: str, desc: str = "") -> Dataset:
    obj = db.query(Dataset).filter_by(name=name).first()
    if obj:
        return obj
    obj = Dataset(name=name, datasource_id=ds_id, kind=kind, source=source, description=desc)
    db.add(obj)
    db.flush()
    return obj


def ensure_seed() -> None:
    generate_demo_db()
    from ..utils.crypto import encrypt  # noqa: F401

    db = SessionLocal()
    try:
        ds = db.query(DataSource).filter_by(is_demo=True).first()
        if not ds:
            ds = DataSource(
                name="演示数据源（内置）",
                db_type="sqlite",
                database=str(DEMO_DB_PATH),
                is_demo=True,
                description="内置销售演示库，开箱即用",
            )
            db.add(ds)
            db.flush()

        d1 = _get_or_create_dataset(db, "销售明细", ds.id, "table", "sales_records", "演示销售订单事实表")
        d2 = _get_or_create_dataset(db, "月度销售汇总（视图）", ds.id, "view", "v_monthly_sales", "演示数据库视图")

        if not db.query(Dashboard).filter_by(name="销售经营看板").first():
            layout = {
                "version": 1,
                "grid": {"cols": 12, "rowHeight": 30},
                "items": [
                    {"i": "k1", "x": 0, "y": 0, "w": 3, "h": 5, "type": "kpi", "title": "销售总额",
                     "datasetId": d1.id,
                     "data": {"measures": [{"field": "sales_amount", "agg": "sum", "alias": "total_sales"}]},
                     "style": {"palette": "default", "valueFormat": "money", "suffix": "元"}},
                    {"i": "k2", "x": 3, "y": 0, "w": 3, "h": 5, "type": "kpi", "title": "利润总额",
                     "datasetId": d1.id,
                     "data": {"measures": [{"field": "profit", "agg": "sum", "alias": "total_profit"}]},
                     "style": {"palette": "default", "valueFormat": "money", "suffix": "元"}},
                    {"i": "k3", "x": 6, "y": 0, "w": 3, "h": 5, "type": "kpi", "title": "订单数",
                     "datasetId": d1.id,
                     "data": {"measures": [{"field": "*", "agg": "count", "alias": "order_count"}]},
                     "style": {"palette": "default", "valueFormat": "number", "suffix": "单"}},
                    {"i": "k4", "x": 9, "y": 0, "w": 3, "h": 5, "type": "kpi", "title": "销售数量",
                     "datasetId": d1.id,
                     "data": {"measures": [{"field": "quantity", "agg": "sum", "alias": "total_qty"}]},
                     "style": {"palette": "default", "valueFormat": "number", "suffix": "件"}},
                    {"i": "c1", "x": 0, "y": 5, "w": 8, "h": 12, "type": "chart", "subtype": "line",
                     "title": "月度销售额趋势", "datasetId": d1.id,
                     "data": {
                         "dimensions": [{"field": "order_date", "grain": "month"}],
                         "measures": [{"field": "sales_amount", "agg": "sum", "alias": "total_sales"}],
                         "sorts": [{"field": "order_date", "dir": "asc"}],
                     },
                     "style": {"palette": "default", "legend": True, "smooth": True}},
                    {"i": "c2", "x": 8, "y": 5, "w": 4, "h": 12, "type": "chart", "subtype": "pie",
                     "title": "品类销售额占比", "datasetId": d1.id,
                     "data": {
                         "dimensions": [{"field": "category"}],
                         "measures": [{"field": "sales_amount", "agg": "sum", "alias": "total_sales"}],
                     },
                     "style": {"palette": "default", "legend": True, "donut": False}},
                    {"i": "c3", "x": 0, "y": 17, "w": 6, "h": 12, "type": "chart", "subtype": "bar",
                     "title": "各大区销售额与利润", "datasetId": d1.id,
                     "data": {
                         "dimensions": [{"field": "region"}],
                         "measures": [{"field": "sales_amount", "agg": "sum", "alias": "total_sales"},
                                      {"field": "profit", "agg": "sum", "alias": "total_profit"}],
                     },
                     "style": {"palette": "default", "legend": True, "horizontal": False, "stack": False}},
                    {"i": "c4", "x": 6, "y": 17, "w": 6, "h": 12, "type": "table", "title": "销售明细",
                     "datasetId": d1.id,
                     "data": {
                         "dimensions": [{"field": "order_no"}, {"field": "order_date"}, {"field": "region"},
                                        {"field": "category"}, {"field": "product"}, {"field": "channel"},
                                        {"field": "quantity"}, {"field": "sales_amount"}, {"field": "profit"}],
                         "measures": [],
                         "sorts": [{"field": "order_date", "dir": "desc"}],
                         "limit": 50,
                     },
                     "style": {"palette": "default"}},
                ],
            }
            db.add(Dashboard(
                name="销售经营看板",
                description="内置示例看板：KPI + 趋势 + 占比 + 对比 + 明细",
                layout=json.dumps(layout, ensure_ascii=False),
            ))
        db.commit()
    finally:
        db.close()
