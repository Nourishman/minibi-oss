"""登录/注册/个人资料/用户管理。admin 为内置超级管理员：不可删除、拥有全部权限。"""
import hashlib
import hmac
import os
import re
import sys
import time
from getpass import getpass
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..config import ALLOW_REGISTRATION, AVATAR_DIR
from ..database import SessionLocal
from ..models import ChatSession, Subscription, SystemSetting, User, UserPermission
from ..schemas import LoginIn, PasswordIn, PermIn, ProfileIn, RegisterIn
from ..services import perm as perm_svc
from ..services.ratelimit import check_rate_limit, client_ip, record_failure
from ..services.auth import (
    create_token,
    get_current_user,
    hash_password,
    require_admin,
    user_to_dict,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
AVATAR_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
AVATAR_MAX = 2 * 1024 * 1024

# 内置超级管理员（首次启动自动创建）
ADMIN_USERNAME = "admin"
ADMIN_EMAIL = "admin@minibi.local"


def _initial_password() -> str:
    password = os.environ.pop("MINIBI_ADMIN_PASSWORD", "")
    if not password:
        if not sys.stdin or not sys.stdin.isatty():
            raise RuntimeError("首次启动请设置环境变量 MINIBI_ADMIN_PASSWORD，或在交互式终端启动。")
        password = getpass("首次启动，请为 admin 设置密码（12 至 72 个字符）: ")
        if password != getpass("请再次输入密码: "):
            raise RuntimeError("两次密码不一致，请重新启动。")
    if not 12 <= len(password) <= 72 or not password.strip():
        raise RuntimeError("管理员初始密码需为 12 至 72 个字符，不能全为空白。")
    return password


def ensure_admin():
    """确保内置超级管理员存在（不允许删除，拥有所有功能权限）。"""
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(User).where(User.is_super.is_(True))):
            os.environ.pop("MINIBI_ADMIN_PASSWORD", None)
            return
        db.add(
            User(
                username=ADMIN_USERNAME,
                email=ADMIN_EMAIL,
                password_hash=hash_password(_initial_password()),
                role="admin",
                is_super=True,
            )
        )
        db.commit()
    finally:
        db.close()


def user_view(u: User, db) -> dict:
    """用户视图：未设置个人背景色时，回退使用超管设置的背景色（系统默认背景）。"""
    d = {**user_to_dict(u), "ui_prefs": dict(u.ui_prefs or {})}
    if not d["ui_prefs"].get("bg_color"):
        admin = db.scalar(select(User).where(User.is_super.is_(True)))
        admin_bg = (admin.ui_prefs or {}).get("bg_color") if admin else ""
        if admin_bg:
            d["ui_prefs"]["bg_color"] = admin_bg
    return d


class SsoIn(BaseModel):
    user: str = Field(min_length=1, max_length=50)
    ts: str = Field(min_length=1, max_length=20)
    sign: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


def _get_sso_secret(db) -> str:
    """取集成登录密钥，不存在则自动生成（128 位随机十六进制）。"""
    setting = db.get(SystemSetting, 1)
    if not setting:
        setting = SystemSetting(id=1)
        db.add(setting)
        db.flush()
    if not setting.sso_secret:
        setting.sso_secret = os.urandom(16).hex()
        db.commit()
        db.refresh(setting)
    return setting.sso_secret


@router.post("/sso")
def sso_login(body: SsoIn, request: Request):
    """集成方服务端用共享密钥签名 user|ts，签名有效期为 5 分钟。"""
    check_rate_limit(f"sso:{client_ip(request)}", limit=60, window_sec=300)
    db = SessionLocal()
    try:
        account = body.user.strip()
        if not account or not re.fullmatch(r"[0-9]{1,12}", body.ts):
            raise HTTPException(400, "账号或时间戳无效")
        if abs(time.time() - int(body.ts)) > 300:
            raise HTTPException(400, "集成链接已过期，请刷新第三方系统页面后重试")
        setting = db.get(SystemSetting, 1)
        if not setting or not setting.sso_secret:
            raise HTTPException(401, "尚未启用集成登录")
        expected = hmac.new(
            setting.sso_secret.encode(), f"{account}|{body.ts}".encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, body.sign.lower()):
            raise HTTPException(401, "集成签名校验失败")
        u = db.scalar(select(User).where(func.lower(User.username) == account.lower()))
        if u and u.role == "admin":
            raise HTTPException(403, "管理员请使用密码登录")
        if not u:
            # 首次登录只创建普通用户，报表权限由管理员分配。
            same_email = db.scalar(select(User).where(func.lower(User.email) == f"{account.lower()}@sso.local"))
            if same_email:
                u = same_email
            else:
                u = User(
                    username=account,
                    email=f"{account.lower()}@sso.local",
                    password_hash=hash_password(os.urandom(16).hex()),
                    role="user",
                    no_password=True,  # 集成免登自动建号：尚未设置登录密码
                )
                db.add(u)
                db.commit()
                db.refresh(u)
        return {"token": create_token(u), "user": {**user_view(u, db), **perm_svc.get_perm(db, u)}}
    finally:
        db.close()


