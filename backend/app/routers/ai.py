"""AI 工具配置：数据库查询插件 + MCP 服务器管理。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AIConfigIn, MCPServerIn
from ..services.llm.db_tools import load_ai_config
from ..services.llm.mcp_client import MCPManager

router = APIRouter(prefix="/ai", tags=["ai"])


def _serialize(cfg) -> dict:
    return {
        "db_tool_enabled": bool(cfg.db_tool_enabled),
        "db_tool_datasources": cfg.db_tool_datasources or [],
        "max_tool_rounds": cfg.max_tool_rounds or 6,
        "mcp_servers": cfg.mcp_servers or [],
    }


@router.get("/config")
def get_config(db: Session = Depends(get_db)):
    return _serialize(load_ai_config(db))


@router.put("/config")
def save_config(body: AIConfigIn, db: Session = Depends(get_db)):
    cfg = load_ai_config(db)
    cfg.db_tool_enabled = body.db_tool_enabled
    cfg.db_tool_datasources = body.db_tool_datasources or None
    cfg.max_tool_rounds = max(1, min(int(body.max_tool_rounds), 12))
    cfg.mcp_servers = [s.model_dump() for s in body.mcp_servers]
    db.commit()
    db.refresh(cfg)
    return _serialize(cfg)


@router.post("/mcp/test")
async def test_mcp(server: MCPServerIn):
    """连接指定 MCP 服务器，返回其工具清单（不保存配置）。"""
    if server.transport == "http" and not (server.url or "").strip():
        raise HTTPException(400, "http 传输需要填写 MCP 服务地址")
    if server.transport == "stdio" and not (server.command or "").strip():
        raise HTTPException(400, "stdio 传输需要填写启动命令")
    m = MCPManager([server.model_dump()])
    await m.discover()
    tools = [
        {"name": t["function"]["name"], "description": t["function"]["description"][:120]}
        for t in m.tools
    ]
    return {"ok": len(tools) > 0, "tools": tools, "errors": m.conn_errors}
