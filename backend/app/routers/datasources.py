"""数据源管理：CRUD / 连接测试 / 元数据浏览 / 存储过程执行。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import DataSource
from ..schemas import DataSourceIn, DataSourceOut, DataSourcePatch
from ..services import engine_manager
from ..services.proc_executor import execute_proc
from ..utils.crypto import encrypt

router = APIRouter(prefix="/datasources", tags=["datasources"])

DB_TYPES = [
    {"value": "mysql", "label": "MySQL", "default_port": 3306},
    {"value": "postgresql", "label": "PostgreSQL", "default_port": 5432},
    {"value": "sqlserver", "label": "SQL Server", "default_port": 1433},
    {"value": "sqlite", "label": "SQLite", "default_port": None},
    {"value": "oracle", "label": "Oracle", "default_port": 1521},
    {"value": "dm", "label": "达梦 DM8", "default_port": 5236},
    {"value": "kingbase", "label": "人大金仓 KingbaseES", "default_port": 54321},
    {"value": "gaussdb", "label": "华为 GaussDB/openGauss", "default_port": 5432},
    {"value": "highgo", "label": "瀚高 HighGo", "default_port": 5866},
    {"value": "db2", "label": "IBM DB2", "default_port": 50000},
    {"value": "mongodb", "label": "MongoDB", "default_port": 27017},
    {"value": "odbc", "label": "通用 ODBC（Sybase/Informix/GBase/神通 等）", "default_port": None},
]


@router.get("/meta/types")
def list_types():
    return DB_TYPES


@router.get("", response_model=list[DataSourceOut])
def list_datasources(db: Session = Depends(get_db)):
    return db.query(DataSource).order_by(DataSource.id).all()


def _apply(ds: DataSource, data) -> None:
    for k in ("name", "db_type", "host", "port", "username", "database", "extra_params", "description"):
        v = getattr(data, k, None)
        if v is not None:
            setattr(ds, k, v)
    pwd = getattr(data, "password", None)
    if pwd:
        ds.password_enc = encrypt(pwd)


@router.post("", response_model=DataSourceOut)
def create_datasource(data: DataSourceIn, db: Session = Depends(get_db)):
    if db.query(DataSource).filter_by(name=data.name).first():
        raise HTTPException(400, "同名数据源已存在")
    if data.db_type not in {t["value"] for t in DB_TYPES}:
        raise HTTPException(400, f"不支持的数据库类型：{data.db_type}")
    ds = DataSource(name=data.name, db_type=data.db_type, description=data.description)
    _apply(ds, data)
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return ds


@router.put("/{ds_id}", response_model=DataSourceOut)
def update_datasource(ds_id: int, data: DataSourcePatch, db: Session = Depends(get_db)):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    if data.name and data.name != ds.name and db.query(DataSource).filter_by(name=data.name).first():
        raise HTTPException(400, "同名数据源已存在")
    _apply(ds, data)
    db.commit()
    db.refresh(ds)
    return ds


@router.delete("/{ds_id}")
def delete_datasource(ds_id: int, db: Session = Depends(get_db)):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    if ds.is_demo:
        raise HTTPException(400, "内置演示数据源不可删除")
    db.delete(ds)
    db.commit()
    return {"ok": True}


@router.post("/{ds_id}/test")
def test_datasource(ds_id: int, db: Session = Depends(get_db)):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    return engine_manager.test_connection(ds)


@router.get("/{ds_id}/objects")
def list_objects_ep(
    ds_id: int,
    kind: str = Query("table"),
    search: str = Query("", max_length=100),
    limit: int = Query(200),
    db: Session = Depends(get_db),
):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    if kind not in ("table", "view", "procedure"):
        raise HTTPException(400, "kind 必须是 table/view/procedure")
    try:
        return engine_manager.list_objects(ds, kind, search=search, limit=limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读取对象列表失败：{exc}")


@router.get("/{ds_id}/columns")
def list_columns_ep(
    ds_id: int,
    object: str = Query(alias="name"),  # noqa: A002
    kind: str = Query("table"),
    db: Session = Depends(get_db),
):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    try:
        return engine_manager.get_columns(ds, object, kind)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读取字段失败：{exc}")


@router.get("/{ds_id}/preview")
def preview_ep(
    ds_id: int,
    object: str = Query(alias="name"),  # noqa: A002
    kind: str = Query("table"),
    limit: int = Query(100),
    db: Session = Depends(get_db),
):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    try:
        return engine_manager.preview_object(ds, object, kind, limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"预览失败：{exc}")


@router.post("/{ds_id}/proc")
def run_proc_ep(ds_id: int, body: dict, db: Session = Depends(get_db)):
    ds = db.get(DataSource, ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    name = body.get("name")
    if not name:
        raise HTTPException(400, "缺少存储过程名称")
    try:
        return execute_proc(
            ds,
            name,
            body.get("params") or [],
            body.get("mode", "call"),
            body.get("limit", 1000),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"存储过程执行失败：{exc}")
