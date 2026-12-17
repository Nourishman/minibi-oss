"""轻量 MCP（Model Context Protocol）客户端：零依赖自研实现。

支持两种传输：
- stdio：本机命令启动的 MCP 服务器（换行分隔 JSON-RPC）
- http：Streamable HTTP 远程 MCP 服务器（JSON 或 SSE 响应）

设计说明：连接「即用即建即关」，不让长生命周期的传输上下文跨越流式响应的
yield 存活（规避 anyio 任务组跨任务退出问题）；不依赖 mcp SDK。
"""
from __future__ import annotations

import itertools
import json
import queue
import re
import shlex
import subprocess
import threading

import httpx

PROTOCOL_VERSION = "2025-03-26"
CLIENT_INFO = {"name": "MiniBI", "version": "1.0.0"}
_RPC_ID = itertools.count(1)


def _safe_tool_name(server: str, tool: str) -> str:
    """OpenAI 函数名只允许 [a-zA-Z0-9_-]，中文/点号等统一转换。"""
    raw = f"mcp_{server}_{tool}"
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", raw)[:60]
    return cleaned.strip("_") or "mcp_tool"


def _parse_env(text: str | None) -> dict[str, str] | None:
    env: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip()
    return env or None


def _parse_headers(text: str | None) -> dict[str, str] | None:
    headers: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, _, v = line.partition(":")
        headers[k.strip()] = v.strip()
    return headers or None


def _rpc_result_text(result: dict) -> str:
    """从 tools/call 的 result 中提取文本内容。"""
    parts = []
    for c in result.get("content") or []:
        if isinstance(c, dict) and c.get("type") == "text":
            parts.append(str(c.get("text") or ""))
    return ("\n".join(parts))[:8000] or "（工具无文本输出）"


class StdioMCP:
    """stdio 传输：子进程 + 换行分隔 JSON-RPC。"""

    def __init__(self, command: str, args: str | None = None, env: str | None = None, timeout: int = 30):
        import os

        cmd = shlex.split(command) + shlex.split(args or "")
        # 只继承运行命令需要的环境，避免将服务端凭据传给外部工具。
        inherited = ("PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "TEMP", "TMP", "LANG", "APPDATA", "LOCALAPPDATA")
        full_env = {key: os.environ[key] for key in inherited if key in os.environ}
        full_env.update(_parse_env(env) or {})
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            env=full_env,
        )
        self.timeout = timeout
        self._lines: queue.Queue = queue.Queue()
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self._ids = itertools.count(1)

    def _pump(self) -> None:
        for line in self.proc.stdout:
            self._lines.put(line.strip())

    def _request(self, method: str, params: dict | None = None) -> dict:
        rid = next(self._ids)
        req = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            req["params"] = params
        self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        waited = 0.0
        while waited < self.timeout:
            try:
                line = self._lines.get(timeout=0.5)
            except queue.Empty:
                waited += 0.5
                if self.proc.poll() is not None:
                    raise RuntimeError(f"MCP 服务器进程已退出（code={self.proc.returncode}）")
                continue
            waited = 0.0
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(f"MCP 错误：{msg['error'].get('message', msg['error'])}")
                return msg.get("result") or {}
        raise RuntimeError(f"MCP 请求超时（{self.timeout}s）：{method}")

    def _notify(self, method: str) -> None:
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def initialize(self) -> dict:
        res = self._request(
            "initialize",
            {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO},
        )
        self._notify("notifications/initialized")
        return res

    def list_tools(self) -> list[dict]:
        res = self._request("tools/list")
        return res.get("tools") or []

    def call_tool(self, name: str, arguments: dict) -> dict:
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        try:
            self.proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.proc.terminate()
        except Exception:  # noqa: BLE001
            pass


