"""审计日志写入（查看报表由后端自动记录；导出/打印由前端上报）。"""
from ..models import AuditLog, User

ACTION_LABELS = {"view": "查看报表", "export": "导出报表", "print": "打印报表"}


def record(db, user: User | None, action: str, target_id=None, target_name=None, detail=None, ip=None):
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
