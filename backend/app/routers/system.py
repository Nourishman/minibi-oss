"""系统外观与品牌设置：项目名称 / 图标 / 皮肤模式 / 邮件推送 SMTP。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import ALLOW_REGISTRATION
from ..database import get_db
from ..models import SystemSetting, User
from ..schemas import SystemSettingsIn
from ..services.auth import require_admin
from ..utils.crypto import encrypt

router = APIRouter(prefix="/system", tags=["system"])

MAX_LOGO_SIZE = 600_000  # data URL 最大长度（约 450KB 图片）
THEMES = ("light", "dark", "auto")


MAX_QUICK_ASKS = 20
MENU_KEYS = ("dashboards", "datasources", "datasets", "examples", "assistant", "users", "audit", "subs", "settings")


DEFAULT_WATERMARK = {"enabled": False, "text": "", "opacity": 0.06}
DEFAULT_DAILY_JOB = {"time": "06:30", "preheat": False, "dashboard_ids": []}


def _clean_daily_job(w: dict | None, prev: dict | None = None) -> dict:
    import re as _re

    out = dict(DEFAULT_DAILY_JOB)
    if isinstance(prev, dict):
        out["time"] = prev.get("time") or out["time"]
        out["preheat"] = bool(prev.get("preheat"))
        out["dashboard_ids"] = prev.get("dashboard_ids") or []
    if isinstance(w, dict):
        t = str(w.get("time") or "").strip()
        if _re.fullmatch(r"\d{1,2}:\d{2}", t):
            out["time"] = t
        out["preheat"] = bool(w.get("preheat"))
        ids = []
        for i in w.get("dashboard_ids") or []:
            try:
                ids.append(int(i))
            except (TypeError, ValueError):
                continue
        out["dashboard_ids"] = ids
    return out


def _clean_watermark(w: dict | None) -> dict:
    out = dict(DEFAULT_WATERMARK)
    if isinstance(w, dict):
        out["enabled"] = bool(w.get("enabled"))
        out["text"] = str(w.get("text") or "").strip()[:60]
        try:
            out["opacity"] = min(0.2, max(0.02, float(w.get("opacity") or 0.06)))
        except (TypeError, ValueError):
            out["opacity"] = 0.06
    return out


def _serialize(row: SystemSetting | None) -> dict:
    if not row:
        return {
            "app_name": "MiniBI",
            "logo": "",
            "theme": "light",
            "welcome": "",
            "quick_asks": [],
            "menu_items": [],
            "aside_footer": "",
            "watermark": dict(DEFAULT_WATERMARK),
            "daily_job": dict(DEFAULT_DAILY_JOB),
        }
    return {
        "app_name": row.app_name or "MiniBI",
        "logo": row.logo or "",
        "theme": row.theme or "light",
        "welcome": row.welcome or "",
        "quick_asks": row.quick_asks or [],
        "menu_items": row.menu_items or [],
        "aside_footer": row.aside_footer or "",
        "watermark": _clean_watermark(row.watermark),
        "daily_job": _clean_daily_job(row.daily_job),
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {**_serialize(db.get(SystemSetting, 1)), "allow_registration": ALLOW_REGISTRATION}


@router.put("/settings")
def save_settings(body: SystemSettingsIn, db: Session = Depends(get_db)):
    row = db.get(SystemSetting, 1)
    if not row:
        row = SystemSetting(id=1)
        db.add(row)
    if body.app_name is not None:
        name = body.app_name.strip()[:50]
        row.app_name = name or "MiniBI"
    if body.logo is not None:
        logo = body.logo.strip()
        if logo and not logo.startswith(("data:image/", "http://", "https://", "/")):
            raise HTTPException(400, "图标仅支持图片地址（http/https）或 data URL")
        if len(logo) > MAX_LOGO_SIZE:
            raise HTTPException(400, "图标文件过大，请使用 450KB 以内的图片")
        row.logo = logo or None
    if body.theme is not None:
        if body.theme not in THEMES:
            raise HTTPException(400, f"皮肤模式必须是 {THEMES}")
        row.theme = body.theme
    if body.welcome is not None:
        row.welcome = body.welcome.strip() or None
    if body.quick_asks is not None:
        asks = [a.strip() for a in body.quick_asks if isinstance(a, str) and a.strip()]
        row.quick_asks = asks[:MAX_QUICK_ASKS] or None
    if body.menu_items is not None:
        items = []
        for m in body.menu_items[:20]:
            if not isinstance(m, dict):
                continue
            key = str(m.get("key", "")).strip()
            if key not in MENU_KEYS:
                continue
            items.append(
                {
                    "key": key,
                    "icon": str(m.get("icon", "")).strip()[:8],
                    "label": str(m.get("label", "")).strip()[:20],
                }
            )
        row.menu_items = items or None
    if body.aside_footer is not None:
        row.aside_footer = body.aside_footer.strip()[:100] or None
    if body.watermark is not None:
        row.watermark = _clean_watermark(body.watermark)
    if body.daily_job is not None:
        row.daily_job = _clean_daily_job(body.daily_job, row.daily_job)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.post("/snapshot-now")
def snapshot_now(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """立即执行每日作业：指标历史追加 +（开启预热时）T+1 快照预热。"""
    from ..services.history import preheat_daily, snapshot_dashboards

    row = db.get(SystemSetting, 1)
    dj = dict(row.daily_job or {}) if row else {}
    ids = [int(i) for i in (dj.get("dashboard_ids") or []) if str(i).strip().lstrip("-").isdigit()] or None
    warmed = preheat_daily(db, ids) if dj.get("preheat") else 0
    snapped = snapshot_dashboards(db, ids)
    return {"ok": True, "preheated": warmed, "snapshots": snapped}


# ---------------- 邮件推送 SMTP 配置（admin；密码加密存储，读取时不回传） ----------------
class SmtpIn(BaseModel):
    host: str = ""
    port: int = 25
    ssl: bool = False
    user: str = ""
    sender: str = ""
    password: str = ""  # 留空 = 不修改已保存的密码


@router.get("/smtp")
def get_smtp(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.get(SystemSetting, 1)
    cfg = (row.smtp or {}) if row else {}
    return {
        "host": cfg.get("host", ""),
        "port": cfg.get("port", 25),
        "ssl": bool(cfg.get("ssl")),
        "user": cfg.get("user", ""),
        "sender": cfg.get("sender", ""),
        "has_password": bool(cfg.get("pass")),
    }


@router.put("/smtp")
def save_smtp(body: SmtpIn, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.host.strip() and not body.sender.strip() and not body.user.strip():
        raise HTTPException(400, "请填写发件人地址（或 SMTP 账号）")
    row = db.get(SystemSetting, 1)
    if not row:
        row = SystemSetting(id=1)
        db.add(row)
    cfg = dict(row.smtp or {})
    cfg.update(
        {
            "host": body.host.strip(),
            "port": max(1, int(body.port or 25)),
            "ssl": bool(body.ssl),
            "user": body.user.strip(),
            "sender": body.sender.strip() or body.user.strip(),
        }
    )
    if body.password:
        cfg["pass"] = encrypt(body.password)
    row.smtp = cfg
    db.commit()
    return {"ok": True}
