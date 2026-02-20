"""聊天、搜索和消息 API 路由。"""

import uuid

from fastapi import APIRouter, Query
from pydantic import BaseModel

from ..services import rag_service
from ..storage.database import (
    insert_chat_message,
    get_chat_messages,
    get_db,
)

router = APIRouter()


# ---- 请求模型 ----


class ChatRequest(BaseModel):
    query: str
    file_ids: list[str] | None = None
    api_key: str = ""
    base_url: str = ""
    model: str = ""


class SearchRequest(BaseModel):
    query: str
    top_k: int = 10
    api_key: str = ""
    base_url: str = ""
    model: str = ""


class MessageRequest(BaseModel):
    id: str = ""
    role: str = "user"
    content: str = ""
    related_file_ids: list[str] | None = None


# ---- RAG 端点 ----


@router.post("/chat")
async def chat(req: ChatRequest):
    result = await rag_service.chat(
        req.query,
        file_ids=req.file_ids,
        api_key=req.api_key,
        base_url=req.base_url,
        model=req.model,
    )
    return result


@router.post("/search")
async def search(req: SearchRequest):
    results = await rag_service.search(
        req.query,
        top_k=req.top_k,
        api_key=req.api_key,
        base_url=req.base_url,
        model=req.model,
    )
    return {"results": results}


# ---- 消息持久化端点 ----


@router.get("/messages")
async def list_messages(limit: int = Query(200, ge=1, le=1000)):
    """获取最近的聊天消息。"""
    return get_chat_messages(limit)


@router.post("/messages")
async def save_message(msg: MessageRequest):
    """保存一条聊天消息。"""
    msg_id = msg.id or str(uuid.uuid4())
    insert_chat_message(
        msg_id,
        msg.role,
        msg.content,
        msg.related_file_ids,
    )
    return {"status": "ok", "id": msg_id}


@router.delete("/messages")
async def clear_messages():
    """清空所有聊天消息。"""
    db = get_db()
    db.execute("DELETE FROM chat_messages")
    db.commit()
    return {"status": "cleared"}
