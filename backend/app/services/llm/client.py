"""OpenAI 兼容 Chat Completions 客户端（非流式 + 流式）。兼容 OpenAI / DeepSeek / 通义 / Kimi / 文心 v2 等。"""
from __future__ import annotations

import json

import httpx

from ...config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE
from ...database import SessionLocal
from ...models import LLMSetting
from ...utils.crypto import decrypt
from ..perm import llm_user_id


def _row_to_dict(row: LLMSetting) -> dict | None:
    key = decrypt(row.api_key_enc)
    if not (row.base_url and key):
        return None
    return {
        "provider": row.provider,
        "base_url": row.base_url,
        "api_key": key,
        "model": row.model,
        "temperature": row.temperature,
    }


def load_settings(db=None) -> dict | None:
    """读取 LLM 配置：当前用户的个人配置优先，其次系统默认（设置页/.env）；未配置返回 None。"""
    own = db is None
    if own:
        db = SessionLocal()
    try:
        uid = llm_user_id.get()
        if uid:
            personal = db.query(LLMSetting).filter_by(user_id=uid).first()
            if personal:
                s = _row_to_dict(personal)
                if s:
                    return s
        row = db.query(LLMSetting).filter_by(user_id=None).first()
        if row:
            s = _row_to_dict(row)
            if s:
                return s
        if not row and LLM_BASE_URL and LLM_API_KEY:
            return {
                "provider": ".env",
                "base_url": LLM_BASE_URL,
                "api_key": LLM_API_KEY,
                "model": LLM_MODEL,
                "temperature": LLM_TEMPERATURE,
            }
        return None
    finally:
        if own:
            db.close()


def is_mock(db=None) -> bool:
    return load_settings(db) is None


def _payload(s: dict, messages: list, json_mode: bool) -> dict:
    payload = {
        "model": s["model"],
        "messages": messages,
        "temperature": s.get("temperature", 0.3),
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    return payload


def _friendly_http_error(status: int, body: str) -> str:
    hint = {
        401: "API Key 无效或未授权，请在「系统设置」检查 API Key",
        403: "API Key 无权限或余额/额度不足",
        404: "接口路径不存在，请检查 Base URL（通常需以 /v1 结尾）",
        429: "请求过于频繁或配额不足，请稍后重试",
        500: "大模型服务端内部错误，请稍后重试",
        502: "大模型服务网关错误（中转服务异常）",
        503: "大模型服务暂不可用",
    }
    short = body[:200]
    return f"大模型接口错误（HTTP {status}）：{hint.get(status, '服务返回异常')}\n返回内容：{short}"


class ToolsNotSupportedError(RuntimeError):
    """当前模型/服务不支持 function calling。"""


async def achat_with_tools(messages: list, tools: list, db=None, timeout: int = 120) -> dict:
    """非流式带工具对话（async），返回完整响应 JSON。

    网关类错误（502/503/504）自动重试一次；
    服务端明确报不支持 tools 时抛 ToolsNotSupportedError，其余错误抛 RuntimeError。"""
    s = load_settings(db)
    if not s:
        raise RuntimeError("未配置大模型服务")
    url = s["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {s['api_key']}", "Content-Type": "application/json"}
    payload = _payload(s, messages, False)
    payload["tools"] = tools
    payload["tool_choice"] = "auto"

    import time

    attempts = 2
    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                body = resp.text
                if resp.status_code in (400, 404, 422) and ("tool" in body.lower() or "function" in body.lower()):
                    raise ToolsNotSupportedError(_friendly_http_error(resp.status_code, body))
                raise _HttpErr(resp.status_code, body)
            try:
                return resp.json()
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"大模型返回格式异常：{exc}") from exc
        except _HttpErr as exc:
            if exc.status in (502, 503, 504) and attempt + 1 < attempts:
                await asyncio.sleep(1.5)
                continue
            raise RuntimeError(_friendly_http_error(exc.status, exc.body)) from None
        except httpx.HTTPError as exc:
            if attempt + 1 < attempts:
                await asyncio.sleep(1.5)
                continue
            raise RuntimeError(f"无法连接大模型服务，请检查网络/代理与 Base URL（系统设置）：{exc}") from None


