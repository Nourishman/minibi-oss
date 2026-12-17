"""数据源连接引擎管理：构建连接串、缓存 Engine、方言相关的元数据枚举。"""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from ..models import DataSource

_ENGINES: dict[str, sa.Engine] = {}
_MONGO: dict[str, object] = {}

# 新增国产/其他数据库 → SQL 方言映射（sql_builder/engine_manager 内部统一用方言名）
SQL_DIALECT = {
    "mysql": "mysql",
    "sqlite": "sqlite",
    "postgresql": "postgresql",
    "sqlserver": "sqlserver",
    # PG 协议兼容系
    "kingbase": "postgresql",  # 人大金仓
    "gaussdb": "postgresql",  # 华为 GaussDB/openGauss
    "highgo": "postgresql",  # 瀚高
    # Oracle 系
    "oracle": "oracle",
    "dm": "oracle",  # 达梦（Oracle 兼容数据字典）
    # ANSI 系（FETCH FIRST，日期粒度不支持自动翻译）
    "db2": "ansi",
    "odbc": "ansi",
    "sybase": "ansi",
    "informix": "ansi",
    "gbase": "ansi",
    "shentong": "ansi",
}


def dialect_of(db_type: str) -> str:
    return SQL_DIALECT.get(db_type, db_type)


def _password(ds: DataSource) -> str | None:
    from ..utils.crypto import decrypt

    return decrypt(ds.password_enc)


def build_url(ds: DataSource) -> URL:
    extra = ds.extra_params or {}
    if ds.db_type == "sqlite":
        path = str(ds.database or "").strip()
        if not path:
            raise ValueError("SQLite 数据源必须填写数据库文件路径")
        return URL.create("sqlite+pysqlite", database=path)
    if ds.db_type == "mysql":
        return URL.create(
            "mysql+pymysql",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 3306,
            database=ds.database,
            query={"charset": extra.get("charset", "utf8mb4")},
        )
    if ds.db_type == "postgresql":
        return URL.create(
            "postgresql+psycopg2",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 5432,
            database=ds.database,
        )
    if ds.db_type == "sqlserver":
        driver = extra.get("odbc_driver") or "ODBC Driver 17 for SQL Server"
        return URL.create(
            "mssql+pyodbc",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 1433,
            database=ds.database,
            query={"driver": driver, "TrustServerCertificate": "yes"},
        )
    if ds.db_type == "oracle":
        # python-oracledb 瘦客户端，无需装 Oracle Client
        return URL.create(
            "oracle+oracledb",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 1521,
            query={"service_name": ds.database or "ORCL"},
        )
    if ds.db_type in ("kingbase", "gaussdb", "highgo"):
        # PG 线协议兼容，直接用 psycopg2
        ports = {"kingbase": 54321, "gaussdb": 5432, "highgo": 5866}
        return URL.create(
            "postgresql+psycopg2",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or ports[ds.db_type],
            database=ds.database,
        )
    if ds.db_type == "dm":
        # 达梦：需 pip install dmPython sqlalchemy_dm（可选驱动）
        return URL.create(
            "dm+dmPython",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 5236,
            database=ds.database,
        )
    if ds.db_type == "db2":
        # DB2：需 pip install ibm_db ibm_db_sa（可选驱动）
        return URL.create(
            "db2+ibm_db",
            username=ds.username,
            password=_password(ds),
            host=ds.host,
            port=ds.port or 50000,
            database=ds.database,
        )
    if ds.db_type == "odbc":
        # 通用 ODBC（Sybase/Informix/GBase/神通等）：database 字段填 ODBC 连接串或 DSN=xxx，
        # 需自行安装对应厂商 ODBC 驱动
        from urllib.parse import quote_plus

        conn = str(ds.database or "").strip()
        if not conn:
            raise ValueError("ODBC 数据源必须填写连接串（或 DSN=名称）")
        return URL.create("odbc+pyodbc", query={"odbc_connect": quote_plus(conn)})
    raise ValueError(f"不支持的数据库类型：{ds.db_type}")


def mongo_client(ds: DataSource):
    """MongoDB 连接（pymongo，带缓存）。"""
    import pymongo

    key = f"{ds.id}:{ds.updated_at.isoformat() if ds.updated_at else ''}"
    if key in _MONGO:
        return _MONGO[key]
    for k in [k for k in _MONGO if k.startswith(f"{ds.id}:")]:
        _MONGO.pop(k, None)
    pwd = _password(ds)
    auth = f"{ds.username}:{pwd}@{ds.host}:{ds.port or 27017}/" if ds.username else f"{ds.host}:{ds.port or 27017}/"
    client = pymongo.MongoClient(f"mongodb://{auth}", serverSelectionTimeoutMS=5000)
    _MONGO[key] = client
    return client


