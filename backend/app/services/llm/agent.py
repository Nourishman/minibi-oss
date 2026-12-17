"""AI 工具调用循环（async）：把数据库查询插件与 MCP 工具接入对话。

事件协议（yield dict，由路由转 SSE）：
- {"delta": str}                       回答文本增量
- {"tool": {name, args, result}}       一次工具调用（前端渲染为步骤卡片）
- {"notice": str}                      降级/提示信息
- {"error": str}                       错误
"""
from __future__ import annotations

import asyncio
import json

import httpx

from .client import ToolsNotSupportedError, achat_with_tools, chat_stream, load_settings
from .db_tools import (
    DB_TOOLS,
    DATASET_TOOLS,
    build_examples_block,
    find_similar_examples,
    load_ai_config,
    run_db_tool,
)
from .mcp_client import MCPManager
from .prompts import CHAT_SYSTEM_PROMPT

TOOLS_SYSTEM_ADDON = """

你当前可以使用工具（function calling）查询用户已连接的数据库：
- 回答数据类问题前：先用 list_datasources 确认可用数据源 → list_tables 了解有哪些表 → describe_table 看字段与样例 → run_query 执行只读 SELECT。
- 用户还预配置了「数据集」（已封装查询口径与参数的查询）：list_datasets 查看 → query_dataset 直接执行。
  回答用户预设指标类问题时**优先用数据集**；数据集参数默认值自动生效，用户提到时间范围等条件时用 params 覆盖。
- SQL 仅允许只读查询；结果最多 50 行，数据量大时请做聚合，或建议用户在报表里进一步分析。
- 当 run_query 或 query_dataset 返回了适合可视化的数据（分组汇总 / 时间序列 / 占比）时，你**必须**调用 render_chart 工具把图表展示给用户（用户明确要求画图时尤其如此）。
- 也可以使用标注了「MCP 工具」的外部工具，按其描述与参数调用。
- 拿到查询结果后，用中文给出结论与简要数字，不要原样罗列全部行。
- **展示数据的格式要求**：用户要求「表格 / 列表 / 明细 / 生成表格」或结果不超过 20 行时，必须整理成 Markdown 表格（| 表头 | … | 语法，每行一条）输出；超过 20 行时展示前 10 行并说明总行数与已截断。严禁把 JSON、竖线拼接文本原样粘进回答。"""


def _is_number(v) -> bool:
    if isinstance(v, bool) or v is None or v == "":
        return False
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _auto_chart(last_query: dict | None) -> dict | None:
    """确定性兜底：模型没主动出图时，根据最近查询结果自动生成图表配置。"""
    if not last_query:
        return None
    cols = last_query.get("columns") or []
    rows = last_query.get("rows") or []
    if len(cols) < 2 or not (2 <= len(rows) <= 50):
        return None
    numeric = [c for c in cols if all(_is_number(r.get(c)) for r in rows)]
    labels = [c for c in cols if c not in numeric]
    if not numeric or not labels:
        return None
    x = labels[0]
    label_text = (x + "".join(str(r.get(x)) for r in rows[:5])).lower()
    time_like = any(k in label_text for k in ("date", "month", "year", "quarter", "time", "日期", "月", "年", "季度", "时间"))
    y = numeric[:2]
    return {
        "type": "line" if time_like else "bar",
        "title": "、".join(y) + ("趋势" if time_like else "对比"),
        "x": x,
        "y": y,
        "columns": cols,
        "rows": rows[:50],
        "sql": last_query.get("sql", ""),
        "datasource": last_query.get("datasource", ""),
        "ds_id": last_query.get("ds_id"),
    }


async def _plain_stream(user_messages: list[dict], db) :
    """普通（无工具）流式对话，在线程池里驱动同步生成器。"""
    agen = chat_stream(list(user_messages), db=db)
    while True:
        delta = await asyncio.to_thread(next, agen, None)
        if delta is None:
            return
        yield {"delta": delta}