@router.get("/sso-secret")
def get_sso_secret(_admin: User = Depends(require_admin)):
    db = SessionLocal()
    try:
        return {"secret": _get_sso_secret(db)}
    finally:
        db.close()


@router.post("/sso-secret/regenerate")
def regenerate_sso_secret(_admin: User = Depends(require_admin)):
    db = SessionLocal()
    try:
        setting = db.get(SystemSetting, 1)
        if not setting:
            setting = SystemSetting(id=1)
            db.add(setting)
            db.flush()
        setting.sso_secret = os.urandom(16).hex()
        db.commit()
        return {"secret": setting.sso_secret}
    finally:
        db.close()


@router.post("/register")
def register(body: RegisterIn, request: Request):
    if not ALLOW_REGISTRATION:
        raise HTTPException(403, "管理员未开启自助注册")
    reg_key = f"register:{client_ip(request)}"
    check_rate_limit(reg_key, limit=5, window_sec=300)
    email = body.email.strip().lower()
    db = SessionLocal()
    try:
        if not EMAIL_RE.match(email):
            raise HTTPException(400, "邮箱格式不正确")
        if len(body.password) < 6:
            raise HTTPException(400, "密码至少 6 位")
        if db.scalar(select(User).where(func.lower(User.email) == email)):
            raise HTTPException(400, "该邮箱已注册")
        user = User(
            email=email,
            username=(body.username or "").strip() or email.split("@")[0],
            password_hash=hash_password(body.password),
            role="user",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return {"token": create_token(user), "user": {**user_view(user, db), **perm_svc.get_perm(db, user)}}
    except HTTPException:
        record_failure(reg_key)
        raise
    finally:
        db.close()


@router.post("/login")
def login(body: LoginIn, request: Request):
    login_key = f"login:{client_ip(request)}"
    check_rate_limit(login_key, limit=10, window_sec=300)
    account = body.account.strip().lower()
    db = SessionLocal()
    try:
        user = db.scalar(
            select(User).where((func.lower(User.email) == account) | (func.lower(User.username) == account))
        )
        if not user or not verify_password(body.password, user.password_hash):
            record_failure(login_key)
            raise HTTPException(400, "账号或密码错误")
        return {
            "token": create_token(user),
            "user": {**user_view(user, db), **perm_svc.get_perm(db, user)},
        }
    finally:
        db.close()


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        return {**user_view(user, db), **perm_svc.get_perm(db, user)}
    finally:
        db.close()


@router.get("/users/{uid}/perm")
def get_user_perm(uid: int, _admin: User = Depends(require_admin)):
    db = SessionLocal()
    try:
        target = db.get(User, uid)
        if not target:
            raise HTTPException(404, "用户不存在")
        return perm_svc.get_perm(db, target)
    finally:
        db.close()


@router.put("/users/{uid}/perm")
def put_user_perm(uid: int, body: PermIn, _admin: User = Depends(require_admin)):
    menus = [m for m in dict.fromkeys(body.menus) if m in perm_svc.ALL_MENUS]
    db = SessionLocal()
    try:
        target = db.get(User, uid)
        if not target:
            raise HTTPException(404, "用户不存在")
        if target.role == "admin":
            raise HTTPException(400, "管理员拥有全部权限，无需授权")
        # 报表细分权限：[{id, view, edit, manage, share}]；勾了 edit/manage/share 自动含查看
        perms = []
        for p in body.dashboard_perms[:200]:
            try:
                did = int(p.get("id"))
            except (TypeError, ValueError):
                continue
            entry = {
                "id": did,
                "view": bool(p.get("view")),
                "edit": bool(p.get("edit")),
                "manage": bool(p.get("manage")),
                "share": bool(p.get("share")),
            }
            if entry["edit"] or entry["manage"] or entry["share"]:
                entry["view"] = True
            if entry["view"]:
                perms.append(entry)
        row = db.query(UserPermission).filter_by(user_id=uid).first()
        if not row:
            row = UserPermission(user_id=uid)
            db.add(row)
        row.menus = menus
        row.dashboard_perms = perms or None
        row.dashboard_ids = None
        db.commit()
        return perm_svc.get_perm(db, target)
    finally:
        db.close()


@router.put("/profile")
def update_profile(body: ProfileIn, user: User = Depends(get_current_user)):
    name = body.username.strip()
    if not name:
        raise HTTPException(400, "名称不能为空")
    db = SessionLocal()
    try:
        u = db.get(User, user.id)
        u.username = name
        db.commit()
        db.refresh(u)
        return user_to_dict(u)
    finally:
        db.close()


@router.put("/password")
def change_password(body: PasswordIn, user: User = Depends(get_current_user)):
    """本人改密：集成免登自动建号（未设过密码）的用户无需旧密码。"""
    if len(body.new_password) < 6:
        raise HTTPException(400, "新密码至少 6 位")
    db = SessionLocal()
    try:
        u = db.get(User, user.id)
        if not u.no_password and not verify_password(body.old_password, u.password_hash):
            raise HTTPException(400, "当前密码不正确")
        u.password_hash = hash_password(body.new_password)
        u.no_password = False
        db.commit()
        db.refresh(u)
        return {"ok": True, "user": user_to_dict(u)}
    finally:
        db.close()


class AdminPasswordIn(BaseModel):
    new_password: str = Field(max_length=72)


@router.put("/users/{uid}/password")
def reset_user_password(uid: int, body: AdminPasswordIn, admin: User = Depends(require_admin)):
    """管理员重置任意用户的登录密码。"""
    if len(body.new_password) < 6:
        raise HTTPException(400, "新密码至少 6 位")
    db = SessionLocal()
    try:
        target = db.get(User, uid)
        if not target:
            raise HTTPException(404, "用户不存在")
        target.password_hash = hash_password(body.new_password)
        target.no_password = False
        db.commit()
        return {"ok": True}
    finally:
        db.close()


class UiPrefsIn(BaseModel):
    # None=本次不修改该字段；bg_color 空串=恢复默认背景；theme 空串=跟随全局皮肤
    bg_color: str | None = Field(default=None, max_length=32)
    theme: str | None = Field(default=None, max_length=10)
    bookmarks: dict | None = None  # 个人报表书签 {报表id: [{id,name,state,ts}]}


@router.put("/ui-prefs")
def update_ui_prefs(body: UiPrefsIn, user: User = Depends(get_current_user)):
    """个人界面偏好：仅本人可改；只更新本次提交的字段。"""
    if body.bg_color is not None:
        color = body.bg_color.strip()
        if color and not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", color):
            raise HTTPException(400, "背景颜色格式不正确（需为 #RGB 或 #RRGGBB）")
    if body.theme is not None and body.theme not in ("", "light", "dark", "auto"):
        raise HTTPException(400, "皮肤模式不正确")
    db = SessionLocal()
    try:
        u = db.get(User, user.id)
        prefs = dict(u.ui_prefs or {})
        if body.bg_color is not None:
            if body.bg_color.strip():
                prefs["bg_color"] = body.bg_color.strip()
            else:
                prefs.pop("bg_color", None)
        if body.theme is not None:
            if body.theme:
                prefs["theme"] = body.theme
            else:
                prefs.pop("theme", None)
        if body.bookmarks is not None:
            prefs["bookmarks"] = body.bookmarks
        u.ui_prefs = prefs
        db.commit()
        db.refresh(u)
        return user_view(u, db)
    finally:
        db.close()


@router.post("/avatar")
async def upload_avatar(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AVATAR_EXT:
        raise HTTPException(400, "仅支持 png/jpg/jpeg/gif/webp 图片")
    data = await file.read()
    if len(data) > AVATAR_MAX:
        raise HTTPException(400, "头像图片不能超过 2MB")
    fname = f"{user.id}_{int(time.time())}{ext}"
    (AVATAR_DIR / fname).write_bytes(data)
    db = SessionLocal()
    try:
        u = db.get(User, user.id)
        old = u.avatar or ""
        u.avatar = f"/api/uploads/avatars/{fname}"
        db.commit()
        db.refresh(u)
        if old.startswith("/api/uploads/avatars/"):
            old_file = AVATAR_DIR / old.rsplit("/", 1)[-1]
            if old_file.exists() and old_file.name != fname:
                old_file.unlink(missing_ok=True)
        return user_to_dict(u)
    finally:
        db.close()


@router.get("/users")
def list_users(_admin: User = Depends(require_admin)):
    db = SessionLocal()
    try:
        users = db.scalars(select(User).order_by(User.id)).all()
        return [{**user_to_dict(u), "created_at": u.created_at.strftime("%Y-%m-%d %H:%M")} for u in users]
    finally:
        db.close()


@router.delete("/users/{uid}")
def delete_user(uid: int, admin: User = Depends(require_admin)):
    db = SessionLocal()
    try:
        target = db.get(User, uid)
        if not target:
            raise HTTPException(404, "用户不存在")
        if target.is_super:
            raise HTTPException(400, "超级管理员账号不允许删除")
        if target.id == admin.id:
            raise HTTPException(400, "不能删除自己的账号")
        # 级联清理该用户的对话历史与权限行（均无外键约束，需手动删，避免新用户继承旧权限）
        for cs in db.scalars(select(ChatSession).where(ChatSession.user_id == target.id)).all():
            db.delete(cs)
        for up in db.scalars(select(UserPermission).where(UserPermission.user_id == target.id)).all():
            db.delete(up)
        for sub in db.scalars(select(Subscription).where(Subscription.owner_id == target.id)).all():
            db.delete(sub)
        db.delete(target)
        db.commit()
        return {"ok": True}
    finally:
        db.close()