def mongo_db(ds: DataSource):
    db = str(ds.database or "").strip()
    if not db:
        raise ValueError("MongoDB 数据源必须填写数据库名")
    return mongo_client(ds)[db]


def mongo_rows(ds: DataSource, collection: str, limit: int = 50000) -> tuple[list[str], list[dict]]:
    """拉取集合并展开为扁平行（顶层字段；嵌套结构转为 JSON 字符串）。"""
    import json as _json

    cur = mongo_db(ds)[collection].find().limit(max(1, min(int(limit), 50000)))
    cols: list[str] = []
    seen = set()
    docs = []
    for doc in cur:
        flat = {}
        for k, v in doc.items():
            if k == "_id":
                v = str(v)
            elif isinstance(v, (dict, list)):
                v = _json.dumps(v, ensure_ascii=False, default=str)
            flat[k] = v
            if k not in seen:
                seen.add(k)
                cols.append(k)
        docs.append(flat)
    rows = [{c: to_jsonable(d.get(c)) for c in cols} for d in docs]
    return cols, rows


def get_engine(ds: DataSource) -> sa.Engine:
    key = f"{ds.id}:{ds.updated_at.isoformat() if ds.updated_at else ''}"
    if key in _ENGINES:
        return _ENGINES[key]
    # 数据源被编辑后，清理旧引擎
    for k in [k for k in _ENGINES if k.startswith(f"{ds.id}:")]:
        old = _ENGINES.pop(k, None)
        if old is not None:
            old.dispose()
    engine = create_engine(build_url(ds), pool_pre_ping=True, pool_recycle=1800)
    _ENGINES[key] = engine
    return engine


def test_connection(ds: DataSource) -> dict:
    try:
        if ds.db_type == "mongodb":
            client = mongo_client(ds)
            info = client.server_info()
            client.close()
            return {"ok": True, "message": f"连接成功：MongoDB {info.get('version', '')}"}
        engine = create_engine(build_url(ds), pool_pre_ping=True)
        with engine.connect() as con:
            probes = {
                "mysql": "SELECT VERSION()",
                "postgresql": "SELECT version()",
                "sqlserver": "SELECT @@VERSION",
                "sqlite": "SELECT sqlite_version()",
                "oracle": "SELECT BANNER FROM V$VERSION WHERE ROWNUM = 1",
                "dm": "SELECT 1 FROM DUAL",
                "kingbase": "SELECT version()",
                "gaussdb": "SELECT version()",
                "highgo": "SELECT version()",
                "db2": "SELECT 1 FROM SYSIBM.SYSDUMMY1",
                "odbc": "SELECT 1",
            }
            probe = probes.get(ds.db_type, "SELECT 1")
            try:
                version = str(con.execute(text(probe)).scalar())
            except Exception:  # noqa: BLE001 部分库对探测语句挑剔，退回 SELECT 1
                version = str(con.execute(text("SELECT 1")).scalar())
        engine.dispose()
        return {"ok": True, "message": f"连接成功：{version}"}
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if ds.db_type == "dm" and ("dmPython" in msg or "Can't load plugin" in msg or "dm" in msg and "dialect" in msg.lower()):
            msg = "缺少达梦 Python 驱动，请在后端执行：pip install dmPython sqlalchemy_dm（详见 README）"
        if ds.db_type == "db2" and ("ibm_db" in msg or "Can't load plugin" in msg):
            msg = "缺少 DB2 Python 驱动，请在后端执行：pip install ibm_db ibm_db_sa（详见 README）"
        return {"ok": False, "message": f"连接失败：{msg}"}


def quote_ident(name: str, dialect: str) -> str:
    name = str(name)
    if dialect == "mysql":
        return "`" + name.replace("`", "``") + "`"
    if dialect == "sqlserver":
        return "[" + name.replace("]", "]]") + "]"
    return '"' + name.replace('"', '""') + '"'


def quote_pg_qualified(name: str) -> str:
    parts = name.split(".", 1)
    return ".".join(quote_ident(p, "postgresql") for p in parts)


