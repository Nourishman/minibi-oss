"""图表配置 -> 聚合 SQL。标识符一律加引号、值一律参数绑定、日期粒度按方言翻译。"""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..config import MAX_QUERY_LIMIT
from .engine_manager import quote_ident

AGG_FUNCS = {"sum", "avg", "count", "count_distinct", "max", "min"}
GRAINS = {"year", "quarter", "month", "day"}
_FILTER_OPS = {"eq": "=", "ne": "<>", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}


def sanitize_ident(name: str) -> str:
    s = re.sub(r"\W+", "_", str(name)).strip("_").lower() or "f"
    if s[0].isdigit():
        s = "f_" + s
    return s


def date_expr(field_sql: str, grain: str, dialect: str) -> str:
    if grain not in GRAINS:
        raise ValueError(f"不支持的日期粒度：{grain}")
    if dialect == "mysql":
        return {
            "year": f"CAST(YEAR({field_sql}) AS CHAR)",
            "quarter": f"CONCAT(CAST(YEAR({field_sql}) AS CHAR), '-Q', CAST(QUARTER({field_sql}) AS CHAR))",
            "month": f"CONCAT(CAST(YEAR({field_sql}) AS CHAR), '-', LPAD(CAST(MONTH({field_sql}) AS CHAR), 2, '0'))",
            "day": f"CONCAT(CAST(YEAR({field_sql}) AS CHAR), '-', LPAD(CAST(MONTH({field_sql}) AS CHAR), 2, '0'), '-', LPAD(CAST(DAY({field_sql}) AS CHAR), 2, '0'))",
        }[grain]
    if dialect == "sqlite":
        return {
            "year": f"CAST(STRFTIME('%Y', {field_sql}) AS INTEGER)",
            "quarter": f"CAST(STRFTIME('%Y', {field_sql}) AS INTEGER) || '-Q' || CAST((CAST(STRFTIME('%m', {field_sql}) AS INTEGER) + 2) / 3 AS INTEGER)",
            "month": f"STRFTIME('%Y-%m', {field_sql})",
            "day": f"STRFTIME('%Y-%m-%d', {field_sql})",
        }[grain]
    if dialect == "postgresql":
        return {
            "year": f"TO_CHAR({field_sql}, 'YYYY')",
            "quarter": f"TO_CHAR({field_sql}, 'YYYY\"Q\"Q')",
            "month": f"TO_CHAR({field_sql}, 'YYYY-MM')",
            "day": f"TO_CHAR({field_sql}, 'YYYY-MM-DD')",
        }[grain]
    if dialect == "sqlserver":
        return {
            "year": f"FORMAT({field_sql}, 'yyyy')",
            "quarter": f"FORMAT({field_sql}, 'yyyy\"Q\"q')",
            "month": f"FORMAT({field_sql}, 'yyyy-MM')",
            "day": f"FORMAT({field_sql}, 'yyyy-MM-dd')",
        }[grain]
    if dialect == "oracle":
        return {
            "year": f"TO_CHAR({field_sql}, 'YYYY')",
            "quarter": f"TO_CHAR({field_sql}, 'YYYY\"Q\"Q')",
            "month": f"TO_CHAR({field_sql}, 'YYYY-MM')",
            "day": f"TO_CHAR({field_sql}, 'YYYY-MM-DD')",
        }[grain]
    if dialect == "ansi":
        raise ValueError("该数据库类型不支持自动日期粒度聚合，请在自定义 SQL 中先转好日期字段")
    raise ValueError(f"不支持的方言：{dialect}")


def period_range(value: str, grain: str) -> tuple[str, str]:
    """把日期粒度的展示值（如 2026 / 2026-Q3 / 2026-08 / 2026-08-30）翻译为左闭右开日期区间，
    供下钻时按原始日期字段过滤（兼容各库的 date/datetime 列与 ISO 字符串比较）。"""
    m = re.match(r"^(\d{4})$", value or "")
    if grain == "year" and m:
        y = int(m.group(1))
        return f"{y}-01-01", f"{y + 1}-01-01"
    m = re.match(r"^(\d{4})-?Q([1-4])$", value or "")
    if grain == "quarter" and m:
        y, q = int(m.group(1)), int(m.group(2))
        start = date(y, 3 * (q - 1) + 1, 1)
        end = date(y + 1, 1, 1) if q == 4 else date(y, 3 * q + 1, 1)
        return start.isoformat(), end.isoformat()
    m = re.match(r"^(\d{4})-(\d{2})$", value or "")
    if grain == "month" and m:
        y, mo = int(m.group(1)), int(m.group(2))
        start = date(y, mo, 1)
        end = date(y + 1, 1, 1) if mo == 12 else date(y, mo + 1, 1)
        return start.isoformat(), end.isoformat()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value or "")
    if grain == "day" and m:
        start = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return start.isoformat(), (start + timedelta(days=1)).isoformat()
    raise ValueError(f"无法解析的日期区间值：{value}（粒度 {grain}）")


def measure_expr(agg: str, field_sql: str) -> str:
    if agg == "count":
        return "COUNT(*)" if field_sql in ("*", "") else f"COUNT({field_sql})"
    if agg == "count_distinct":
        return f"COUNT(DISTINCT {field_sql})"
    if agg in ("sum", "avg", "max", "min"):
        return f"{agg.upper()}({field_sql})"
    raise ValueError(f"不支持的聚合方式：{agg}")


