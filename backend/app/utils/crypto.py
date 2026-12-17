"""Fernet 对称加密：保护数据源密码与 LLM API Key。密钥自动生成并保存到本地文件。"""
import os

from cryptography.fernet import Fernet

from ..config import SECRET_FILE


def local_key() -> bytes:
    # 首次登录和首次保存数据源都可能初始化密钥，必须使用同一种 Fernet 格式。
    if not SECRET_FILE.exists():
        try:
            fd = os.open(SECRET_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
    return SECRET_FILE.read_bytes().strip()


def encrypt(text: str | None) -> str | None:
    if text is None or text == "":
        return None
    return Fernet(local_key()).encrypt(text.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    return Fernet(local_key()).decrypt(token.encode()).decode()
