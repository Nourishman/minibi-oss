"""用户权限：模块菜单 + 报表查看授权。admin（超级管理员）拥有全部权限，不受限制。

普通用户默认权限：报表中心（仅查看 admin 分配的报表）+ AI 助手 + 系统设置中的个人大模型配置。
非 admin 用户在所有业务模块中均为只读（写操作一律 admin）。
"""
from contextvars import ContextVar

from sqlalchemy.orm import Session

from ..models import User, UserPermission

# 可授权的模块菜单（users 为 admin 专属，不可授权）
ALL_MENUS = ["dashboards", "datasources", "datasets", "examples", "assistant", "subs", "settings"]
MENU_LABELS = {
    "dashboards": "报表中心",
    "datasources": "数据源管理",
    "datasets": "数据集",
    "examples": "SQL 示例",
    "assistant": "AI 助手",
    "subs": "订阅推送",
    "settings": "个人大模型配置",
}
# 新注册普通用户的默认菜单
DEFAULT_MENUS = ["dashboards", "assistant", "settings"]

# 当前请求的登录用户 id（供 LLM 客户端解析「个人配置优先于系统默认」）
llm_user_id: ContextVar[int | None] = ContextVar("llm_user_id", default=None)


def get_perm(db: Session, user: User) -> dict:
    """返回 {menus, dashboard_perms}；admin 的 dashboard_perms 为 None 表示全部满权。

    dashboards 为细分权限列表：[{id, view, edit, manage, share}]；
    兼容旧格式 dashboard_ids（纯 id 列表）——自动视为仅查看。
    """
    if user.role == "admin":
        return {"menus": ALL_MENUS, "dashboard_perms": None}
    row = db.query(UserPermission).filter_by(user_id=user.id).first()
    menus = list(row.menus) if row and row.menus is not None else list(DEFAULT_MENUS)
    perms = list(row.dashboard_perms) if row and row.dashboard_perms is not None else None
    if perms is None and row and row.dashboard_ids:
        perms = [{"id": i, "view": True, "edit": False, "manage": False, "share": False} for i in row.dashboard_ids]
    return {"menus": menus, "dashboard_perms": perms or []}


def dash_perm_entry(perm: dict, dashboard_id: int) -> dict:
    for p in perm.get("dashboard_perms") or []:
        if str(p.get("id")) == str(dashboard_id):
            return p
    return {}


def can_view_dashboard(perm: dict, dashboard_id: int) -> bool:
    return bool(dash_perm_entry(perm, dashboard_id).get("view"))


def can_edit_dashboard(perm: dict, dashboard_id: int) -> bool:
    e = dash_perm_entry(perm, dashboard_id)
    return bool(e.get("edit") or e.get("manage"))


def can_manage_dashboard(perm: dict, dashboard_id: int) -> bool:
    return bool(dash_perm_entry(perm, dashboard_id).get("manage"))


def can_share_dashboard(perm: dict, dashboard_id: int) -> bool:
    return bool(dash_perm_entry(perm, dashboard_id).get("share"))


# 模块前缀 → 所需菜单（读操作）；这些前缀的写操作（非 GET）仅 admin
MENU_PREFIXES = {
    "/api/dashboards": "dashboards",
    "/api/datasources": "datasources",
    "/api/datasets": "datasets",
    "/api/sql-examples": "examples",
    "/api/llm/settings": "settings",
    "/api/llm": "assistant",
}

# 形似 POST 实为只读查询的接口（普通用户可用）
READONLY_POST_SUFFIXES = ("/test", "/proc", "/fields", "/preview", "/search")
# 报表的写操作从「仅 admin」中移除，改由报表端点按细分权限（edit/manage）控制
WRITE_ADMIN_PREFIXES = (
    "/api/datasources",
    "/api/datasets",
    "/api/sql-examples",
    "/api/ai",
)


def check_access(user: User, db: Session, method: str, path: str) -> str | None:
    """集中鉴权：返回 None 表示放行，否则返回拒绝原因。同时设置 LLM 用户上下文。"""
    llm_user_id.set(user.id)
    if user.role == "admin":
        return None
    perm = get_perm(db, user)
    # 业务模块写操作仅 admin（普通用户只读）
    if method != "GET" and path.startswith(WRITE_ADMIN_PREFIXES) and not path.endswith(READONLY_POST_SUFFIXES):
        return "该操作需要管理员权限"
    for prefix, menu in MENU_PREFIXES.items():
        if path.startswith(prefix):
            if menu not in perm["menus"]:
                # 报表查看页需要读取数据集元数据（SQL 参数定义）渲染参数栏，
                # 故拥有报表菜单的用户允许只读数据集列表
                if prefix == "/api/datasets" and method == "GET" and "dashboards" in perm["menus"]:
                    return None
                return "无权限访问该模块，请联系管理员授权"
            return None
    if path.startswith("/api/ai"):
        return "该操作需要管理员权限"
    if method != "GET" and path.startswith("/api/system"):
        return "该操作需要管理员权限"
    return None
