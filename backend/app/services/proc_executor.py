"""存储过程执行器：MySQL CALL / SQL Server EXEC / PostgreSQL CALL 与 SELECT * FROM func()。"""
from __future__ import annotations

from sqlalchemy import text

from .engine_manager import get_engine, quote_ident, quote_pg_qualified, _rows_to_dicts


def execute_statement(ds, sql: str, limit: int = 1000, result_index: int = 1, include_all: bool = False) -> dict:
    """执行一条已渲染的存储过程语句（EXEC / CALL / SELECT FROM func）。

    支持多结果集：result_index 指定以第几个结果集为准（默认第 1 个）；
    include_all=True 时附带全部结果集（每集行数同样截断到 limit），用于预览页签展示。
    """
    import time as _time

    start = _time.time()
    limit = max(1, min(int(limit), 50000))
    result_index = max(1, int(result_index or 1))

    sets = []
    with get_engine(ds).connect() as con:
        raw = con.connection  # 底层 pyodbc 连接，直接用游标遍历多结果集
        cur = raw.cursor()
        cur.execute(sql)
        while True:
            cols = [str(d[0]) for d in cur.description] if cur.description else []
            if cols:
                raw_rows = cur.fetchmany(limit + 1)
                truncated = len(raw_rows) > limit
                cols_out, rows = _rows_to_dicts(cols, raw_rows[:limit])
                sets.append({
                    "index": len(sets) + 1,
                    "columns": cols_out,
                    "rows": rows,
                    "row_count": len(rows),
                    "truncated": truncated,
                })
            if not cur.nextset():
                break
            if len(sets) >= 10:
                break
        cur.close()

    if not sets:
        return {"columns": [], "rows": [], "row_count": 0, "truncated": False,
                "elapsed_ms": int((_time.time() - start) * 1000), "sql": sql,
                "result_sets": [], "result_count": 0}
    if result_index > len(sets):
        raise ValueError(f"该存储过程只返回了 {len(sets)} 个结果集，无法取第 {result_index} 个；请调整「结果集」设置")

    selected = sets[result_index - 1]
    out = {
        "columns": selected["columns"],
        "rows": selected["rows"],
        "row_count": selected["row_count"],
        "truncated": selected["truncated"],
        "elapsed_ms": int((_time.time() - start) * 1000),
        "sql": sql,
        "result_count": len(sets),
        "result_sets": sets if include_all else [
            {k: s[k] for k in ("index", "columns", "row_count", "truncated")} for s in sets
        ],
    }
    return out


def execute_proc(ds, name: str, params: list | None = None, mode: str = "call", limit: int = 1000) -> dict:
    """执行存储过程/函数并返回第一个结果集。mode: call | select_from"""
    params = params or []
    dialect = ds.db_type
    if dialect == "sqlite":
        raise ValueError("SQLite 不支持存储过程，可改用视图或自定义 SQL")

    binds = {f"p{i}": v for i, v in enumerate(params)}
    ph = ", ".join(f":p{i}" for i in range(len(params)))

    if dialect == "mysql":
        sql = f"CALL {quote_ident(name, dialect)}({ph})"
    elif dialect == "sqlserver":
        sql = f"EXEC {quote_ident(name, dialect)} {ph}".rstrip()
    elif dialect == "postgresql":
        qname = quote_pg_qualified(name)
        if mode == "select_from":
            sql = f"SELECT * FROM {qname}({ph})".rstrip()
        else:
            sql = f"CALL {qname}({ph})".rstrip()
    else:
        raise ValueError(f"方言 {dialect} 暂不支持存储过程")

    import time as _time

    start = _time.time()
    with get_engine(ds).connect() as con:
        result = con.execute(text(sql), binds)
        try:
            keys = list(result.keys())
            raw = result.fetchmany(max(1, min(int(limit), 50000)) + 1)
        except Exception:  # 无结果集的过程（纯 CALL）
            keys, raw = [], []
    truncated = len(raw) > limit
    cols, rows = _rows_to_dicts(keys, raw[:limit])
    return {
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "elapsed_ms": int((_time.time() - start) * 1000),
        "sql": sql,
    }
