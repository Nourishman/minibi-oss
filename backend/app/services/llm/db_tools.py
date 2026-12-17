"""AI 数据库查询插件：把已配置的数据源暴露为 AI 可调用的只读查询工具。"""
from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from ...models import AIConfig, DataSource, Dataset, SqlExample
from ..engine_manager import list_objects, preview_object, quote_ident, run_select
from ..sql_guard import validate_select
from ..sql_render import (
    is_proc_statement,
    render_dataset_sql,
    render_proc_statement,
    strip_top_level_order_by,
    validate_proc_statement,
)
from ..proc_executor import execute_proc, execute_statement

# OpenAI function calling 工具定义
DB_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_datasources",
            "description": "列出本系统已配置的数据库数据源（名称、类型、数据库）。查询前先用它确认可用的数据源名称。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_tables",
            "description": "列出指定数据源中的表和视图名称（支持关键字过滤，最多 60 个）。用于先了解库里有哪些表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "datasource": {"type": "string", "description": "数据源名称（来自 list_datasources）"},
                    "keyword": {"type": "string", "description": "可选的名称关键字过滤"},
                },
                "required": ["datasource"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_table",
            "description": "查看指定表的字段结构，并返回 5 行样例数据。写查询前建议先调用它了解字段。",
            "parameters": {
                "type": "object",
                "properties": {
                    "datasource": {"type": "string", "description": "数据源名称"},
                    "table": {"type": "string", "description": "表名或视图名"},
                },
                "required": ["datasource", "table"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_query",
            "description": "在指定数据源上执行只读 SELECT 查询并返回结果（最多 50 行）。仅允许 SELECT / WITH 开头的单条查询，禁止任何增删改。",
            "parameters": {
                "type": "object",
                "properties": {
                    "datasource": {"type": "string", "description": "数据源名称"},
                    "sql": {"type": "string", "description": "完整的只读 SELECT / WITH 查询语句"},
                },
                "required": ["datasource", "sql"],
            },
        },
    },
    # render_chart：客户端伪工具 —— 模型在 run_query 之后调用，前端把最近一次查询结果渲染成图表
    {
        "type": "function",
        "function": {
            "name": "render_chart",
            "description": (
                "把最近一次 run_query 的结果渲染成图表展示给用户。"
                "查询出适合可视化（分组/时间序列/占比）的数据后，建议调用本工具。"
                "x_field 与 y_fields 必须是最近一次 run_query 结果中的列名。饼图只需 1 个数值字段。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["line", "bar", "area", "pie", "rose", "stackbar", "hbar", "funnel", "radar", "gauge", "scatter", "bubble", "wordcloud"],
                        "description": "图表类型",
                    },
                    "title": {"type": "string", "description": "图表标题"},
                    "x_field": {"type": "string", "description": "分类轴字段（结果集列名）"},
                    "y_fields": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "数值字段列表（结果集列名）",
                    },
                },
                "required": ["type", "x_field", "y_fields"],
            },
        },
    },
]

ROW_LIMIT = 50

# 数据集查询工具定义：让 AI 直接使用用户预配置的数据集（已封装口径与参数）
DATASET_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_datasets",
            "description": "列出用户已配置的数据集（已封装好查询口径与参数的查询）。回答用户预设指标类问题时优先使用。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_dataset",
            "description": (
                "执行指定的数据集并返回结果（最多 50 行）。数据集自带的参数默认值自动生效；"
                "用户提到了时间范围等条件时，通过 params 传参覆盖（如 {\"ksrq\": \"2026-01-01\", \"jsrq\": \"2026-07-01\"}）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "dataset": {"type": "string", "description": "数据集名称（来自 list_datasets）"},
                    "params": {
                        "type": "object",
                        "description": "可选的参数覆盖，键值对（数据集定义的参数名 → 值）",
                    },
                },
                "required": ["dataset"],
            },
        },
    },
]


def load_ai_config(db: Session) -> AIConfig:
    cfg = db.query(AIConfig).filter_by(id=1).first()
    if not cfg:
        cfg = AIConfig(id=1)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _allowed_datasources(db: Session, cfg: AIConfig) -> list[DataSource]:
    rows = db.query(DataSource).order_by(DataSource.id).all()
    allowed = cfg.db_tool_datasources or []
    if not allowed:
        return rows
    return [d for d in rows if d.id in allowed]


