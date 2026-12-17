"""登录鉴权：pbkdf2 密码哈希 + JWT 令牌 + FastAPI 依赖。"""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..config import JWT_EXPIRE_DAYS
from ..database import SessionLocal
from ..models import User
from ..utils.crypto import local_key

ALGO = "HS256"
PBKDF2_ROUNDS = 120_000


def _jwt_secret() -> bytes:
    """优先使用环境变量中的稳定签名密钥，开发环境再回退到本地文件。"""
    configured_secret = os.environ.get("JWT_SECRET", "").strip()
    if configured_secret:
        return configured_secret.encode()
    return hashlib.sha256(b"minibi-jwt:" + local_key()).digest()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ROUNDS)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, TypeError):
        return False


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),  # PyJWT 2.x 要求 sub 为字符串
        "exp": now + timedelta(days=JWT_EXPIRE_DAYS),
        "iat": now,
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=ALGO)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=[ALGO])
    except jwt.PyJWTError:
        return None


def user_to_dict(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "avatar": u.avatar,
        "role": u.role,
        "is_super": bool(u.is_super),
        "ui_prefs": u.ui_prefs or {},
        "no_password": bool(u.no_password),
    }


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else ""
    payload = decode_token(token) if token else None
    user = None
    if payload:
        try:
            user = db.get(User, int(payload["sub"]))
        except (KeyError, ValueError, TypeError):
            user = None
    if not user:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
