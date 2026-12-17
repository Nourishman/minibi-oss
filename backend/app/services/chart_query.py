"""图表取数核心：/charts/data 接口与订阅推送共用，避免两套取数逻辑。"""
import hashlib
import json
import time as _time
from datetime import datetime, timedelta

from sqlalchemy import StaticPool, create_engine, text

from ..config import PROC_ROW_LIMIT
from ..models import Dataset, QueryCache
from .engine_manager import _rows_to_dicts, dialect_of, mongo_rows, quote_ident, run_select, to_jsonable
from .proc_executor import execute_proc, execute_statement
from .sql_builder import build_chart_sql
from .sql_guard import validate_select
from .sql_render import (
    is_proc_statement,
    render_dataset_sql,
    render_proc_statement,
    strip_top_level_order_by,
    validate_proc_statement,
)


def aggregate_rows_locally(columns: list[str], rows: list[dict], req, limit: int) -> dict:
    """把存储过程结果集载入内存 SQLite，再执行聚合查询（支持维度/度量/过滤/排序）。"""
    start = _time.time()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    final_cols: list[str] = []
    seen: set[str] = set()
    for c in columns:
        base = str(c) or "col"
        name, i = base, 2
        while name.lower() in seen:
            name = f"{base}_{i}"
            i += 1
        seen.add(name.lower())
        final_cols.append(name)

    def col_type(vals: list) -> str:
        for v in vals:
            if v is None:
                continue
            if isinstance(v, (bool, int, float)):
                return "NUMERIC"
            return "TEXT"
        return "TEXT"

    cols_sql = ", ".join(
        f'{quote_ident(c, "sqlite")} {col_type([r.get(c) for r in rows[:50]])}' for c in final_cols
    )
    with engine.begin() as con:
        con.exec_driver_sql(f"CREATE TABLE t ({cols_sql})")
        if rows:
            ph = ", ".join(f":c{i}" for i in range(len(final_cols)))
            data = [{f"c{i}": to_jsonable(r.get(columns[i])) for i in range(len(final_cols))} for r in rows]
            con.execute(text(f"INSERT INTO t VALUES ({ph})"), data)

    sql, params, aliases = build_chart_sql(
        '"t"',
        "sqlite",
        req.dimensions,
        req.measures,
        req.filters,
        req.sorts,
        limit,
    )
    with engine.connect() as con:
        result = con.execute(text(sql), params)
        keys = list(result.keys())
        raw = result.fetchmany(limit + 1)
    truncated = len(raw) > limit
    cols, out_rows = _rows_to_dicts(keys, raw[:limit])
    return {
        "columns": cols,
        "rows": out_rows,
        "row_count": len(out_rows),
        "truncated": truncated,
        "sql": sql,
        "aliases": aliases,
        "elapsed_ms": int((_time.time() - start) * 1000),
        "source_rows": len(rows),
    }


def run_chart_request(
    dataset: Dataset,
    dimensions: list,
    measures: list,
    filters: list | None = None,
    sorts: list | None = None,
    limit: int = 1000,
    params: dict | None = None,
) -> dict:
    """按图表配置取数，返回 {columns, rows, aliases, ...}；异常向上抛（ValueError/HTTPException/DB 异常）。"""

    class _Req:
        pass

    req = _Req()
    req.dimensions = dimensions or []
    req.measures = measures or []
    req.filters = filters or []
    req.sorts = sorts or []

    ds = dataset.datasource
    limit = max(1, min(int(limit or 1000), 10000))
    # MongoDB：拉取集合（顶层字段展开）→ 本地内存库完成聚合/过滤/排序
    if dataset.kind == "mongo":
        cols, rows = mongo_rows(ds, dataset.source, max(limit, 1000))
        return aggregate_rows_locally(cols, rows, req, limit)
    if dataset.kind == "proc":
        if ds.db_type == "sqlite":
            raise ValueError("SQLite 数据源的存储过程不受支持，请改用视图或自定义 SQL")
        proc_res = execute_proc(ds, dataset.source, dataset.proc_params or [], dataset.proc_mode or "call", PROC_ROW_LIMIT)
        return aggregate_rows_locally(proc_res["columns"], proc_res["rows"], req, limit)

    if dataset.kind == "sql" and is_proc_statement(dataset.source):
        # EXEC/CALL 存储过程语句：执行过程 -> 本地内存库聚合
        values: dict = {}
        for p in dataset.sql_params or []:
            if isinstance(p, dict) and p.get("name"):
                values[str(p["name"])] = p.get("value")
        if params:
            values.update({str(k): v for k, v in params.items() if v not in (None, "")})
        rendered = validate_proc_statement(render_proc_statement(dataset.source, values))
        proc_res = execute_statement(ds, rendered, PROC_ROW_LIMIT, result_index=dataset.result_index or 1)
        return aggregate_rows_locally(proc_res["columns"], proc_res["rows"], req, limit)

    if dataset.kind == "sql":
        values = {}
        for p in dataset.sql_params or []:
            if isinstance(p, dict) and p.get("name"):
                values[str(p["name"])] = p.get("value")
        if params:
            values.update({str(k): v for k, v in params.items() if v not in (None, "")})
        inner = validate_select(render_dataset_sql(dataset.source, values))
        if ds.db_type == "sqlserver":
            inner = strip_top_level_order_by(inner)
        table_expr = f"({inner}) AS _sub"
    else:
        table_expr = quote_ident(dataset.source, dialect_of(ds.db_type))

    sql, bind, aliases = build_chart_sql(
        table_expr, dialect_of(ds.db_type), req.dimensions, req.measures, req.filters, req.sorts, limit
    )
    result = run_select(ds, sql, limit, bind)
    result["sql"] = sql
    result["aliases"] = aliases
    return result


# ---------------- 同步策略缓存层：cache=准实时(TTL) / daily=离线T+1(按日快照) ----------------
MAX_CACHE_ROWS = 5000
MAX_CACHE_BYTES = 1_500_000


def cache_key(dataset_id: int, dims, meas, filters, sorts, limit, params, daily: bool) -> str:
    base = [dataset_id, dims, meas, filters, sorts, limit, params or {}]
    if daily:  # T+1：key 带日期，每天首访生成当日快照
        base.append(datetime.now().strftime("%Y-%m-%d"))
    raw = json.dumps(base, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def cache_lookup(db, key: str, strategy: str, ttl_min: int) -> dict | None:
    row = db.get(QueryCache, key)
    if not row:
        return None
    if strategy == "cache" and datetime.now() - row.created_at > timedelta(minutes=ttl_min):
        return None
    return row.payload


def cache_store(db, key: str, dataset_id: int, payload: dict) -> None:
    rows = payload.get("rows") or []
    if len(rows) > MAX_CACHE_ROWS:
        return
    try:
        if len(json.dumps(payload, ensure_ascii=False, default=str)) > MAX_CACHE_BYTES:
            return
    except Exception:  # noqa: BLE001
        return
    db.merge(QueryCache(key=key, dataset_id=dataset_id, payload=payload))
    db.query(QueryCache).filter(QueryCache.created_at < datetime.now() - timedelta(days=7)).delete()
    db.commit()
