"""大模型能力：NL2SQL / 智能解读 / 趋势 / 异常 / 流式对话 / 服务配置。"""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE
from ..database import SessionLocal, get_db
from ..models import AIConfig, DataSource, LLMSetting, User
from ..schemas import ChatIn, InsightIn, LLMSettingsIn, NL2SQLIn, SeriesIn
from ..services import perm
from ..services.auth import get_current_user
from ..services.llm import client, service
from ..services.llm.agent import run_agent_stream
from ..services.llm.db_tools import load_ai_config
from ..services.llm.prompts import CHAT_SYSTEM_PROMPT
from ..utils.crypto import encrypt


def _llm_ctx(user: User = Depends(get_current_user)) -> User:
    """记录当前请求用户：LLM 调用优先使用其个人配置，否则系统默认。"""
    perm.llm_user_id.set(user.id)
    return user


router = APIRouter(prefix="/llm", tags=["llm"], dependencies=[Depends(_llm_ctx)])


@router.get("/settings")
def get_settings(user: User = Depends(_llm_ctx), db: Session = Depends(get_db)):
    if user.role == "admin":
        row = db.query(LLMSetting).filter_by(user_id=None).first()
        scope = "system"
    else:
        row = db.query(LLMSetting).filter_by(user_id=user.id).first()
        scope = "personal"
    configured = client.load_settings(db) is not None
    if row:
        source = "页面配置" if row.api_key_enc else "未配置"
        base_url, model, temperature, provider = row.base_url, row.model, row.temperature, row.provider
    elif scope == "system":
        source = "环境变量" if (LLM_BASE_URL and LLM_API_KEY) else "未配置"
        base_url, model, temperature, provider = LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE, "OpenAI 兼容"
    else:
        source = "未配置"
        base_url, model, temperature, provider = "", LLM_MODEL, LLM_TEMPERATURE, "OpenAI 兼容"
    return {
        "configured": configured,
        "mock_mode": not configured,
        "scope": scope,
        "personal": bool(row and row.api_key_enc),
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "temperature": temperature,
        "has_key": bool((row and row.api_key_enc) or (scope == "system" and LLM_API_KEY)),
        "source": source,
    }


@router.put("/settings")
def save_settings(body: LLMSettingsIn, user: User = Depends(_llm_ctx), db: Session = Depends(get_db)):
    if user.role == "admin":
        row = db.query(LLMSetting).filter_by(user_id=None).first()
        if not row:
            row = LLMSetting(id=1, user_id=None)
            db.add(row)
    else:
        row = db.query(LLMSetting).filter_by(user_id=user.id).first()
        if body.clear_key:
            if row:
                db.delete(row)
                db.commit()
            return {"ok": True, "mock_mode": client.is_mock(db)}
        if not row:
            row = LLMSetting(user_id=user.id)
            db.add(row)
    row.provider = body.provider
    row.base_url = body.base_url.strip()
    row.model = body.model.strip() or "gpt-4o-mini"
    row.temperature = max(0.0, min(2.0, body.temperature))
    if body.clear_key:
        row.api_key_enc = None
    elif body.api_key:
        row.api_key_enc = encrypt(body.api_key)
    db.commit()
    return {"ok": True, "mock_mode": client.is_mock(db)}


@router.post("/settings/test")
def test_settings(db: Session = Depends(get_db)):
    import time

    s = client.load_settings(db)
    if not s:
        return {"ok": False, "message": "尚未配置大模型服务，当前为模拟模式"}
    start = time.time()
    try:
        reply = client.chat([{"role": "user", "content": "请只回复两个字：正常"}], timeout=30, db=db)
        return {
            "ok": True,
            "message": f"连接成功，模型回复：{reply[:50]}",
            "latency_ms": int((time.time() - start) * 1000),
        }
    except RuntimeError as exc:
        return {"ok": False, "message": str(exc)}


@router.post("/nl2sql")
def nl2sql_ep(body: NL2SQLIn, db: Session = Depends(get_db)):
    ds = db.get(DataSource, body.datasource_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    try:
        return service.nl2sql(ds, body.question, body.limit, db=db)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))
    except json.JSONDecodeError:
        raise HTTPException(502, "大模型返回内容不是合法 JSON，请重试或更换模型")


@router.post("/insight")
def insight_ep(body: InsightIn, db: Session = Depends(get_db)):
    return service.insight(body.title, body.chart_type, body.dimensions, body.measures, body.columns, body.rows)


@router.post("/trend")
def trend_ep(body: SeriesIn, db: Session = Depends(get_db)):
    if not body.rows:
        raise HTTPException(400, "没有可分析的数据")
    return service.trend(body.rows, body.label_field, body.value_field)


@router.post("/anomaly")
def anomaly_ep(body: SeriesIn, db: Session = Depends(get_db)):
    if not body.rows:
        raise HTTPException(400, "没有可分析的数据")
    return service.anomaly(body.rows, body.label_field, body.value_field)


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


@router.post("/chat/stream")
async def chat_stream_ep(body: ChatIn):
    async def gen():
        db = SessionLocal()
        try:
            if client.is_mock(db):
                last_user = next((m["content"] for m in reversed(body.messages) if m.get("role") == "user"), "")
                reply = service.mock_chat_reply(str(last_user))
                for i in range(0, len(reply), 8):
                    yield _sse({"delta": reply[i : i + 8]})
                yield "data: [DONE]\n\n"
                return

            cfg = load_ai_config(db)
            has_mcp = any(s.get("enabled", True) for s in (cfg.mcp_servers or []))
            use_agent = (bool(cfg.db_tool_enabled) or has_mcp) and not body.no_tools

            if use_agent:
                # 工具调用模式：数据库查询插件 + MCP
                try:
                    async for ev in run_agent_stream(body.messages, db):
                        yield _sse(ev)
                    yield "data: [DONE]\n\n"
                except RuntimeError as exc:
                    yield _sse({"error": str(exc)})
                    yield "data: [DONE]\n\n"
                return

            # 普通流式对话（带系统提示词，无工具）
            msgs = list(body.messages)
            if not any((m.get("role") or "") == "system" for m in msgs):
                msgs = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}] + msgs
            try:
                async for ev in _plain_events(msgs, db):
                    yield _sse(ev)
                yield "data: [DONE]\n\n"
            except RuntimeError as exc:
                yield _sse({"error": str(exc)})
                yield "data: [DONE]\n\n"
        finally:
            db.close()

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _plain_events(msgs: list[dict], db: Session):
    """把同步流式生成器适配为事件字典。"""
    import asyncio

    agen = client.chat_stream(msgs, db=db)
    while True:
        delta = await asyncio.to_thread(next, agen, None)
        if delta is None:
            return
        yield {"delta": delta}
