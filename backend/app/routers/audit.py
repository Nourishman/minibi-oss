"""审计日志：查看/导出/打印报表的留痕与查询；admin 可删除/批量清理。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, User
from ..services.audit import ACTION_LABELS, record
from ..services.auth import get_current_user, require_admin

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditIn(BaseModel):
    action: str = Field(pattern="^(export|print)$")  # view 由后端自动记录，不接受上报
    target_id: str | None = Field(default=None, max_length=50)
    target_name: str | None = Field(default=None, max_length=120)
    detail: str | None = Field(default=None, max_length=255)


def record(db: Session, user: User | None, action: str, target_id=None, target_name=None, detail=None, ip=None):
    """写一条审计记录（内部使用：查看报表时自动调用）。"""
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            username=user.username if user else "-",
            action=action,
            target_type="dashboard",
            target_id=str(target_id) if target_id is not None else None,
            target_name=(target_name or "")[:120] or None,
            detail=(detail or "")[:255] or None,
            ip=ip,
        )
    )


@router.post("/logs")
def report_log(request: Request, body: AuditIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """前端上报导出/打印事件。"""
    record(
        db,
        user,
        body.action,
        body.target_id,
        body.target_name,
        body.detail,
        request.client.host if request else None,
    )
    db.commit()
    return {"ok": True}


@router.get("/logs")
def list_logs(
    username: str = "",
    action: str = "",
    page: int = 1,
    page_size: int = 50,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """审计日志查询（仅管理员），按时间倒序分页。"""
    page = max(1, page)
    page_size = max(1, min(200, page_size))
    conds = []
    if username.strip():
        conds.append(AuditLog.username.contains(username.strip()))
    if action in ACTION_LABELS:
        conds.append(AuditLog.action == action)
    q = select(AuditLog)
    if conds:
        q = q.where(*conds)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    return {
        "total": total or 0,
        "items": [
            {
                "id": i.id,
                "username": i.username,
                "action": i.action,
                "action_label": ACTION_LABELS.get(i.action, i.action),
                "target_id": i.target_id,
                "target_name": i.target_name,
                "detail": i.detail,
                "ip": i.ip,
                "created_at": i.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            }
            for i in items
        ],
    }


class AuditDeleteIn(BaseModel):
    ids: list[int] = []  # 指定删除的日志 id
    all: bool = False  # True=按当前筛选条件批量清理（username/action）
    username: str = ""
    action: str = ""


@router.delete("/logs")
def delete_logs(body: AuditDeleteIn, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """删除审计日志（仅管理员）：按 id 批量删除，或按筛选条件清理。"""
    if body.all:
        conds = []
        if body.username.strip():
            conds.append(AuditLog.username.contains(body.username.strip()))
        if body.action in ACTION_LABELS:
            conds.append(AuditLog.action == body.action)
        q = db.query(AuditLog)
        if conds:
            q = q.filter(*conds)
        n = q.delete(synchronize_session=False)
    else:
        ids = list(dict.fromkeys(body.ids))[:5000]
        if not ids:
            raise HTTPException(400, "请选择要删除的记录")
        n = db.query(AuditLog).filter(AuditLog.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "deleted": int(n or 0)}