def _resolve_datasource(db: Session, cfg: AIConfig, name: str) -> DataSource:
    rows = _allowed_datasources(db, cfg)
    for d in rows:
        if d.name == name or str(d.id) == str(name):
            return d
    names = ", ".join(d.name for d in rows) or "（无）"
    raise ValueError(f"数据源「{name}」不存在或未被授权，可用数据源：{names}")


def _exec_dataset_for_ai(row: Dataset, params_override: dict | None, limit: int = ROW_LIMIT) -> tuple[str, dict]:
    """执行数据集（参数默认值 + 覆盖），返回 (给 LLM 的文本, meta)。"""
    ds = row.datasource
    values: dict = {}
    for p in row.sql_params or []:
        if isinstance(p, dict) and p.get("name"):
            values[str(p["name"])] = p.get("value")
    if params_override:
        values.update({str(k): v for k, v in params_override.items() if v not in (None, "")})

    if row.kind in ("table", "view"):
        res = preview_object(ds, row.source, row.kind, limit)
        sql = f"SELECT * FROM {row.source}"
    elif row.kind == "proc":
        res = execute_proc(ds, row.source, row.proc_params or [], row.proc_mode or "call", limit)
        sql = f"{(row.proc_mode or 'call').upper()} {row.source}"
    elif is_proc_statement(row.source):
        rendered = validate_proc_statement(render_proc_statement(row.source, values))
        res = execute_statement(ds, rendered, limit)
        sql = rendered
    else:
        rendered = validate_select(render_dataset_sql(row.source, values))
        if ds.db_type == "sqlserver":
            rendered = strip_top_level_order_by(rendered)
            res = run_select(ds, f"SELECT TOP {limit} * FROM ({rendered}) AS _sub", limit)
        else:
            res = run_select(ds, f"SELECT * FROM ({rendered}) AS _sub LIMIT {limit}", limit)
        sql = rendered

    text = _result_text_for_llm(res)
    meta = {
        "columns": res["columns"],
        "rows": res["rows"],
        "sql": sql,
        "datasource": ds.name,
        "ds_id": ds.id,
        "dataset": row.name,
    }
    return {"text": text, "meta": meta}


def _result_text_for_llm(res: dict) -> str:
    """给模型的查询结果：结构化 columns+rows（前 20 行），便于模型整理成 Markdown 表格。"""
    return json.dumps(
        {
            "ok": True,
            "row_count": res["row_count"],
            "truncated": res["truncated"],
            "columns": res["columns"],
            "rows": res["rows"][:20],
            "hint": "向用户展示数据时请用 Markdown 表格（表头+行，最多 20 行）并说明总行数与是否截断；不要原样粘贴 JSON 或竖线文本。",
        },
        ensure_ascii=False,
    )


def _run_dataset_tool(db: Session, name: str, args: dict) -> dict:
    if name == "list_datasets":
        rows = db.query(Dataset).order_by(Dataset.id).all()
        items = [
            {
                "name": d.name,
                "kind": d.kind,
                "datasource": d.datasource.name if d.datasource else "",
                "params": [p.get("name") for p in (d.sql_params or []) if isinstance(p, dict) and p.get("name")],
                "description": (d.description or "")[:80],
            }
            for d in rows
        ]
        return {
            "text": json.dumps({"ok": True, "datasets": items}, ensure_ascii=False),
            "meta": None,
        }

    dname = str(args.get("dataset") or "").strip()
    row = db.query(Dataset).filter_by(name=dname).first()
    if not row:
        available = "、".join(d.name for d in db.query(Dataset).order_by(Dataset.id).all())
        return {
            "text": json.dumps(
                {"ok": False, "error": f"数据集「{dname}」不存在，可用数据集：{available}"},
                ensure_ascii=False,
            ),
            "meta": None,
        }
    try:
        return _exec_dataset_for_ai(row, args.get("params"))
    except ValueError as exc:
        return {"text": json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), "meta": None}
    except Exception as exc:  # noqa: BLE001
        return {"text": json.dumps({"ok": False, "error": f"数据集执行失败：{exc}"}, ensure_ascii=False), "meta": None}