async def run_agent_stream(user_messages: list[dict], db):
    cfg = load_ai_config(db)
    llm = load_settings(db)  # noqa: F841  预留：模型级参数
    max_rounds = max(1, min(int(cfg.max_tool_rounds or 6), 12))

    tools: list[dict] = []
    mcp = MCPManager(cfg.mcp_servers or [])
    if cfg.db_tool_enabled:
        tools += DB_TOOLS
        tools += DATASET_TOOLS
    await mcp.discover()
    tools += mcp.tools
    for err in mcp.conn_errors:
        yield {"notice": f"MCP 服务器连接失败（{err}），其工具不可用"}

    if not tools:
        yield {"notice": "未启用任何工具（数据库查询插件与 MCP 均未开启），按普通对话回答。"}
        async for ev in _plain_stream(user_messages, db):
            yield ev
        return

    system = CHAT_SYSTEM_PROMPT + TOOLS_SYSTEM_ADDON
    last_user = next(
        (str(m.get("content")) for m in reversed(user_messages) if (m.get("role") or "") == "user"), ""
    )
    system += build_examples_block(find_similar_examples(db, last_user))
    messages = [{"role": "system", "content": system}] + list(user_messages)

    last_query = None  # 最近一次 run_query 的 {columns, rows, sql, datasource, ds_id}
    yielded_chart = False  # 本轮对话是否已产出图表

    for _round in range(max_rounds):
        try:
            resp = await achat_with_tools(messages, tools, db, timeout=150)
        except ToolsNotSupportedError as exc:
            yield {"notice": f"当前模型/服务不支持工具调用，已回退普通对话。（{exc}）"}
            async for ev in _plain_stream(user_messages, db):
                yield ev
            return
        except httpx.HTTPError as exc:
            yield {"error": f"调用大模型失败：{exc}"}
            return

        msg = (resp.get("choices") or [{}])[0].get("message", {}) or {}
        tool_calls = msg.get("tool_calls")
        content = msg.get("content") or ""
        # 中转服务偶发返回空内容：自动重试（最多 2 次），并告知用户
        if not tool_calls and not content.strip() and _round < 2:
            yield {"notice": f"模型返回为空，自动重试中（{_round + 1}/2）…"}
            continue
        if not tool_calls:
            # 确定性兜底：模型没调 render_chart 但结果可图表化时，自动出图
            if last_query and not yielded_chart:
                auto = _auto_chart(last_query)
                if auto:
                    yield {"chart": auto}
            for i in range(0, len(content), 24):
                yield {"delta": content[i : i + 24]}
                await asyncio.sleep(0.02)
            return

        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {}) or {}
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}

            meta = None
            if name == "render_chart":
                # 客户端伪工具：把最近一次 run_query 的结果渲染成图表（数据随事件推给前端）
                if not last_query:
                    result = "错误：还没有可绘图的结果，请先执行 run_query 完成查询。"
                else:
                    cols = last_query["columns"]
                    x_field = str(args.get("x_field") or "")
                    y_fields = [str(y) for y in (args.get("y_fields") or []) if y]
                    missing = [f for f in ([x_field] + y_fields) if f and f not in cols]
                    if not x_field or not y_fields:
                        result = f"错误：需要提供 x_field 与 y_fields。可用列：{cols}"
                    elif missing:
                        result = f"错误：列 {missing} 不在最近查询结果中，可用列：{cols}，请修正后重试。"
                    else:
                        yielded_chart = True
                        yield {
                            "chart": {
                                "type": args.get("type", "bar"),
                                "title": str(args.get("title") or ""),
                                "x": x_field,
                                "y": y_fields,
                                "columns": cols,
                                "rows": last_query["rows"][:50],
                                "sql": last_query["sql"],
                                "datasource": last_query["datasource"],
                                "ds_id": last_query["ds_id"],
                            }
                        }
                        result = "图表已渲染给用户。"

            elif name.startswith("mcp_"):
                result = await mcp.call(name, args)
            else:
                try:
                    out = await asyncio.wait_for(asyncio.to_thread(run_db_tool, db, name, args, cfg), timeout=90)
                except asyncio.TimeoutError:
                    result = "错误：查询执行超时（90 秒）。请缩小查询时间范围、增加过滤条件后重试。"
                else:
                    result = out["text"]
                    meta = out.get("meta")
                    if meta:
                        last_query = meta

            tool_ev = {"name": name, "args": args, "result": result[:600]}
            if isinstance(meta, dict) and meta.get("columns") and meta.get("rows") is not None:
                # 查询类工具：前端把结果渲染成迷你表格，而非原始 JSON
                tool_ev["table"] = {"columns": meta["columns"], "rows": [dict(r) for r in (meta["rows"] or [])[:10]]}
            yield {"tool": tool_ev}
            messages.append({"role": "tool", "tool_call_id": tc.get("id"), "content": result})

    yield {"notice": f"已达工具调用轮次上限（{max_rounds} 轮），请缩小问题范围后重试。"}
