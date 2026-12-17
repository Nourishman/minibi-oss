"""全局配置：目录、元数据库、LLM 默认值。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")

HOST = os.environ.get("MINIBI_HOST", "127.0.0.1")
PORT = int(os.environ.get("MINIBI_PORT", "8000"))
ALLOW_REGISTRATION = os.environ.get("MINIBI_ALLOW_REGISTRATION") == "1"

# 默认使用本地 SQLite，可通过 DATABASE_URL 改用 PostgreSQL。
META_DB_URL = os.environ.get("DATABASE_URL") or f"sqlite:///{(DATA_DIR / 'minibi.db').as_posix()}"

# 内置演示库
DEMO_DB_PATH = DATA_DIR / "demo.db"

# Fernet 密钥文件（数据源密码 / API Key 加密）
SECRET_FILE = DATA_DIR / ".secret.key"

# 用户上传文件（头像等）
UPLOAD_DIR = DATA_DIR / "uploads"
AVATAR_DIR = UPLOAD_DIR / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)

# 登录令牌有效期（天）
JWT_EXPIRE_DAYS = int(os.environ.get("MINIBI_JWT_DAYS", "7"))

# LLM 默认值（设置页可覆盖）
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.3"))

# 查询行数上限
MAX_QUERY_LIMIT = 10000
PROC_ROW_LIMIT = 50000
