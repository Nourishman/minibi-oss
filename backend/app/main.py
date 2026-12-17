"""MiniBI 后端入口。生产模式下同时托管前端构建产物（单端口部署）。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, UPLOAD_DIR
from .database import SessionLocal, init_db
from .models import User
from .routers import ai, audit, auth, charts, chats, dashboards, datasources, datasets, llm, sql_examples, subscriptions, system
from .seed.demo_data import ensure_seed
from .services import perm, push
from .services.auth import decode_token


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    auth.ensure_admin()
    ensure_seed()
    push.start_scheduler()
    yield


app = FastAPI(title="MiniBI API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],  # 生产前后端同源（8000 端口），无需跨域；仅放行开发模式 Vite 端口
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    """基础安全响应头：防 MIME 嗅探、限制 Referrer 泄露。

    注意：刻意不加 X-Frame-Options，允许内网其他系统以 iframe 嵌入本系统页面；
    如需禁止被嵌入，可在此加回 X-Frame-Options: DENY 或 CSP frame-ancestors。
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.middleware("http")
async def no_cache_html(request, call_next):
    """HTML 文档禁止缓存，避免升级后浏览器引用过期的资源哈希。

    覆盖所有 SPA 路由路径（最后一个分段无文件扩展名的请求，如 /view/2、/dashboards），
    静态资源（.js/.css/图片等带扩展名）不受影响。
    """
    response = await call_next(request)
    path = request.url.path
    last = path.rsplit("/", 1)[-1]
    if not path.startswith("/api") and last and "." not in last:
        response.headers["Cache-Control"] = "no-cache"
    return response


# 无需登录即可访问的 API（登录/注册/健康检查/品牌设置/头像静态文件）
_PUBLIC_API = {
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/sso"),
    ("GET", "/api/health"),
    ("GET", "/api/system/settings"),
}


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    """除白名单外，所有 /api 请求必须携带有效 Bearer token，并按用户权限放行。"""
    path = request.url.path
    if (
        path.startswith("/api/")
        and request.method != "OPTIONS"
        and (request.method, path) not in _PUBLIC_API
        and not path.startswith("/api/uploads/")
    ):
        token = request.headers.get("Authorization", "")
        token = token[7:] if token.startswith("Bearer ") else ""
        payload = decode_token(token)
        user = None
        deny = None
        if payload:
            db = SessionLocal()
            try:
                user = db.get(User, int(payload["sub"]))
                if user:
                    deny = perm.check_access(user, db, request.method, path)
            except (KeyError, ValueError, TypeError):
                user = None
            finally:
                db.close()
        if not user:
            return JSONResponse(status_code=401, content={"detail": "未登录或登录已过期"})
        if deny:
            return JSONResponse(status_code=403, content={"detail": deny})
    return await call_next(request)


API = "/api"
app.include_router(auth.router, prefix=API)
app.include_router(chats.router, prefix=API)
app.include_router(datasources.router, prefix=API)
app.include_router(datasets.router, prefix=API)
app.include_router(sql_examples.router, prefix=API)
app.include_router(audit.router, prefix=API)
app.include_router(charts.router, prefix=API)
app.include_router(dashboards.router, prefix=API)
app.include_router(llm.router, prefix=API)
app.include_router(ai.router, prefix=API)
app.include_router(system.router, prefix=API)
app.include_router(subscriptions.router, prefix=API)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "MiniBI"}


# 用户上传文件（头像）
app.mount("/api/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

# 生产模式：服务前端构建产物（Vue Router 使用 hash 模式，无需 SPA fallback）
_DIST = BASE_DIR.parent / "frontend" / "dist"
if _DIST.exists():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="frontend")