def build_chart_sql(
    table_expr: str,
    dialect: str,
    dimensions: list[dict],
    measures: list[dict],
    filters: list[dict] | None = None,
    sorts: list[dict] | None = None,
    limit: int | None = None,
) -> tuple[str, dict, dict]:
    """返回 (sql, params, aliases)。aliases 描述每个维度/度量对应的输出列名。"""
    used_aliases: set[str] = set()

    def unique(alias: str) -> str:
        base, i = alias, 2
        while alias in used_aliases:
            alias = f"{base}_{i}"
            i += 1
        used_aliases.add(alias)
        return alias

    select_parts: list[str] = []
    group_parts: list[str] = []
    params: dict = {}
    field_alias: dict[str, str] = {}  # 原始字段名 -> 输出别名（用于排序）
    dim_meta: list[dict] = []
    meas_meta: list[dict] = []

    for d in dimensions:
        field = d.get("field")
        if not field:
            continue
        qf = quote_ident(field, dialect)
        grain = d.get("grain")
        if grain:
            expr = date_expr(qf, grain, dialect)
            alias = unique(f"{sanitize_ident(field)}_{grain}")
        else:
            expr = qf
            alias = unique(sanitize_ident(field))
        select_parts.append(f"{expr} AS {quote_ident(alias, dialect)}")
        field_alias[field] = alias
        dim_meta.append({"field": field, "grain": grain, "alias": alias})
        if grain:
            group_parts.append(expr)
        else:
            group_parts.append(qf)

    for m in measures:
        agg = m.get("agg", "sum")
        field = m.get("field", "*")
        qf = "*" if field in ("*", "") else quote_ident(field, dialect)
        expr = measure_expr(agg, qf)
        alias = unique(m.get("alias") or f"{agg}_{sanitize_ident(field)}")
        select_parts.append(f"{expr} AS {quote_ident(alias, dialect)}")
        if field not in ("*", ""):
            field_alias.setdefault(field, alias)
        meas_meta.append({"field": field, "agg": agg, "alias": alias})

    if not select_parts:
        raise ValueError("至少需要配置一个维度或度量")

    sql = f"SELECT {', '.join(select_parts)} FROM {table_expr}"

    # 过滤条件统一收集后拼 WHERE（此前直接拼 AND 导致缺少 WHERE 的语法错误）
    where_parts: list[str] = []
    for k, flt in enumerate(filters or []):
        field = flt.get("field")
        op = flt.get("op", "eq")
        if not field:
            continue
        qf = quote_ident(field, dialect)
        if op in _FILTER_OPS:
            where_parts.append(f"{qf} {_FILTER_OPS[op]} :fv{k}")
            params[f"fv{k}"] = flt.get("value")
        elif op in ("in", "notin"):
            values = flt.get("value") or []
            if not values:
                continue
            ph = ", ".join(f":fv{k}_{i}" for i in range(len(values)))
            where_parts.append(f"{qf} {'NOT IN' if op == 'notin' else 'IN'} ({ph})")
            for i, v in enumerate(values):
                params[f"fv{k}_{i}"] = v
        elif op == "like":
            where_parts.append(f"{qf} LIKE :fv{k}")
            params[f"fv{k}"] = flt.get("value")
        elif op == "between":
            where_parts.append(f"{qf} BETWEEN :fv{k}_a AND :fv{k}_b")
            params[f"fv{k}_a"] = flt.get("value")
            params[f"fv{k}_b"] = flt.get("value2")
        elif op == "period":
            # 下钻场景：日期粒度维度被点击后，按展示值还原为原始字段的左闭右开区间
            a, b = period_range(str(flt.get("value") or ""), flt.get("grain") or "month")
            where_parts.append(f"{qf} >= :fv{k}_a AND {qf} < :fv{k}_b")
            params[f"fv{k}_a"] = a
            params[f"fv{k}_b"] = b
        elif op == "notnull":
            where_parts.append(f"{qf} IS NOT NULL")
        elif op == "null":
            where_parts.append(f"{qf} IS NULL")
        else:
            raise ValueError(f"不支持的过滤条件：{op}")
    if where_parts:
        sql += " WHERE " + " AND ".join(where_parts)

    # 明细模式（无度量）不做分组
    if measures and group_parts:
        sql += " GROUP BY " + ", ".join(group_parts)

    order_parts: list[str] = []
    for s in sorts or []:
        field = s.get("field")
        if not field:
            continue
        direction = "DESC" if str(s.get("dir", "asc")).lower() == "desc" else "ASC"
        ref = field_alias.get(field)
        if ref:
            order_parts.append(f"{quote_ident(ref, dialect)} {direction}")
        else:
            order_parts.append(f"{quote_ident(field, dialect)} {direction}")
    if order_parts:
        sql += " ORDER BY " + ", ".join(order_parts)

    if limit:
        limit = max(1, min(int(limit), MAX_QUERY_LIMIT))
        if dialect == "sqlserver":
            sql = sql.replace("SELECT ", f"SELECT TOP {limit} ", 1)
        elif dialect in ("oracle", "ansi"):
            sql += f" FETCH FIRST {limit} ROWS ONLY"
        else:
            sql += f" LIMIT {limit}"
    return sql, params, {"dimensions": dim_meta, "measures": meas_meta}