def run_db_tool(db: Session, name: str, args: dict, cfg: AIConfig) -> dict:
    """执行数据库工具（同步，供线程池调用）。

    返回 {"text": 给 LLM 的文本, "meta": 结构化元数据(可 None)}；
    run_query 的 meta 携带 columns/rows/sql/datasource，供 render_chart 出图使用。
    """
    if not cfg.db_tool_enabled:
        return {"text": json.dumps({"ok": False, "error": "数据库查询工具未启用"}, ensure_ascii=False), "meta": None}

    if name in ("list_datasets", "query_dataset"):
        return _run_dataset_tool(db, name, args)

    ds_name = str(args.get("datasource") or "")
    try:
        if name == "list_datasources":
            rows = _allowed_datasources(db, cfg)
            items = [
                {"name": d.name, "type": d.db_type, "database": d.database or "", "host": d.host or ""}
                for d in rows
            ]
            return {
                "text": json.dumps({"ok": True, "datasources": items}, ensure_ascii=False),
                "meta": None,
            }

        ds = _resolve_datasource(db, cfg, ds_name)

        if name == "list_tables":
            kw = str(args.get("keyword") or "")
            tables = list_objects(ds, "table", search=kw, limit=40)["items"]
            views = list_objects(ds, "view", search=kw, limit=20)["items"]
            names = [t["name"] for t in tables] + [f"{v['name']}（视图）" for v in views]
            return {"text": json.dumps({"ok": True, "total_shown": len(names), "tables": names}, ensure_ascii=False), "meta": None}

        if name == "describe_table":
            table = str(args.get("table") or "")
            from ..engine_manager import get_columns

            cols = get_columns(ds, table)
            prev = preview_object(ds, table, "table", 5)
            return {
                "text": json.dumps(
                    {"ok": True, "table": table, "columns": [{"name": c["name"], "type": c["type"]} for c in cols],
                     "sample_rows": prev["rows"]},
                    ensure_ascii=False, default=str,
                ),
                "meta": None,
            }

        if name == "run_query":
            sql = validate_select(str(args.get("sql") or ""))
            res = run_select(ds, sql, ROW_LIMIT)
            meta = {"columns": res["columns"], "rows": res["rows"], "sql": sql, "datasource": ds.name, "ds_id": ds.id}
            return {"text": _result_text_for_llm(res), "meta": meta}

        return {"text": json.dumps({"ok": False, "error": f"未知工具 {name}"}, ensure_ascii=False), "meta": None}
    except ValueError as exc:
        return {"text": json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), "meta": None}
    except Exception as exc:  # noqa: BLE001
        return {"text": json.dumps({"ok": False, "error": f"执行失败：{exc}"}, ensure_ascii=False), "meta": None}


def _shingles(text: str, size: int = 2) -> set[str]:
    text = re.sub(r"\s+", "", str(text or "")).lower()
    return {text[i : i + size] for i in range(max(0, len(text) - size + 1))}


def find_similar_examples(db: Session, question: str, datasource_id: int | None = None, limit: int = 3) -> list[SqlExample]:
    """按问题文本的 2-gram 重合度检索相似示例（同数据源优先，轻量实现不依赖向量库）。"""
    try:
        rows = db.query(SqlExample).order_by(SqlExample.id.desc()).limit(300).all()
    except Exception:  # noqa: BLE001  表尚未创建等
        return []
    if not rows or not str(question or "").strip():
        return []
    q_sh = _shingles(question)
    scored = []
    for r in rows:
        score = len(q_sh & _shingles(r.question))
        if datasource_id and r.datasource_id == datasource_id:
            score += 2
        if score > 0:
            scored.append((score, r))
    scored.sort(key=lambda x: (-x[0], -x[1].id))
    return [r for _, r in scored[:limit]]


def build_examples_block(examples: list[SqlExample]) -> str:
    if not examples:
        return ""
    lines = ["", "## 相似问题示例（供参考的「问题 → SQL」对，如与当前问题相关请模仿其口径与写法）"]
    for r in examples:
        lines.append(f"问题：{r.question}\nSQL：\n{r.sql_text.strip()}")
    return "\n".join(lines)
