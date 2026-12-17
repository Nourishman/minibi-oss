"""每日作业：指标历史追加（聚合级增量）+ T+1 快照定时预热。

- snapshot_dashboards：每天把各组件聚合结果追加进 metric_history（无需 CDC，聚合天然 append-only）；
- preheat_daily：为 daily 策略数据集主动生成当日快照，不依赖每天首次访问。
"""
from __future__ import annotations

import json
import logging

from ..models import Dashboard, Dataset, MetricSnapshot, QueryCache
from .chart_query import cache_key, cache_store, run_chart_request

log = logging.getLogger("minibi.history")


def _load_items(dash: Dashboard) -> list[dict]:
    try:
        return (json.loads(dash.layout or "{}") or {}).get("items") or []
    except json.JSONDecodeError:
        return []


def _first_measure_value(measures: list, res: dict) -> float | None:
    """首度量在所有行上的合计（KPI 单行即其值）。"""
    if not measures:
        return None
    m0 = measures[0]
    aliases = (res.get("aliases") or {}).get("measures") or []
    key = next(
        (a["alias"] for a in aliases if a["field"] == m0.get("field") and a["agg"] == m0.get("agg", "sum")),
        None,
    )
    if not key:
        return None
    total = 0.0
    for r in res.get("rows") or []:
        try:
            total += float(r.get(key) or 0)
        except (TypeError, ValueError):
            continue
    return round(total, 2)


def snapshot_dashboards(db, dash_ids: list | None = None) -> int:
    """追加当日指标快照（同一天重复执行为覆盖更新）。"""
    from datetime import datetime

    today = datetime.now().strftime("%Y-%m-%d")
    n = 0
    for dash in db.query(Dashboard).order_by(Dashboard.id).all():
        if dash_ids and dash.id not in dash_ids:
            continue
        for it in _load_items(dash):
            if it.get("type") == "text" or not it.get("datasetId"):
                continue
            ds = db.get(Dataset, it["datasetId"])
            if not ds:
                continue
            data = it.get("data") or {}
            dims, meas = data.get("dimensions") or [], data.get("measures") or []
            if not dims and not meas:
                continue
            try:
                res = run_chart_request(ds, dims, meas, data.get("filters"), data.get("sorts"), min(int(data.get("limit") or 1000), 2000))
            except Exception as exc:  # noqa: BLE001 单组件失败跳过
                log.warning("snapshot %s/%s failed: %s", dash.id, it.get("i"), exc)
                continue
            row = (
                db.query(MetricSnapshot)
                .filter_by(dashboard_id=dash.id, item_i=str(it["i"]), snap_date=today)
                .first()
            )
            if not row:
                row = MetricSnapshot(dashboard_id=dash.id, item_i=str(it["i"]), snap_date=today)
                db.add(row)
            row.title = (it.get("title") or "")[:120]
            row.value = _first_measure_value(meas, res)
            row.row_count = res.get("row_count") or len(res.get("rows") or [])
            row.payload = {
                "columns": res.get("columns"),
                "rows": (res.get("rows") or [])[:200],
                "dimensions": dims,
                "measures": meas,
            }
            n += 1
    db.commit()
    return n


def preheat_daily(db, dash_ids: list | None = None) -> int:
    """为 sync_strategy=daily 的数据集主动生成当日查询快照（已存在则跳过）。"""
    n = 0
    for dash in db.query(Dashboard).order_by(Dashboard.id).all():
        if dash_ids and dash.id not in dash_ids:
            continue
        for it in _load_items(dash):
            if it.get("type") == "text" or not it.get("datasetId"):
                continue
            ds = db.get(Dataset, it["datasetId"])
            if not ds or (ds.sync_strategy or "realtime") != "daily":
                continue
            data = it.get("data") or {}
            key = cache_key(
                ds.id,
                data.get("dimensions"),
                data.get("measures"),
                data.get("filters"),
                data.get("sorts"),
                data.get("limit"),
                None,
                daily=True,
            )
            if db.get(QueryCache, key):
                continue
            try:
                res = run_chart_request(
                    ds, data.get("dimensions"), data.get("measures"), data.get("filters"), data.get("sorts"), data.get("limit")
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("preheat %s/%s failed: %s", dash.id, it.get("i"), exc)
                continue
            cache_store(
                db,
                key,
                ds.id,
                {
                    "columns": res.get("columns"),
                    "rows": res.get("rows"),
                    "aliases": res.get("aliases"),
                    "row_count": res.get("row_count"),
                    "truncated": res.get("truncated"),
                },
            )
            n += 1
    return n
