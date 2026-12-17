"""Pydantic 请求/响应模型。"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DataSourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    db_type: str
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None  # 明文仅用于传输，服务端加密落库
    database: str | None = None
    extra_params: dict | None = None
    description: str | None = None


class DataSourcePatch(BaseModel):
    name: str | None = None
    db_type: str | None = None
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    database: str | None = None
    extra_params: dict | None = None
    description: str | None = None


class DataSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    db_type: str
    host: str | None
    port: int | None
    username: str | None
    database: str | None
    extra_params: dict | None
    is_demo: bool
    description: str | None = None
    created_at: datetime


class DatasetIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    datasource_id: int
    kind: str  # table/view/proc/sql
    source: str
    sql_params: list | None = None  # 自定义SQL参数 [{name, value}]
    result_index: int = 1  # 多结果集存储过程取第几个
    proc_params: list | None = None
    proc_mode: str | None = None
    description: str | None = None
    field_meta: dict | None = None  # 字段语义标注 {字段: {alias, role, format}}
    sync_strategy: str | None = None  # realtime / cache / daily
    cache_ttl: int | None = None  # 分钟


class DatasetPatch(BaseModel):
    name: str | None = None
    datasource_id: int | None = None
    kind: str | None = None
    source: str | None = None
    sql_params: list | None = None
    result_index: int | None = None
    proc_params: list | None = None
    proc_mode: str | None = None
    description: str | None = None
    field_meta: dict | None = None
    sync_strategy: str | None = None
    cache_ttl: int | None = None


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    datasource_id: int
    kind: str
    source: str
    sql_params: list | None
    result_index: int = 1
    proc_params: list | None
    proc_mode: str | None
    description: str | None
    field_meta: dict | None = None
    sync_strategy: str = "realtime"
    cache_ttl: int = 5
    created_at: datetime


class ChartRequest(BaseModel):
    dataset_id: int
    dimensions: list[dict[str, Any]] = []
    measures: list[dict[str, Any]] = []
    filters: list[dict[str, Any]] = []
    sorts: list[dict[str, Any]] = []
    limit: int = 1000
    params: dict | None = None  # 覆盖自定义SQL数据集的参数取值
    nocache: bool = False  # 手动刷新时绕过同步策略缓存


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    layout: dict | None = None


class DashboardPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    layout: dict | None = None


class DashboardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    layout: str | None
    created_at: datetime
    updated_at: datetime


class LLMSettingsIn(BaseModel):
    provider: str = "OpenAI 兼容"
    base_url: str = ""
    api_key: str | None = None  # 为空表示保持不变
    clear_key: bool = False
    model: str = "gpt-4o-mini"
    temperature: float = 0.3


class NL2SQLIn(BaseModel):
    datasource_id: int
    question: str = Field(min_length=1)
    limit: int = 200


class InsightIn(BaseModel):
    title: str = ""
    chart_type: str = ""
    dimensions: list = []
    measures: list = []
    columns: list = []
    rows: list[dict] = []


class SeriesIn(BaseModel):
    rows: list[dict]
    label_field: str
    value_field: str


class ChatIn(BaseModel):
    messages: list[dict]
    no_tools: bool = False  # 追问场景：跳过工具调用，直接流式对话（更快更稳）


class DatasetPreviewIn(BaseModel):
    limit: int = 100
    params: dict | None = None  # 覆盖自定义SQL数据集的参数取值


class DatasetFieldsIn(BaseModel):
    params: dict | None = None  # 字段推断时使用的参数取值


class MCPServerIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    enabled: bool = True
    transport: str = "stdio"  # stdio | http
    command: str | None = None  # stdio: 可执行命令
    args: str | None = None  # stdio: 空格分隔的参数
    env: str | None = None  # stdio: 每行 KEY=VALUE
    url: str | None = None  # http: MCP 服务地址
    headers: str | None = None  # http: 每行 KEY: VALUE


class AIConfigIn(BaseModel):
    db_tool_enabled: bool = True
    db_tool_datasources: list[int] | None = None  # 空/None = 允许全部数据源
    max_tool_rounds: int = Field(default=6, ge=1, le=12)
    mcp_servers: list[MCPServerIn] = []


class SqlExampleIn(BaseModel):
    question: str = Field(min_length=1)
    sql_text: str = Field(min_length=1)
    datasource_id: int | None = None
    remark: str | None = None


class SqlExamplePatch(BaseModel):
    question: str | None = None
    sql_text: str | None = None
    datasource_id: int | None = None
    remark: str | None = None


class SystemSettingsIn(BaseModel):
    app_name: str | None = None
    logo: str | None = None  # None=不修改，空串=恢复默认图标
    theme: str | None = None  # light / dark / auto
    welcome: str | None = Field(default=None, max_length=8000)  # AI 助手欢迎语（Markdown），空串=恢复默认
    quick_asks: list[str] | None = None  # AI 助手快捷提问，空列表=恢复默认
    menu_items: list[dict] | None = None  # 侧边栏菜单自定义 [{key,icon,label}]，空列表=恢复默认
    aside_footer: str | None = Field(default=None, max_length=100)  # 侧边栏底部文字，空串=恢复默认
    watermark: dict | None = None  # 水印 {enabled, text, opacity}
    daily_job: dict | None = None  # 每日作业 {time, preheat, dashboard_ids}


class RegisterIn(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=72)
    username: str | None = Field(default=None, max_length=50)  # 显示名称，默认取邮箱前缀


class LoginIn(BaseModel):
    account: str  # 邮箱或用户名（admin）
    password: str


class ProfileIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)


class PasswordIn(BaseModel):
    old_password: str = ""  # 集成免登自动建号（未设过密码）的用户可留空
    new_password: str = Field(max_length=72)


class PermIn(BaseModel):
    menus: list[str] = []  # 模块菜单 key
    dashboard_ids: list[int] = []  # 旧格式：仅查看
    dashboard_perms: list[dict] = []  # 新格式 [{id, view, edit, manage, share}]
