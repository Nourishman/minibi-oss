"""元数据库会话与建表，支持 SQLite 与 PostgreSQL。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import META_DB_URL

_engine_options = {"pool_pre_ping": True}
if META_DB_URL.startswith("sqlite"):
    _engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(META_DB_URL, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from . import models  # noqa: F401  确保模型注册

    Base.metadata.create_all(engine)
    # 现有的轻量迁移使用 SQLite PRAGMA；PostgreSQL 新库由 create_all 直接建表。
    if engine.dialect.name == "sqlite":
        _migrate()


def _migrate() -> None:
    """轻量迁移：为旧库补充新增列（create_all 不会修改已存在的表）。"""
    with engine.begin() as con:
        cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(datasets)").fetchall()]
        if "sql_params" not in cols:
            con.exec_driver_sql("ALTER TABLE datasets ADD COLUMN sql_params JSON")
        if "result_index" not in cols:
            con.exec_driver_sql("ALTER TABLE datasets ADD COLUMN result_index INTEGER DEFAULT 1")
        if "field_meta" not in cols:
            con.exec_driver_sql("ALTER TABLE datasets ADD COLUMN field_meta JSON")
        if "sync_strategy" not in cols:
            con.exec_driver_sql("ALTER TABLE datasets ADD COLUMN sync_strategy VARCHAR(10) DEFAULT 'realtime'")
        if "cache_ttl" not in cols:
            con.exec_driver_sql("ALTER TABLE datasets ADD COLUMN cache_ttl INTEGER DEFAULT 5")
        llm_cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(llm_settings)").fetchall()]
        if "user_id" not in llm_cols:
            con.exec_driver_sql("ALTER TABLE llm_settings ADD COLUMN user_id INTEGER")
        user_cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(users)").fetchall()]
        if "ui_prefs" not in user_cols:
            con.exec_driver_sql("ALTER TABLE users ADD COLUMN ui_prefs JSON")
        if "no_password" not in user_cols:
            con.exec_driver_sql("ALTER TABLE users ADD COLUMN no_password BOOLEAN DEFAULT 0")
        sys_cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(system_settings)").fetchall()]
        if "welcome" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN welcome TEXT")
        if "quick_asks" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN quick_asks JSON")
        if "menu_items" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN menu_items JSON")
        if "aside_footer" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN aside_footer VARCHAR(100)")
        perm_cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(user_permissions)").fetchall()]
        if perm_cols and "dashboard_perms" not in perm_cols:
            con.exec_driver_sql("ALTER TABLE user_permissions ADD COLUMN dashboard_perms JSON")
        if "sso_secret" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN sso_secret VARCHAR(128)")
        if "smtp" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN smtp JSON")
        if "watermark" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN watermark JSON")
        if "daily_job" not in sys_cols:
            con.exec_driver_sql("ALTER TABLE system_settings ADD COLUMN daily_job JSON")
        sub_cols = [row[1] for row in con.exec_driver_sql("PRAGMA table_info(subscriptions)").fetchall()]
        if sub_cols and "params" not in sub_cols:
            con.exec_driver_sql("ALTER TABLE subscriptions ADD COLUMN params JSON")
        if sub_cols and "dingtalk_webhook" not in sub_cols:
            con.exec_driver_sql("ALTER TABLE subscriptions ADD COLUMN dingtalk_webhook VARCHAR(500)")
        if sub_cols and "dingtalk_secret" not in sub_cols:
            con.exec_driver_sql("ALTER TABLE subscriptions ADD COLUMN dingtalk_secret VARCHAR(200)")
        if sub_cols and "feishu_webhook" not in sub_cols:
            con.exec_driver_sql("ALTER TABLE subscriptions ADD COLUMN feishu_webhook VARCHAR(500)")
        if sub_cols and "feishu_secret" not in sub_cols:
            con.exec_driver_sql("ALTER TABLE subscriptions ADD COLUMN feishu_secret VARCHAR(200)")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
