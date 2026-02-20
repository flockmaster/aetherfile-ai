"""飞书机器人状态路由。"""

from fastapi import APIRouter

from ..services.feishu_service import get_ws_status

router = APIRouter(prefix="/feishu", tags=["feishu"])


@router.get("/status")
async def feishu_status():
    """检查飞书机器人长连接状态。"""
    return get_ws_status()
