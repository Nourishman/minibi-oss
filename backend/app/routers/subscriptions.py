"""报表订阅推送：CRUD + 立即测试发送。普通用户管理自己的订阅，admin 可管理全部。"""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dashboard, Subscription, User
from .dashboards import _require_dash_access
from ..services.auth import get_current_user
from ..services.push import run_subscription

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])

FORMATS = ("excel", "pdf", "png")
CHANNELS = ("email", "wecom", "dingtalk", "feishu")


class SubscriptionIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    dashboard_id: int
    formats: list[str]
    channels: list[str]
    emails: str | None = None
    webhook: str | None = None  # 企微
    dingtalk_webhook: str | None = None
    dingtalk_secret: str | None = None
    feishu_webhook: str | None = None
    feishu_secret: str | None = None
    schedule: dict
    params: list[dict] | None = None  # 数据集参数 [{dataset_id, name, value}]
    enabled: bool = True


def _serialize(s: Subscription) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "dashboard_id": s.dashboard_id,
        "owner_id": s.owner_id,
        "formats": s.formats or [],
        "channels": s.channels or [],
        "emails": s.emails or "",
        "webhook": s.webhook or "",
        "dingtalk_webhook": s.dingtalk_webhook or "",
        "dingtalk_secret": s.dingtalk_secret or "",
        "feishu_webhook": s.feishu_webhook or "",
        "feishu_secret": s.feishu_secret or "",
        "schedule": s.schedule or {},
        "params": s.params or [],
        "enabled": bool(s.enabled),
        "last_run": s.last_run,
        "last_status": s.last_status or "",
    }


def _clean_params(params) -> list | None:
    out = []
    for p in params or []:
        if isinstance(p, dict) and p.get("name") and str(p.get("name")).strip():
            out.append(
                {
                    "dataset_id": int(p.get("dataset_id") or 0),
                    "name": str(p["name"]).strip(),
                    "value": str(p.get("value") or "").strip(),
                }
            )
    out = [p for p in out if p["dataset_id"] and p["value"]]
    return out or None


def _validate(body: SubscriptionIn) -> tuple[list, list]:
    fmts = [f for f in dict.fromkeys(body.formats) if f in FORMATS]
    chans = [c for c in dict.fromkeys(body.channels) if c in CHANNELS]
    if not fmts:
        raise HTTPException(400, "请至少选择一种附件格式（Excel/PDF/图片）")
    if not chans:
        raise HTTPException(400, "请至少选择一种推送渠道（邮件/企微）")
    sch = body.schedule or {}
    if sch.get("type") not in ("daily", "weekly"):
        raise HTTPException(400, "推送周期必须是 daily（每天）或 weekly（每周）")
    if not re.fullmatch(r"\d{1,2}:\d{2}", str(sch.get("time") or "")):
        raise HTTPException(400, "推送时间格式不正确，如 08:30")
    if "email" in chans and not (body.emails or "").strip():
        raise HTTPException(400, "邮件渠道需填写收件邮箱")
    if "wecom" in chans and not (body.webhook or "").strip():
        raise HTTPException(400, "企微渠道需填写机器人 Webhook")
    if "dingtalk" in chans and not (body.dingtalk_webhook or "").strip():
        raise HTTPException(400, "钉钉渠道需填写机器人 Webhook")
    if "feishu" in chans and not (body.feishu_webhook or "").strip():
        raise HTTPException(400, "飞书渠道需填写机器人 Webhook")
    return fmts, chans


@router.get("")
def list_subs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Subscription)
    if user.role != "admin":
        q = q.filter_by(owner_id=user.id)
    return [_serialize(s) for s in q.order_by(Subscription.id).all()]


@router.post("")
def create_sub(body: SubscriptionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.get(Dashboard, body.dashboard_id):
        raise HTTPException(404, "报表不存在")
    # 安全：只能订阅自己有查看权限的报表，防止借推送越权获取数据
    _require_dash_access(user, db, body.dashboard_id, "view")
    fmts, chans = _validate(body)
    s = Subscription(
        name=body.name.strip(),
        dashboard_id=body.dashboard_id,
        owner_id=user.id,
        formats=fmts,
        channels=chans,
        emails=(body.emails or "").strip() or None,
        webhook=(body.webhook or "").strip() or None,
        dingtalk_webhook=(body.dingtalk_webhook or "").strip() or None,
        dingtalk_secret=(body.dingtalk_secret or "").strip() or None,
        feishu_webhook=(body.feishu_webhook or "").strip() or None,
        feishu_secret=(body.feishu_secret or "").strip() or None,
        schedule=body.schedule,
        params=_clean_params(body.params),
        enabled=body.enabled,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return _serialize(s)


@router.put("/{sub_id}")
def update_sub(sub_id: int, body: SubscriptionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.get(Subscription, sub_id)
    if not s:
        raise HTTPException(404, "订阅不存在")
    if user.role != "admin" and s.owner_id != user.id:
        raise HTTPException(403, "只能修改自己的订阅")
    _require_dash_access(user, db, body.dashboard_id, "view")
    if not db.get(Dashboard, body.dashboard_id):
        raise HTTPException(404, "报表不存在")
    fmts, chans = _validate(body)
    s.name = body.name.strip()
    s.dashboard_id = body.dashboard_id
    s.formats = fmts
    s.channels = chans
    s.emails = (body.emails or "").strip() or None
    s.webhook = (body.webhook or "").strip() or None
    s.dingtalk_webhook = (body.dingtalk_webhook or "").strip() or None
    s.dingtalk_secret = (body.dingtalk_secret or "").strip() or None
    s.feishu_webhook = (body.feishu_webhook or "").strip() or None
    s.feishu_secret = (body.feishu_secret or "").strip() or None
    s.schedule = body.schedule
    s.params = _clean_params(body.params)
    s.enabled = body.enabled
    db.commit()
    db.refresh(s)
    return _serialize(s)


@router.delete("/{sub_id}")
def delete_sub(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.get(Subscription, sub_id)
    if not s:
        raise HTTPException(404, "订阅不存在")
    if user.role != "admin" and s.owner_id != user.id:
        raise HTTPException(403, "只能删除自己的订阅")
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.post("/{sub_id}/run")
def run_now(sub_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """立即执行一次（测试推送），同步返回结果。"""
    s = db.get(Subscription, sub_id)
    if not s:
        raise HTTPException(404, "订阅不存在")
    if user.role != "admin" and s.owner_id != user.id:
        raise HTTPException(403, "只能操作自己的订阅")
    return {"status": run_subscription(sub_id)}