class HttpMCP:
    """Streamable HTTP 传输。"""

    def __init__(self, url: str, headers: str | None = None, timeout: int = 30):
        self.url = url
        self.headers = _parse_headers(headers) or {}
        self.timeout = timeout
        self.session_id = None
        self._ids = itertools.count(1)

    def _post(self, payload: dict) -> httpx.Response:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **self.headers,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        return httpx.post(self.url, json=payload, headers=headers, timeout=self.timeout)

    def _resp_result(self, resp: httpx.Response, rid: int) -> dict:
        ctype = resp.headers.get("content-type", "").lower()
        body = resp.text
        if "text/event-stream" in ctype:
            result = None
            for line in body.splitlines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data:
                    continue
                try:
                    msg = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if msg.get("id") == rid:
                    if "error" in msg:
                        raise RuntimeError(f"MCP 错误：{msg['error'].get('message', msg['error'])}")
                    result = msg.get("result") or {}
            if result is None:
                raise RuntimeError("MCP 响应中未找到结果")
            return result
        msg = json.loads(body)
        if "error" in msg:
            raise RuntimeError(f"MCP 错误：{msg['error'].get('message', msg['error'])}")
        return msg.get("result") or {}

    def initialize(self) -> dict:
        res = self._post({
            "jsonrpc": "2.0",
            "id": next(self._ids),
            "method": "initialize",
            "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO},
        })
        result = self._resp_result(res, 0)
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:  # noqa: BLE001  通知失败不致命
            pass
        return result

    def list_tools(self) -> list[dict]:
        rid = next(self._ids)
        resp = self._post({"jsonrpc": "2.0", "id": rid, "method": "tools/list"})
        return self._resp_result(resp, rid).get("tools") or []

    def call_tool(self, name: str, arguments: dict) -> dict:
        rid = next(self._ids)
        resp = self._post({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments or {}}})
        return self._resp_result(resp, rid)

    def close(self) -> None:
        pass


def _make_transport(s: dict):
    if s.get("transport") == "http":
        if not (s.get("url") or "").strip():
            raise ValueError("http 传输缺少 URL")
        return HttpMCP(s["url"], s.get("headers"))
    command = str(s.get("command") or "").strip()
    if not command:
        raise ValueError("stdio 传输缺少启动命令")
    return StdioMCP(command, s.get("args"), s.get("env"))


class MCPManager:
    """按配置管理 MCP 服务器：discover() 拉取工具清单，call() 调用指定工具。

    连接「即用即建即关」：每次操作独立建立/关闭传输，任何失败都被捕获记录，
    不会让异常或长生命周期上下文泄漏到流式响应的事件循环中。
    """

    def __init__(self, servers: list[dict]):
        self._servers = servers or []
        self.tools: list[dict] = []  # OpenAI function 格式
        self._callers: dict[str, dict] = {}  # openai_name -> {server, tool}
        self.conn_errors: list[str] = []

    def _discover_one(self, s: dict, name: str) -> list[str]:
        client = _make_transport(s)
        try:
            client.initialize()
            tools_out = []
            for t in client.list_tools():
                oa_name = _safe_tool_name(name, t.get("name", ""))
                if oa_name in self._callers:
                    continue
                self.tools.append({
                    "type": "function",
                    "function": {
                        "name": oa_name,
                        "description": f"{(t.get('description') or '').strip()[:280]}（MCP 工具，来自服务器 {name}）",
                        "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                    },
                })
                self._callers[oa_name] = {"server": s, "tool": t.get("name", "")}
                tools_out.append(oa_name)
            return tools_out
        finally:
            client.close()

    def _call_one(self, s: dict, orig_name: str, arguments: dict) -> str:
        client = _make_transport(s)
        try:
            client.initialize()
            return _rpc_result_text(client.call_tool(orig_name, arguments or {}))
        finally:
            client.close()

    async def discover(self) -> None:
        import asyncio

        self.tools = []
        self._callers = {}
        self.conn_errors = []
        for s in self._servers:
            if not s.get("enabled", True):
                continue
            name = str(s.get("name") or f"mcp{len(self.tools)}")
            try:
                await asyncio.to_thread(self._discover_one, s, name)
            except Exception as exc:  # noqa: BLE001  单个服务器失败不影响其余
                self.conn_errors.append(f"{name}: {exc}")

    async def call(self, openai_name: str, arguments: dict) -> str:
        import asyncio

        entry = self._callers.get(openai_name)
        if not entry:
            return json.dumps({"ok": False, "error": f"未知的 MCP 工具 {openai_name}"}, ensure_ascii=False)
        s, orig_name = entry["server"], entry["tool"]
        return await asyncio.to_thread(self._call_one, s, orig_name, arguments)