def to_jsonable(value):
    if value is None or isinstance(value, (int, float, str, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _rows_to_dicts(keys, raw_rows) -> tuple[list[str], list[dict]]:
    cols = [str(k) for k in keys]
    rows = [{c: to_jsonable(r[i]) for i, c in enumerate(cols)} for r in raw_rows]
    return cols, rows


def list_objects(ds: DataSource, kind: str, search: str | None = None, limit: int = 200) -> dict:
    """kind: table / view / procedure。

    服务端关键字过滤 + 截断返回，适配超大目录（万表级 ERP/OA 库），
    避免 `SELECT TOP 200` 之外的全量枚举拖垮后端与前端渲染。
    返回 {"items": [...], "total": N}。
    """
    if kind not in ("table", "view", "procedure"):
        raise ValueError(f"未知的对象类型：{kind}")
    limit = max(1, min(int(limit), 1000))
    pattern = f"%{(search or '').strip()}%"
    if ds.db_type == "sqlserver":
        pattern = pattern.replace("[", "[[]")  # 防止 LIKE 中的 [ 触发字符类语法

    if ds.db_type == "mongodb":
        # MongoDB：集合按「表」展示
        if kind == "table":
            names = sorted(n for n in mongo_db(ds).list_collection_names() if _filter_names(pattern, n))
            return {"items": [{"name": n, "kind": kind, "params": [], "mode": None} for n in names[:limit]], "total": len(names)}
        return {"items": [], "total": 0}
    if kind in ("table", "view"):
        return _list_tables_views(ds, kind, pattern, limit)
    return _list_procedures(ds, pattern, limit)


def _filter_names(pattern: str, name: str) -> bool:
    import re as _re

    rx = "^" + re.escape(pattern).replace(r"\%", ".*").replace(r"\_", ".") + "$"
    return _re.match(rx, name, _re.IGNORECASE) is not None


def _list_tables_views(ds: DataSource, kind: str, pattern: str, limit: int) -> dict:
    dialect = dialect_of(ds.db_type)
    if dialect == "sqlite":
        ty = "table" if kind == "table" else "view"
        cnt_sql = "SELECT COUNT(*) FROM sqlite_master WHERE type = :ty AND name NOT LIKE 'sqlite_%' AND name LIKE :p"
        sql = "SELECT name FROM sqlite_master WHERE type = :ty AND name NOT LIKE 'sqlite_%' AND name LIKE :p ORDER BY name LIMIT :lim"
        binds = {"ty": ty, "p": pattern, "lim": limit}
    elif dialect == "mysql":
        tt = "BASE TABLE" if kind == "table" else "VIEW"
        cnt_sql = "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = :db AND TABLE_TYPE = :tt AND TABLE_NAME LIKE :p"
        sql = "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = :db AND TABLE_TYPE = :tt AND TABLE_NAME LIKE :p ORDER BY TABLE_NAME LIMIT :lim"
        binds = {"db": ds.database, "tt": tt, "p": pattern, "lim": limit}
    elif dialect == "postgresql":
        tt = "BASE TABLE" if kind == "table" else "VIEW"
        cnt_sql = "SELECT COUNT(*) FROM information_schema.TABLES WHERE table_schema NOT IN ('pg_catalog', 'information_schema') AND TABLE_TYPE = :tt AND TABLE_NAME LIKE :p"
        sql = "SELECT TABLE_NAME FROM information_schema.TABLES WHERE table_schema NOT IN ('pg_catalog', 'information_schema') AND TABLE_TYPE = :tt AND TABLE_NAME LIKE :p ORDER BY TABLE_NAME LIMIT :lim"
        binds = {"tt": tt, "p": pattern, "lim": limit}
    elif dialect == "oracle":
        tt = "TABLE" if kind == "table" else "VIEW"
        catalog = "ALL_TABLES" if kind == "table" else "ALL_VIEWS"
        cnt_sql = f"SELECT COUNT(*) FROM {catalog} WHERE OWNER = USER AND TABLE_NAME LIKE :p"
        sql = f"SELECT TABLE_NAME FROM {catalog} WHERE OWNER = USER AND TABLE_NAME LIKE :p ORDER BY TABLE_NAME FETCH FIRST {limit} ROWS ONLY"
        binds = {"p": pattern}
    elif dialect == "ansi":
        if ds.db_type == "db2":
            tt = "T" if kind == "table" else "V"
            cnt_sql = "SELECT COUNT(*) FROM SYSCAT.TABLES WHERE TABSCHEMA = CURRENT SCHEMA AND TYPE = :tt AND TABNAME LIKE :p"
            sql = f"SELECT TABNAME FROM SYSCAT.TABLES WHERE TABSCHEMA = CURRENT SCHEMA AND TYPE = :tt AND TABNAME LIKE :p ORDER BY TABNAME FETCH FIRST {limit} ROWS ONLY"
            binds = {"tt": tt}
        else:
            raise ValueError(f"{ds.db_type} 暂不支持在线浏览对象，请改用「自定义 SQL」数据集（需已安装对应 ODBC 驱动）")
    else:  # sqlserver
        rel = "sys.tables" if kind == "table" else "sys.views"
        cnt_sql = f"SELECT COUNT(*) FROM {rel} WHERE name LIKE :p"
        sql = f"SELECT TOP ({limit}) name FROM {rel} WHERE name LIKE :p ORDER BY name"
        binds = {"p": pattern}

    with get_engine(ds).connect() as con:
        total = int(con.execute(text(cnt_sql), binds).scalar() or 0)
        names = [str(r[0]) for r in con.execute(text(sql), binds)]
    return {"items": [{"name": n, "kind": kind, "params": [], "mode": None} for n in names], "total": total}


def _list_procedures(ds: DataSource, pattern: str, limit: int) -> dict:
    if ds.db_type == "sqlite":
        return {"items": [], "total": 0}
    dialect = dialect_of(ds.db_type)
    if dialect == "ansi":
        return {"items": [], "total": 0}  # DB2/ODBC 类暂不支持过程枚举，请用自定义 SQL
    if dialect == "oracle":
        with get_engine(ds).connect() as con:
            total = int(con.execute(text("SELECT COUNT(*) FROM ALL_PROCEDURES WHERE OWNER = USER AND OBJECT_NAME LIKE :p"), {"p": pattern}).scalar() or 0)
            names = [str(r[0]) for r in con.execute(
                text(f"SELECT OBJECT_NAME FROM ALL_PROCEDURES WHERE OWNER = USER AND OBJECT_NAME LIKE :p ORDER BY OBJECT_NAME FETCH FIRST {limit} ROWS ONLY"),
                {"p": pattern},
            )]
            items = {
                n: {"name": n, "kind": "procedure", "mode": "call", "params": []}
                for n in names
            }
            if items:
                quoted = ", ".join(f":n{i}" for i in range(len(items)))
                binds = {f"n{i}": k for i, k in enumerate(items)}
                for row in con.execute(
                    text(
                        "SELECT OBJECT_NAME, ARGUMENT_NAME, DATA_TYPE FROM ALL_ARGUMENTS "
                        f"WHERE OWNER = USER AND OBJECT_NAME IN ({quoted}) AND ARGUMENT_NAME IS NOT NULL "
                        "ORDER BY OBJECT_NAME, POSITION"
                    ),
                    binds,
                ):
                    if row[0] in items and row[1]:
                        items[str(row[0])]["params"].append({"name": str(row[1]), "type": str(row[2])})
        return {"items": sorted(items.values(), key=lambda x: x["name"]), "total": total}

    # 两段式：先取限量过程名，再查这些过程的参数（避免 LEFT JOIN 行数截断参数）
    if dialect == "mysql":
        cnt_sql = "SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = :db AND ROUTINE_NAME LIKE :p"
        name_sql = "SELECT ROUTINE_NAME, ROUTINE_TYPE FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = :db AND ROUTINE_NAME LIKE :p ORDER BY ROUTINE_NAME LIMIT :lim"
        param_sql = (
            "SELECT r.ROUTINE_NAME, r.ROUTINE_TYPE, p.PARAMETER_NAME, p.DATA_TYPE "
            "FROM information_schema.ROUTINES r "
            "LEFT JOIN information_schema.PARAMETERS p "
            "  ON p.SPECIFIC_SCHEMA = r.ROUTINE_SCHEMA AND p.SPECIFIC_NAME = r.ROUTINE_NAME "
            "WHERE r.ROUTINE_SCHEMA = :db AND r.ROUTINE_NAME IN ({names}) "
            "ORDER BY r.ROUTINE_NAME, p.ORDINAL_POSITION"
        )
        base_binds = {"db": ds.database, "p": pattern, "lim": limit}
    elif dialect == "sqlserver":
        cnt_sql = "SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped = 0 AND name LIKE :p"
        name_sql = f"SELECT TOP ({limit}) name, CAST('PROCEDURE' AS varchar(20)) FROM sys.procedures WHERE is_ms_shipped = 0 AND name LIKE :p ORDER BY name"
        param_sql = (
            "SELECT p.name, CAST('PROCEDURE' AS varchar(20)), pa.name, TYPE_NAME(pa.user_type_id) "
            "FROM sys.procedures p "
            "LEFT JOIN sys.parameters pa ON pa.object_id = p.object_id AND pa.parameter_id > 0 "
            "WHERE p.is_ms_shipped = 0 AND p.name IN ({names}) "
            "ORDER BY p.name, pa.parameter_id"
        )
        base_binds = {"p": pattern}
    else:  # postgresql
        cnt_sql = "SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA NOT IN ('pg_catalog', 'information_schema') AND ROUTINE_NAME LIKE :p"
        name_sql = "SELECT ROUTINE_NAME, ROUTINE_TYPE, ROUTINE_SCHEMA FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA NOT IN ('pg_catalog', 'information_schema') AND ROUTINE_NAME LIKE :p ORDER BY ROUTINE_SCHEMA, ROUTINE_NAME LIMIT :lim"
        param_sql = (
            "SELECT r.ROUTINE_SCHEMA || '.' || r.ROUTINE_NAME, r.ROUTINE_TYPE, p.PARAMETER_NAME, p.DATA_TYPE "
            "FROM information_schema.ROUTINES r "
            "LEFT JOIN information_schema.PARAMETERS p "
            "  ON p.SPECIFIC_SCHEMA = r.ROUTINE_SCHEMA AND p.SPECIFIC_NAME = r.ROUTINE_NAME "
            "WHERE r.ROUTINE_SCHEMA NOT IN ('pg_catalog', 'information_schema') AND r.ROUTINE_NAME IN ({names}) "
            "ORDER BY r.ROUTINE_SCHEMA, r.ROUTINE_NAME, p.ORDINAL_POSITION"
        )
        base_binds = {"p": pattern, "lim": limit}

    with get_engine(ds).connect() as con:
        total = int(con.execute(text(cnt_sql), base_binds).scalar() or 0)
        name_rows = con.execute(text(name_sql), base_binds).fetchall()
        items: dict[str, dict] = {}
        pg_names: dict[str, str] = {}
        for row in name_rows:
            if dialect == "postgresql":
                plain, rtype, schema = str(row[0]), str(row[1]), str(row[2])
                full = f"{schema}.{plain}"
                pg_names[full] = plain
            else:
                full, rtype = str(row[0]), str(row[1])
            items[full] = {
                "name": full,
                "kind": "procedure",
                "mode": "select_from" if rtype.upper() == "FUNCTION" else "call",
                "params": [],
            }
        if items:
            quoted = ", ".join(f":n{i}" for i in range(len(items)))
            binds = {f"n{i}": (pg_names.get(k, k)) for i, k in enumerate(items)}
            for row in con.execute(text(param_sql.format(names=quoted)), binds):
                key = str(row[0]) if dialect == "postgresql" else str(row[0])
                if key in items and row[2]:
                    items[key]["params"].append({"name": str(row[2]), "type": str(row[3])})
    return {"items": sorted(items.values(), key=lambda x: x["name"]), "total": total}


def get_columns(ds: DataSource, object_name: str, kind: str = "table") -> list[dict]:
    if ds.db_type == "mongodb":
        cols, rows = mongo_rows(ds, object_name, 100)
        types = {}
        for r in rows:
            for c in cols:
                if r.get(c) is not None and c not in types:
                    types[c] = type(r[c]).__name__.upper()
        return [
            {"name": c, "type": types.get(c, "TEXT"), "nullable": True}
            for c in cols
        ]
    insp = sa.inspect(get_engine(ds))
    cols = insp.get_columns(object_name)
    return [
        {"name": c["name"], "type": str(c.get("type", "")), "nullable": bool(c.get("nullable", True))}
        for c in cols
    ]


def preview_object(ds: DataSource, object_name: str, kind: str, limit: int = 100) -> dict:
    limit = max(1, min(int(limit), 1000))
    if ds.db_type == "mongodb":
        cols, rows = mongo_rows(ds, object_name, limit)
        return {"columns": cols, "rows": rows, "row_count": len(rows), "truncated": False}
    q = quote_ident(object_name, dialect_of(ds.db_type))
    if ds.db_type == "sqlserver":
        sql = f"SELECT TOP {limit} * FROM {q}"
    elif dialect_of(ds.db_type) in ("oracle", "ansi"):
        sql = f"SELECT * FROM {q} FETCH FIRST {limit} ROWS ONLY"
    else:
        sql = f"SELECT * FROM {q} LIMIT {limit}"
    return run_select(ds, sql, limit)


def run_select(ds: DataSource, sql: str, limit: int = 1000, params: dict | None = None) -> dict:
    """执行只读查询，Python 侧截断行数（方言无关）。"""
    import time as _time

    limit = max(1, min(int(limit), 50000))
    start = _time.time()
    with get_engine(ds).connect() as con:
        result = con.execute(text(sql), params or {})
        keys = list(result.keys())
        raw = result.fetchmany(limit + 1)
    truncated = len(raw) > limit
    cols, rows = _rows_to_dicts(keys, raw[:limit])
    return {
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "elapsed_ms": int((_time.time() - start) * 1000),
    }
