from contextlib import asynccontextmanager
import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.files import router as files_router
from .api.chat import router as chat_router
from .api.feishu import router as feishu_router
from .storage.database import init_db
from .services.feishu_service import start_ws_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # 启动飞书长连接（后台线程，需要主事件循环引用）
    start_ws_client(asyncio.get_event_loop())
    yield


app = FastAPI(title="AetherFile Backend", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(files_router)
app.include_router(chat_router)
app.include_router(feishu_router)
