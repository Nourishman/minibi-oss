"""数据集管理：基于表 / 视图 / 存储过程 / 自定义 SQL 的语义层。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import DataSource, Dataset, QueryCache
from ..schemas import DatasetFieldsIn, DatasetIn, DatasetOut, DatasetPatch, DatasetPreviewIn
from ..services import engine_manager
from ..services.proc_executor import execute_proc, execute_statement
from ..services.sql_guard import validate_select
from ..services.sql_render import (
    is_proc_statement,
    render_dataset_sql,
    render_proc_statement,
    strip_top_level_order_by,
    validate_proc_statement,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])

KINDS = ("table", "view", "proc", "sql", "mongo")


def _friendly_db_error(exc: Exception) -> str:
    """把常见数据库错误翻译成可操作的提示。"""
    msg = str(exc)
    if "无效对象名" in msg or "Invalid object name" in msg:
        return (
            f"预览失败：{msg}\n\n"
            "提示：数据库中不存在该表/视图——请确认数据源指向的数据库是否正确"
            "，或改用 库名.dbo.表名 三段式名称跨库引用。"
        )
    return f"预览失败：{msg}"


def _serialize(ds_row: Dataset) -> dict:
    out = DatasetOut.model_validate(ds_row).model_dump(mode="json")
    out["datasource_name"] = ds_row.datasource.name if ds_row.datasource else ""
    out["datasource_type"] = ds_row.datasource.db_type if ds_row.datasource else ""
    return out


def _clean_sql_params(params) -> list | None:
    """归一化 SQL 参数列表：仅保留有名字的项，同时保留显示名（label）与类型（type）。"""
    if not params:
        return None
    cleaned = []
    for p in params:
        if not (isinstance(p, dict) and str(p.get("name", "")).strip()):
            continue
        item = {"name": str(p["name"]).strip(), "value": p.get("value")}
        if p.get("label"):
            item["label"] = str(p["label"]).strip()
        if p.get("type"):
            item["type"] = str(p["type"])
        cleaned.append(item)
    return cleaned or None


SYNC_STRATEGIES = ("realtime", "cache", "daily")


def _clean_sync_strategy(v) -> str:
    return str(v or "realtime").strip().lower() if str(v or "").strip().lower() in SYNC_STRATEGIES else "realtime"


def _clean_cache_ttl(v) -> int:
    try:
        return max(1, min(1440, int(v or 5)))
    except (TypeError, ValueError):
        return 5


def _param_values(row: Dataset, overrides: dict | None = None) -> dict:
    values: dict = {}
    for p in row.sql_params or []:
        if isinstance(p, dict) and p.get("name"):
            values[str(p["name"])] = p.get("value")
    if overrides:
        values.update({str(k): v for k, v in overrides.items() if v is not None and v != ""})
    return values


def _render_dataset_sql(row: Dataset, overrides: dict | None = None) -> str:
    """渲染自定义 SQL（展平模板块 + 替换参数）并做只读校验。"""
    rendered = render_dataset_sql(row.source, _param_values(row, overrides))
    return validate_select(rendered)


@router.get("")
def list_datasets(db: Session = Depends(get_db)):
    rows = db.query(Dataset).order_by(Dataset.id).all()
    return [_serialize(r) for r in rows]


@router.post("")
def create_dataset(data: DatasetIn, db: Session = Depends(get_db)):
    if data.kind not in KINDS:
        raise HTTPException(400, f"数据集类型必须是 {KINDS}")
    if db.query(Dataset).filter_by(name=data.name).first():
        raise HTTPException(400, "同名数据集已存在")
    ds = db.get(DataSource, data.datasource_id)
    if not ds:
        raise HTTPException(400, "数据源不存在")
    if data.kind == "sql":
        try:
            if is_proc_statement(data.source):
                validate_proc_statement(data.source)
            else:
                validate_select(data.source)
        except ValueError as exc:
            raise HTTPException(400, f"自定义 SQL 校验失败：{exc}")
    row = Dataset(
        name=data.name,
        datasource_id=data.datasource_id,
        kind=data.kind,
        source=data.source,
        sql_params=_clean_sql_params(data.sql_params) if data.kind == "sql" else None,
        result_index=max(1, int(data.result_index or 1)),
        proc_params=data.proc_params,
        proc_mode=data.proc_mode,
        description=data.description,
        field_meta=data.field_meta or None,
        sync_strategy=_clean_sync_strategy(data.sync_strategy),
        cache_ttl=_clean_cache_ttl(data.cache_ttl),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.get("/{ds_id}")
def get_dataset(ds_id: int, db: Session = Depends(get_db)):
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    return _serialize(row)


@router.put("/{ds_id}")
def update_dataset(ds_id: int, data: DatasetPatch, db: Session = Depends(get_db)):
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    if data.name and data.name != row.name and db.query(Dataset).filter_by(name=data.name).first():
        raise HTTPException(400, "同名数据集已存在")
    for k in ("name", "datasource_id", "kind", "source", "proc_params", "proc_mode", "description"):
        v = getattr(data, k)
        if v is not None:
            setattr(row, k, v)
    if data.result_index is not None:
        row.result_index = max(1, int(data.result_index))
    if data.sql_params is not None:
        row.sql_params = _clean_sql_params(data.sql_params) if row.kind == "sql" else None
    if data.field_meta is not None:
        row.field_meta = data.field_meta or None
    if data.sync_strategy is not None:
        row.sync_strategy = _clean_sync_strategy(data.sync_strategy)
    if data.cache_ttl is not None:
        row.cache_ttl = _clean_cache_ttl(data.cache_ttl)
    if row.kind == "sql" and (data.source is not None or data.kind is not None):
        try:
            if is_proc_statement(row.source):
                validate_proc_statement(row.source)
            else:
                validate_select(row.source)
        except ValueError as exc:
            raise HTTPException(400, f"自定义 SQL 校验失败：{exc}")
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete("/{ds_id}")
def delete_dataset(ds_id: int, db: Session = Depends(get_db)):
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    db.query(QueryCache).filter_by(dataset_id=ds_id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"ok": True}


def _infer_type(values: list) -> str:
    for v in values:
        if v is None:
            continue
        if isinstance(v, bool):
            return "BOOLEAN"
        if isinstance(v, int):
            return "INTEGER"
        if isinstance(v, float):
            return "DOUBLE"
        return "TEXT"
    return "TEXT"


def _fields_from_rows(columns: list[str], rows: list[dict]) -> list[dict]:
    fields = []
    for i, c in enumerate(columns):
        sample = [r.get(c) for r in rows[:20]]
        fields.append({"name": c, "type": _infer_type(sample), "nullable": True})
    return fields


def infer_role(db_type: str) -> str:
    """按原始列类型推断语义角色：日期 / 数值 / 维度。"""
    t = (db_type or "").upper()
    if any(k in t for k in ("DATE", "TIME", "DATETIME", "TIMESTAMP")):
        return "date"
    if any(k in t for k in ("INT", "DECIMAL", "DEC", "NUMERIC", "FLOAT", "DOUBLE", "REAL", "MONEY", "BIT", "NUMBER")):
        return "number"
    return "dimension"


def _apply_field_meta(row: Dataset, fields: list[dict]) -> list[dict]:
    """把字段语义标注（别名/角色/格式）合并进字段列表，角色缺省按原始类型推断。"""
    meta = row.field_meta or {}
    for f in fields:
        m = meta.get(f["name"]) or {}
        f["role"] = m.get("role") or infer_role(f.get("type"))
        if m.get("alias"):
            f["alias"] = m["alias"]
        if m.get("format"):
            f["format"] = m["format"]
    return fields


def _wrap_subquery(ds: DataSource, sql: str, limit: int) -> str:
    inner = sql.rstrip().rstrip(";")
    if ds.db_type == "sqlserver":
        # T-SQL 派生表内不允许 ORDER BY
        inner = strip_top_level_order_by(inner)
        return f"SELECT TOP {limit} * FROM ({inner}) AS _sub"
    return f"SELECT * FROM ({inner}) AS _sub LIMIT {limit}"


@router.get("/{ds_id}/fields")
def dataset_fields(ds_id: int, db: Session = Depends(get_db)):
    """按数据集默认参数值推断字段。"""
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    return _dataset_fields(row)


@router.post("/{ds_id}/fields")
def dataset_fields_with_params(ds_id: int, body: DatasetFieldsIn, db: Session = Depends(get_db)):
    """带参数取值推断字段（用于参数化 SQL 数据集在编辑器中的即时取数）。"""
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    return _dataset_fields(row, body.params)


def _dataset_fields(row: Dataset, overrides: dict | None = None) -> list[dict]:
    ds = row.datasource
    try:
        if row.kind == "mongo":
            return _apply_field_meta(row, engine_manager.get_columns(ds, row.source))
        if row.kind in ("table", "view"):
            fields = engine_manager.get_columns(ds, row.source, row.kind)
            # SQLite 视图等场景类型可能为 NULL，回退用样例数据推断
            if any(f["type"] in ("NULL", "NullType") for f in fields):
                res = engine_manager.preview_object(ds, row.source, row.kind, 20)
                inferred = {c: _infer_type([r.get(c) for r in res["rows"][:20]]) for c in res["columns"]}
            for f in fields:
                if f["type"] in ("NULL", "NullType"):
                    f["type"] = inferred.get(f["name"], "TEXT")
            return _apply_field_meta(row, fields)
        if row.kind == "proc":
            if ds.db_type == "sqlite":
                raise ValueError("SQLite 不支持存储过程")
            res = execute_proc(ds, row.source, row.proc_params or [], row.proc_mode or "call", limit=20)
            return _apply_field_meta(row, _fields_from_rows(res["columns"], res["rows"]))
        # sql（EXEC/CALL 存储过程语句走过程执行，普通语句走子查询推断）
        if is_proc_statement(row.source):
            rendered = validate_proc_statement(render_proc_statement(row.source, _param_values(row, overrides)))
            res = execute_statement(ds, rendered, 20, result_index=row.result_index or 1)
            return _apply_field_meta(row, _fields_from_rows(res["columns"], res["rows"]))
        rendered = _render_dataset_sql(row, overrides)
        res = engine_manager.run_select(ds, _wrap_subquery(ds, rendered, 20), 20)
        return _apply_field_meta(row, _fields_from_rows(res["columns"], res["rows"]))
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读取数据集字段失败：{exc}")


@router.post("/{ds_id}/preview")
def dataset_preview(ds_id: int, body: DatasetPreviewIn, db: Session = Depends(get_db)):
    row = db.get(Dataset, ds_id)
    if not row:
        raise HTTPException(404, "数据集不存在")
    ds = row.datasource
    limit = max(1, min(body.limit or 100, 1000))
    try:
        if row.kind in ("table", "view"):
            return engine_manager.preview_object(ds, row.source, row.kind, limit)
        if row.kind == "proc":
            if ds.db_type == "sqlite":
                raise ValueError("SQLite 不支持存储过程")
            return execute_proc(ds, row.source, row.proc_params or [], row.proc_mode or "call", limit)
        if row.kind == "sql":
            if is_proc_statement(row.source):
                rendered = validate_proc_statement(render_proc_statement(row.source, _param_values(row, body.params)))
                return execute_statement(ds, rendered, limit, result_index=row.result_index or 1, include_all=True)
            rendered = _render_dataset_sql(row, body.params)
            return engine_manager.run_select(ds, _wrap_subquery(ds, rendered, limit), limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, _friendly_db_error(exc))
