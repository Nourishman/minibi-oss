"""AI 助手对话历史：用户保存/查看/删除自己的会话；admin 可查看与删除所有人的会话。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import ChatMessage, ChatSession, User
from ..services.auth import get_current_user

router = APIRouter(prefix="/chats", tags=["chats"])


class SessionIn(BaseModel):
    title: str = Field(default="新对话", max_length=120)
    messages: list[dict] = []  # [{role: user|assistant, content}]


class MessageIn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=50000)


def _get_owned(session_id: int, user: User, db: Session, admin_read: bool = False) -> ChatSession:
    """取会话：owner 或 admin（admin_read=True 时 admin 可读他人，删除同样允许）。"""
    s = db.scalar(
        select(ChatSession).options(joinedload(ChatSession.messages)).where(ChatSession.id == session_id)
    )
    if not s:
        raise HTTPException(404, "会话不存在")
    if s.user_id != user.id and user.role != "admin":
        raise HTTPException(403, "无权限访问该会话")
    return s


@router.post("/sessions")
def create_session(body: SessionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = ChatSession(user_id=user.id, title=(body.title or "新对话").strip()[:120] or "新对话")
    db.add(s)
    db.flush()
    for m in body.messages[:100]:
        role = str(m.get("role", ""))
        content = str(m.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            db.add(ChatMessage(session_id=s.id, role=role, content=content[:50000]))
    db.commit()
    return {"id": s.id}


@router.get("/sessions")
def list_sessions(
    scope: str = "mine",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """scope=mine 返回自己的会话；scope=all 仅 admin，返回全部用户会话（带用户名）。"""
    if scope == "all":
        if user.role != "admin":
            raise HTTPException(403, "仅管理员可查看全部会话")
        from sqlalchemy import func

        rows = db.execute(
            select(ChatSession, User.username)
            .join(User, User.id == ChatSession.user_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(500)
        ).all()
        ids = [s.id for s, _ in rows]
        counts = (
            dict(
                db.execute(
                    select(ChatMessage.session_id, func.count())
                    .where(ChatMessage.session_id.in_(ids))
                    .group_by(ChatMessage.session_id)
                ).all()
            )
            if ids
            else {}
        )
        return [
            {
                "id": s.id,
                "title": s.title,
                "username": uname,
                "count": counts.get(s.id, 0),
                "updated_at": s.updated_at.strftime("%Y-%m-%d %H:%M"),
            }
            for s, uname in rows
        ]
    rows = db.scalars(
        select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc())
    ).all()
    return [
        {
            "id": s.id,
            "title": s.title,
            "count": len(s.messages or []),
            "updated_at": s.updated_at.strftime("%Y-%m-%d %H:%M"),
        }
        for s in rows
    ]


@router.get("/sessions/{sid}")
def get_session(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _get_owned(sid, user, db)
    return {
        "id": s.id,
        "title": s.title,
        "owner": s.user_id == user.id,
        "messages": [{"role": m.role, "content": m.content} for m in s.messages],
    }


@router.post("/sessions/{sid}/messages")
def append_message(
    sid: int,
    body: MessageIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.get(ChatSession, sid)
    if not s:
        raise HTTPException(404, "会话不存在")
    if s.user_id != user.id:
        raise HTTPException(403, "只能在自己的会话中追加消息")
    db.add(ChatMessage(session_id=sid, role=body.role, content=body.content.strip()))
    db.commit()
    return {"ok": True}


@router.delete("/sessions/{sid}")
def delete_session(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _get_owned(sid, user, db)
    db.delete(s)
    db.commit()
    return {"ok": True}