def chat(messages: list, json_mode: bool = False, db=None, timeout: int = 120) -> str:
    s = load_settings(db)
    if not s:
        raise RuntimeError("未配置大模型服务")
    url = s["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {s['api_key']}", "Content-Type": "application/json"}
    try:
        resp = httpx.post(url, json=_payload(s, messages, json_mode), headers=headers, timeout=timeout)
        if resp.status_code >= 400:
            raise RuntimeError(_friendly_http_error(resp.status_code, resp.text))
        data = resp.json()
        return data["choices"][0]["message"]["content"] or ""
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(_friendly_http_error(exc.response.status_code, exc.response.text)) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"无法连接大模型服务，请检查网络/代理与 Base URL（系统设置）：{exc}") from exc
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"大模型返回格式异常：{exc}") from exc


def _parse_sse_line(line: str) -> str | None:
    """解析一条 SSE data 行，返回内容增量；遇到错误对象抛 RuntimeError。"""
    if not line or not line.startswith("data:"):
        return None
    data = line[5:].strip()
    if not data or data == "[DONE]":
        return None
    try:
        chunk = json.loads(data)
    except json.JSONDecodeError:
        return None
    if isinstance(chunk, dict) and chunk.get("error"):
        err = chunk["error"]
        msg = err.get("message", "") if isinstance(err, dict) else str(err)
        raise RuntimeError(f"大模型返回错误：{msg}")
    return (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")


def _extract_content_from_response(body: str) -> str:
    """从非流式 JSON 响应中取 message.content。"""
    try:
        data = json.loads(body)
        return data["choices"][0]["message"]["content"] or ""
    except Exception:  # noqa: BLE001
        return ""


class _HttpErr(Exception):
    """携带状态码与响应体的接口错误。"""

    def __init__(self, status: int, body: str):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}")


def _stream_once(url: str, headers: dict, payload: dict, timeout: int):
    """单次流式请求，yield 增量内容。"""
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code >= 400:
                body = resp.read().decode("utf-8", errors="replace")
                raise _HttpErr(resp.status_code, body)
            ctype = resp.headers.get("content-type", "").lower()
            if "text/event-stream" in ctype:
                for line in resp.iter_lines():
                    delta = _parse_sse_line(line)
                    if delta:
                        yield delta
            else:
                # 服务端可能不支持流式：读取完整响应，尽量提取内容
                body = resp.read().decode("utf-8", errors="replace")
                content = _extract_content_from_response(body)
                if content:
                    yield content
                else:
                    for line in body.splitlines():
                        delta = _parse_sse_line(line)
                        if delta:
                            yield delta


def chat_stream(messages: list, db=None, timeout: int = 180):
    """流式输出，逐段 yield 文本增量。

    兼容三类服务端行为：标准 SSE / 忽略 stream 参数返回 JSON / 未设置 content-type 的 SSE。
    网关类错误（502/503/504）自动重试一次，规避中转服务偶发抖动。
    """
    s = load_settings(db)
    if not s:
        raise RuntimeError("未配置大模型服务")
    url = s["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {s['api_key']}", "Content-Type": "application/json"}
    payload = _payload(s, messages, False)
    payload["stream"] = True  # 关键：显式请求流式输出

    import time

    attempts = 2
    for attempt in range(attempts):
        try:
            yield from _stream_once(url, headers, payload, timeout)
            return
        except _HttpErr as exc:
            if exc.status in (502, 503, 504) and attempt + 1 < attempts:
                time.sleep(1.5)
                continue
            raise RuntimeError(_friendly_http_error(exc.status, exc.body)) from None
        except httpx.HTTPError as exc:
            if attempt + 1 < attempts:
                time.sleep(1.5)
                continue
            raise RuntimeError(f"无法连接大模型服务，请检查网络/代理与 Base URL（系统设置）：{exc}") from None
