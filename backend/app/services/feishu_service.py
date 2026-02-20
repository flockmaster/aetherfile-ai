"""飞书机器人核心逻辑 — 长连接模式，消息处理、文件下载、回复发送。"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
from typing import Any

import lark_oapi as lark
from lark_oapi.api.im.v1 import (
    CreateMessageRequest,
    CreateMessageRequestBody,
    GetMessageResourceRequest,
    P2ImMessageReceiveV1,
    ReplyMessageRequest,
    ReplyMessageRequestBody,
)

from ..config import get_feishu_config, get_gemini_config, is_feishu_configured, FEISHU_FILE_SIZE_LIMIT
from ..services import file_service, rag_service

logger = logging.getLogger("feishu")

# ---- 单例 Client + 长连接状态 ----

_client: lark.Client | None = None
_ws_client: lark.ws.Client | None = None
_ws_connected: bool = False
_main_loop: asyncio.AbstractEventLoop | None = None

# 消息去重缓存: event_id -> timestamp
_processed_events: dict[str, float] = {}
_EVENT_DEDUP_TTL = 300  # 5 min


def _get_client() -> lark.Client:
    """获取或创建单例 lark REST Client（用于发消息、下载文件等）。"""
    global _client
    if _client is None:
        cfg = get_feishu_config()
        _client = (
            lark.Client.builder()
            .app_id(cfg["app_id"])
            .app_secret(cfg["app_secret"])
            .log_level(lark.LogLevel.INFO)
            .build()
        )
    return _client


def get_ws_status() -> dict:
    """获取长连接状态。"""
    return {
        "configured": is_feishu_configured(),
        "connected": _ws_connected,
        "status": "connected" if _ws_connected else (
            "ready" if is_feishu_configured() else "not_configured"
        ),
    }


# ---- 长连接启动 ----


def start_ws_client(loop: asyncio.AbstractEventLoop) -> None:
    """在后台线程中启动飞书长连接 WebSocket 客户端。

    Args:
        loop: 主 asyncio 事件循环，用于从 WS 线程调度异步任务。
    """
    global _main_loop
    _main_loop = loop

    if not is_feishu_configured():
        logger.info("飞书未配置，跳过长连接启动")
        return

    cfg = get_feishu_config()

    # 构建事件处理器
    event_handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(_on_message_receive)
        .build()
    )

    global _ws_client
    _ws_client = lark.ws.Client(
        app_id=cfg["app_id"],
        app_secret=cfg["app_secret"],
        event_handler=event_handler,
        log_level=lark.LogLevel.INFO,
        auto_reconnect=True,
    )

    def _run_ws():
        global _ws_connected
        # The lark SDK captures asyncio.get_event_loop() at module-level
        # import time (lark_oapi/ws/client.py line 26), which is uvicorn's
        # uvloop — already running. We must replace that module-level `loop`
        # with a fresh one for this thread.
        import lark_oapi.ws.client as _ws_module
        new_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(new_loop)
        _ws_module.loop = new_loop
        try:
            logger.info("飞书长连接启动中...")
            _ws_connected = True
            _ws_client.start()  # 阻塞调用
        except Exception:
            logger.exception("飞书长连接异常退出")
        finally:
            _ws_connected = False
            new_loop.close()

    thread = threading.Thread(target=_run_ws, name="feishu-ws", daemon=True)
    thread.start()
    logger.info("飞书长连接后台线程已启动")


# ---- 消息去重 ----


def _is_duplicate(event_id: str) -> bool:
    """检查并记录 event_id，防止重复处理。"""
    now = time.time()
    stale = [k for k, v in _processed_events.items() if now - v > _EVENT_DEDUP_TTL]
    for k in stale:
        del _processed_events[k]

    if event_id in _processed_events:
        return True
    _processed_events[event_id] = now
    return False


# ---- 事件入口 ----


def _on_message_receive(data: P2ImMessageReceiveV1) -> None:
    """SDK 注册的同步回调 — 从 WS 线程调用，将异步任务调度到主事件循环。"""
    try:
        header = data.header
        event = data.event

        if header and header.event_id and _is_duplicate(header.event_id):
            logger.info("重复事件 %s，跳过", header.event_id)
            return

        if _main_loop is None:
            logger.error("主事件循环未设置，无法处理消息")
            return

        # 从 WS 线程安全地调度到主 asyncio 事件循环
        asyncio.run_coroutine_threadsafe(_handle_message_async(event), _main_loop)

    except Exception:
        logger.exception("_on_message_receive 出错")


async def _handle_message_async(event: Any) -> None:
    """异步消息处理器 — 分发到具体的消息类型 handler。"""
    try:
        message = event.message
        msg_type = message.message_type
        chat_type = message.chat_type  # "p2p" or "group"
        message_id = message.message_id

        if msg_type == "text":
            await _handle_text_message(message, chat_type)
        elif msg_type == "file":
            await _handle_file_message(message, chat_type)
        elif msg_type == "post":
            await _handle_post_message(message, chat_type)
        else:
            await _reply_text(
                message_id,
                f"暂不支持此消息类型 ({msg_type})，请发送文字提问或文件。",
            )

    except Exception:
        logger.exception("处理飞书消息时出错")
        try:
            await _reply_text(event.message.message_id, "处理消息时出错，请稍后重试。")
        except Exception:
            pass


# ---- 文本消息处理（RAG 问答）----


def _clean_mention_tags(text: str) -> str:
    """移除群聊消息中的 @mention 标记，如 @_user_1。"""
    return re.sub(r"@_user_\d+\s*", "", text).strip()


async def _handle_text_message(message: Any, chat_type: str) -> None:
    """文本问题 → RAG pipeline → 回复答案。"""
    content_json = json.loads(message.content)
    raw_text = content_json.get("text", "")

    query = _clean_mention_tags(raw_text) if chat_type == "group" else raw_text.strip()

    if not query:
        await _reply_text(message.message_id, "请输入您的问题。")
        return

    await _reply_text(message.message_id, "正在检索知识库，请稍候...")

    gemini_cfg = get_gemini_config()
    result = await rag_service.chat(
        query,
        api_key=gemini_cfg["api_key"],
        base_url=gemini_cfg["base_url"],
        model=gemini_cfg["model"],
    )

    answer = result.get("answer", "无法生成回复。")
    sources = result.get("sources", [])

    reply_parts = [answer]
    if sources:
        files = file_service.list_files()
        file_map = {f["id"]: f["name"] for f in files}
        source_names = [file_map.get(sid, sid) for sid in sources[:5]]
        reply_parts.append("\n\n---\n引用文件: " + ", ".join(source_names))

    await _reply_text(message.message_id, "\n".join(reply_parts))


# ---- 富文本消息处理 ----


async def _handle_post_message(message: Any, chat_type: str) -> None:
    """从富文本 post 中提取纯文本，复用 text handler。"""
    content_json = json.loads(message.content)
    title = content_json.get("title", "")
    paragraphs = content_json.get("content", [])

    text_parts = [title] if title else []
    for line in paragraphs:
        for element in line:
            if element.get("tag") == "text":
                text_parts.append(element.get("text", ""))

    combined = " ".join(text_parts).strip()
    if chat_type == "group":
        combined = _clean_mention_tags(combined)

    if not combined:
        await _reply_text(message.message_id, "请输入您的问题。")
        return

    message.content = json.dumps({"text": combined})
    await _handle_text_message(message, chat_type)


# ---- 文件消息处理 ----


async def _handle_file_message(message: Any, chat_type: str) -> None:
    """下载飞书文件 → 调用 file_service 入库 → 回复结果。"""
    content_json = json.loads(message.content)
    file_key = content_json.get("file_key", "")
    file_name = content_json.get("file_name", "uploaded_file")

    if not file_key:
        await _reply_text(message.message_id, "无法获取文件信息。")
        return

    await _reply_text(message.message_id, f"正在下载并解析文件 [{file_name}]...")

    try:
        file_bytes = await _download_message_file(message.message_id, file_key)
    except Exception as e:
        logger.exception("下载飞书文件失败")
        await _reply_text(message.message_id, f"下载文件失败: {e}")
        return

    if not file_bytes:
        await _reply_text(message.message_id, "文件下载为空。")
        return

    if len(file_bytes) > FEISHU_FILE_SIZE_LIMIT:
        size_mb = len(file_bytes) / 1024 / 1024
        limit_mb = FEISHU_FILE_SIZE_LIMIT / 1024 / 1024
        await _reply_text(
            message.message_id,
            f"文件过大 ({size_mb:.1f} MB)，当前限制 {limit_mb:.0f} MB。",
        )
        return

    mime_type = _guess_mime_type(file_name)

    gemini_cfg = get_gemini_config()
    try:
        result = await file_service.upload_file(
            file_bytes,
            file_name,
            mime_type,
            api_key=gemini_cfg["api_key"],
            base_url=gemini_cfg["base_url"],
            model=gemini_cfg["model"],
        )
    except Exception as e:
        logger.exception("文件入库失败")
        await _reply_text(message.message_id, f"文件入库失败: {e}")
        return

    if result.get("status") == "empty":
        await _reply_text(
            message.message_id,
            f"文件 [{file_name}] 已接收，但内容为空或无法解析。",
        )
    else:
        chunk_count = result.get("chunk_count", 0)
        category = result.get("category", "")
        summary = result.get("summary", "")
        reply = (
            f"文件 [{file_name}] 已成功入库!\n\n"
            f"分块数: {chunk_count}\n"
            f"分类: {category}\n"
            f"摘要: {summary}\n\n"
            "现在可以针对这份文件提问了。"
        )
        await _reply_text(message.message_id, reply)


# ---- 飞书 API 封装 ----


async def _download_message_file(message_id: str, file_key: str) -> bytes:
    """从飞书消息中下载文件资源。"""
    client = _get_client()
    request = (
        GetMessageResourceRequest.builder()
        .message_id(message_id)
        .file_key(file_key)
        .type("file")
        .build()
    )

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None, client.im.v1.message_resource.get, request
    )

    if not response.success():
        raise RuntimeError(
            f"飞书文件下载失败: code={response.code}, msg={response.msg}"
        )

    return response.file.read()


async def _reply_text(message_id: str, text: str) -> None:
    """回复飞书消息（文本）。"""
    client = _get_client()

    if len(text) > 4000:
        text = text[:3950] + "\n\n...(内容已截断)"

    request = (
        ReplyMessageRequest.builder()
        .message_id(message_id)
        .request_body(
            ReplyMessageRequestBody.builder()
            .msg_type("text")
            .content(json.dumps({"text": text}))
            .build()
        )
        .build()
    )

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, client.im.v1.message.reply, request)

    if not response.success():
        logger.error(
            "回复消息失败 %s: code=%s, msg=%s",
            message_id,
            response.code,
            response.msg,
        )


async def send_message(open_id: str, text: str) -> None:
    """主动发送消息给用户（按 open_id），供未来主动推送使用。"""
    client = _get_client()

    request = (
        CreateMessageRequest.builder()
        .receive_id_type("open_id")
        .request_body(
            CreateMessageRequestBody.builder()
            .receive_id(open_id)
            .msg_type("text")
            .content(json.dumps({"text": text}))
            .build()
        )
        .build()
    )

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, client.im.v1.message.create, request)

    if not response.success():
        logger.error(
            "发送消息失败: code=%s, msg=%s", response.code, response.msg
        )


# ---- 工具函数 ----


def _guess_mime_type(filename: str) -> str:
    """根据文件扩展名推断 MIME 类型。"""
    lower = filename.lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".csv": "text/csv",
        ".json": "application/json",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    for ext, mime in mime_map.items():
        if lower.endswith(ext):
            return mime
    return "application/octet-stream"
