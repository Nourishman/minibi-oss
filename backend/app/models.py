"""元数据模型：数据源、数据集、看板、LLM 配置。"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _now() -> datetime:
    return datetime.now()


class DataSource(Base):
    __tablename__ = "datasources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    db_type: Mapped[str] = mapped_column(String(20))  # mysql/postgresql/sqlserver/sqlite
    host: Mapped[str | None] = mapped_column(String(120), nullable=True)
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    database: Mapped[str | None] = mapped_column(String(255), nullable=True)  # sqlite 时为文件路径
    extra_params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    datasets: Mapped[list["Dataset"]] = relationship(back_populates="datasource", cascade="all, delete-orphan")


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    datasource_id: Mapped[int] = mapped_column(ForeignKey("datasources.id"))
    kind: Mapped[str] = mapped_column(String(20))  # table/view/proc/sql
    source: Mapped[str] = mapped_column(Text)  # 表/视图/存储过程名 或 SQL 文本
    sql_params: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 自定义SQL参数 [{name, value}]
    result_index: Mapped[int] = mapped_column(Integer, default=1)  # 存储过程多结果集时取第几个
    proc_params: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 存储过程参数
    proc_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # call / select_from
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 字段语义标注：{字段名: {alias 别名, role 维度/数值/日期, format 展示格式}}
    field_meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 同步策略：realtime=实时OLTP直连；cache=准实时缓存(TTL分钟级)；daily=离线T+1(每日快照)
    sync_strategy: Mapped[str] = mapped_column(String(10), default="realtime")
    cache_ttl: Mapped[int] = mapped_column(Integer, default=5)  # cache 策略的缓存分钟数
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    datasource: Mapped[DataSource] = relationship(back_populates="datasets")


class QueryCache(Base):
    """取数结果缓存：支撑准实时(cache)与离线 T+1(daily)同步策略。"""

    __tablename__ = "query_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[int] = mapped_column(Integer, index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MetricSnapshot(Base):
    """指标历史快照：每天追加各组件聚合结果（聚合级增量），支持环比/趋势/回看。"""

    __tablename__ = "metric_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dashboard_id: Mapped[int] = mapped_column(Integer, index=True)
    item_i: Mapped[str] = mapped_column(String(30))
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    snap_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    value: Mapped[float | None] = mapped_column(Float, nullable=True)  # 首度量合计
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Dashboard(Base):
    __tablename__ = "dashboards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    layout: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON 布局
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class LLMSetting(Base):
    """大模型配置：user_id 为空 = 系统默认（admin 维护）；否则 = 用户个人配置（优先于系统默认）。"""

    __tablename__ = "llm_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True)
    provider: Mapped[str] = mapped_column(String(50), default="OpenAI 兼容")
    base_url: Mapped[str] = mapped_column(String(255), default="")
    api_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str] = mapped_column(String(100), default="gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(Float, default=0.3)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class SystemSetting(Base):
    """外观与品牌：项目名称、图标、皮肤模式。"""

    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_name: Mapped[str] = mapped_column(String(50), default="MiniBI")
    logo: Mapped[str | None] = mapped_column(Text, nullable=True)  # 图片 URL 或 data URL
    theme: Mapped[str] = mapped_column(String(10), default="light")  # light / dark / auto
    welcome: Mapped[str | None] = mapped_column(Text, nullable=True)  # AI 助手欢迎语（Markdown）
    quick_asks: Mapped[list | None] = mapped_column(JSON, nullable=True)  # AI 助手快捷提问列表
    menu_items: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 侧边栏菜单自定义 [{key,icon,label}]
    sso_secret: Mapped[str | None] = mapped_column(String(128), nullable=True)  # 集成登录签名密钥（iframe 免登）
    aside_footer: Mapped[str | None] = mapped_column(String(100), nullable=True)  # 侧边栏底部文字
    smtp: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 邮件推送配置 {host,port,ssl,user,sender,pass(加密)}
    watermark: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 水印 {enabled, text, opacity}，text 支持 {user}/{date}/{datetime}
    daily_job: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 每日作业 {time, preheat, dashboard_ids, last_date}
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class Subscription(Base):
    """报表订阅推送：定时把报表以 Excel/PDF/图片 附件推送到邮箱或企微机器人。"""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100))
    dashboard_id: Mapped[int] = mapped_column(ForeignKey("dashboards.id"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    formats: Mapped[list] = mapped_column(JSON)  # excel / pdf / png 任意组合
    channels: Mapped[list] = mapped_column(JSON)  # email / wecom 任意组合
    emails: Mapped[str | None] = mapped_column(Text, nullable=True)  # 收件邮箱，逗号分隔
    webhook: Mapped[str | None] = mapped_column(String(500), nullable=True)  # 企微机器人 Webhook
    dingtalk_webhook: Mapped[str | None] = mapped_column(String(500), nullable=True)
    dingtalk_secret: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 钉钉加签密钥（可选）
    feishu_webhook: Mapped[str | None] = mapped_column(String(500), nullable=True)
    feishu_secret: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 飞书签名校验密钥（可选）
    schedule: Mapped[dict] = mapped_column(JSON)  # {type: daily/weekly, time: "08:30", weekday: 0-6}
    params: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 数据集参数 [{dataset_id, name, value}]，value 支持动态日期 token
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run: Mapped[str | None] = mapped_column(String(20), nullable=True)  # 上次触发日期，防重发
    last_status: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class AIConfig(Base):
    """AI 工具配置：数据库查询插件 + MCP 服务器。"""

    __tablename__ = "ai_tools_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    db_tool_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    db_tool_datasources: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 允许的数据源 id，空=全部
    max_tool_rounds: Mapped[int] = mapped_column(Integer, default=6)
    mcp_servers: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{name,enabled,transport,command,args,env,url,headers}]
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class User(Base):
    """登录用户：admin 为内置超级管理员（不可删除、拥有全部权限）。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50))  # 显示名称
    email: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    avatar: Mapped[str | None] = mapped_column(String(255), nullable=True)  # /api/uploads/avatars/xxx
    role: Mapped[str] = mapped_column(String(20), default="user")  # admin / user
    is_super: Mapped[bool] = mapped_column(Boolean, default=False)  # 超级管理员标记
    ui_prefs: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 个人界面偏好 {bg_color}
    no_password: Mapped[bool] = mapped_column(Boolean, default=False)  # 集成免登自动建号：尚未设置密码
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class UserPermission(Base):
    """普通用户授权：可访问的模块菜单 + 可查看的报表 id 列表。admin 不受此表限制。"""

    __tablename__ = "user_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True)
    menus: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 模块菜单 key 列表
    dashboard_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 旧格式：可查看的报表 id（兼容读取）
    dashboard_perms: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 新格式 [{id,view,edit,manage,share}]
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class ChatSession(Base):
    """AI 助手对话会话：属于单个用户，admin 可查看/删除全部。"""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(120), default="新对话")  # 取首条提问截断
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.id"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user / assistant
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    session: Mapped["ChatSession"] = relationship(back_populates="messages")


class SqlExample(Base):
    """SQL 示例训练库：沉淀「问题 → SQL」示例对，问数时注入提示词（越问越准）。"""

    __tablename__ = "sql_examples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text)  # 用户的自然语言问题
    sql_text: Mapped[str] = mapped_column(Text)  # 对应的 SQL
    datasource_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 关联数据源，空=通用
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AuditLog(Base):
    """审计日志：谁在何时查看/导出/打印了什么报表（admin 可查）。"""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(50), index=True)  # 冗余存名，用户删除后仍可读
    action: Mapped[str] = mapped_column(String(20), index=True)  # view / export / print
    target_type: Mapped[str] = mapped_column(String(20), default="dashboard")
    target_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    target_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)
