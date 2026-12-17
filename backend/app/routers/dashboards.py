"""看板（报表）CRUD。布局以 JSON 文本存储。

权限：admin 全权；普通用户按 admin 分配的细分权限（查看/编辑/管理/分享）控制。
新建报表仅 admin；编辑（保存/改名/布局更新）需 edit；删除需 manage。
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dashboard, MetricSnapshot, Subscription, User
from ..schemas import DashboardIn, DashboardOut, DashboardPatch
from ..services import perm
from ..services.audit import record
from ..services.auth import get_current_user

router = APIRouter(prefix="/dashboards", tags=["dashboards"])


def _serialize(row: Dashboard, p: dict | None = None) -> dict:
    out = DashboardOut.model_validate(row).model_dump(mode="json")
    if p is not None:
        out["perms"] = p
    return out


def _require_dash_access(user: User, db: Session, dashboard_id: int, *abilities: str) -> dict:
    """非 admin 校验报表细分权限，返回该用户的权限项（admin 返回满权）。"""
    if user.role == "admin":
        return {"view": True, "edit": True, "manage": True, "share": True}
    p = perm.get_perm(db, user)
    entry = perm.dash_perm_entry(p, dashboard_id)
    if not any(entry.get(a) for a in abilities):
        raise HTTPException(403, "无权执行该操作，请联系管理员授权")
    return entry


@router.get("")
def list_dashboards(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Dashboard).order_by(Dashboard.updated_at.desc()).all()
    if user.role == "admin":
        return [_serialize(r) for r in rows]
    p = perm.get_perm(db, user)
    out = []
    for r in rows:
        e = perm.dash_perm_entry(p, r.id)
        if e.get("view"):
            out.append(_serialize(r, {"view": True, "edit": bool(e.get("edit")), "manage": bool(e.get("manage")), "share": bool(e.get("share"))}))
    return out


@router.post("")
def create_dashboard(data: DashboardIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(403, "新建报表仅管理员可操作")
    if db.query(Dashboard).filter_by(name=data.name).first():
        raise HTTPException(400, "同名看板已存在")
    row = Dashboard(
        name=data.name,
        description=data.description,
        layout=data.layout and json.dumps(data.layout, ensure_ascii=False),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.get("/{dashboard_id}")
def get_dashboard(
    dashboard_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Dashboard, dashboard_id)
    if not row:
        raise HTTPException(404, "看板不存在")
    if user.role == "admin":
        # 审计：查看报表留痕
        record(db, user, "view", row.id, row.name, ip=request.client.host if request else None)
        db.commit()
        return _serialize(row, {"view": True, "edit": True, "manage": True, "share": True})
    p = perm.get_perm(db, user)
    if not perm.can_view_dashboard(p, dashboard_id):
        raise HTTPException(403, "无权查看该报表，请联系管理员授权")
    # 审计：查看报表留痕
    record(db, user, "view", row.id, row.name, ip=request.client.host if request else None)
    db.commit()
    e = perm.dash_perm_entry(p, dashboard_id)
    return _serialize(row, {"view": True, "edit": bool(e.get("edit")), "manage": bool(e.get("manage")), "share": bool(e.get("share"))})


@router.put("/{dashboard_id}")
def update_dashboard(
    dashboard_id: int,
    data: DashboardPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Dashboard, dashboard_id)
    if not row:
        raise HTTPException(404, "看板不存在")
    _require_dash_access(user, db, dashboard_id, "edit", "manage")
    if data.name and data.name != row.name and db.query(Dashboard).filter_by(name=data.name).first():
        raise HTTPException(400, "同名看板已存在")
    if data.name:
        row.name = data.name
    if data.description is not None:
        row.description = data.description
    if data.layout is not None:
        row.layout = json.dumps(data.layout, ensure_ascii=False)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete("/{dashboard_id}")
def delete_dashboard(dashboard_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Dashboard, dashboard_id)
    if not row:
        raise HTTPException(404, "看板不存在")
    _require_dash_access(user, db, dashboard_id, "manage")
    # 级联清理订阅与指标历史（无外键约束，需手动删）
    db.query(Subscription).filter_by(dashboard_id=dashboard_id).delete(synchronize_session=False)
    db.query(MetricSnapshot).filter_by(dashboard_id=dashboard_id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/{dashboard_id}/history")
def component_history(
    dashboard_id: int, item: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """组件指标历史快照（每日作业追加），用于环比/趋势回看。"""
    _require_dash_access(user, db, dashboard_id, "view")
    q = db.query(MetricSnapshot).filter_by(dashboard_id=dashboard_id)
    if item:
        q = q.filter_by(item_i=item)
    rows = q.order_by(MetricSnapshot.snap_date.asc(), MetricSnapshot.item_i.asc()).limit(800).all()
    return [
        {
            "item_i": r.item_i,
            "title": r.title,
            "date": r.snap_date,
            "value": r.value,
            "row_count": r.row_count,
        }
        for r in rows
    ]
