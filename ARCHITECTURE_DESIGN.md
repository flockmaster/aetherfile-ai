# AetherFile 架构设计

> 从纯前端架构迁移到前后端分离架构，前端保留 React + Vite UI，后端采用 Python (FastAPI)，统一承载文件解析、RAG 知识库、飞书机器人集成。

---

## 1. 架构演进

### 1.1 当前架构（纯前端）

```
┌───────────────────────────────────────────────────────────┐
│                  Browser (React + TypeScript)              │
│                                                           │
│  fileParser.ts ──→ textChunker.ts ──→ geminiService.ts   │
│  (PDF/DOCX解析)     (分块+树形)        (Embed + Chat)     │
│                                            │              │
│  storageService.ts ◄───────────────────────┘              │
└───────────────────┬────────────────────────┼──────────────┘
                    │                        │ Gemini API (直连)
           ┌────────▼─────────┐    ┌─────────▼──────────┐
           │  Node.js Storage │    │  Google Gemini API  │
           │  (:8787)         │    │  (LLM + Embedding)  │
           └──────────────────┘    └────────────────────┘
```

**痛点：**
- 所有逻辑耦合在浏览器端，无法被飞书机器人等外部系统复用
- API Key 暴露在前端
- PDF OCR 依赖 Canvas 渲染 + Gemini Vision，效率低
- 扩展新文件类型需修改前端代码，无法独立部署

### 1.2 目标架构（前后端分离）

```
╔══════════════════════════════════════════════════════════════════════╗
║                          CLIENT LAYER                               ║
║                                                                      ║
║   ┌─────────────────────────────┐     ┌──────────────────────────┐  ║
║   │     Web Browser (React)     │     │        飞书 App           │  ║
║   │                             │     │                          │  ║
║   │   File Upload / Manager     │     │   发文件给机器人          │  ║
║   │   Chat / Q&A Interface      │     │   提问 → 得到 AI 回答    │  ║
║   │   Settings / Config         │     │   收到主动推送通知        │  ║
║   └──────────────┬──────────────┘     └────────────┬─────────────┘  ║
╚══════════════════╪══════════════════════════════════╪════════════════╝
                   │ HTTP REST                        │ 飞书开放平台
                   │ (JSON + multipart)               │ Event Webhook
╔══════════════════▼══════════════════════════════════▼════════════════╗
║                  Python Backend — FastAPI (:8788)                    ║
║                                                                      ║
║  ┌────────────────────────────────────────────────────────────────┐  ║
║  │                         API 路由层                              │  ║
║  │                                                                │  ║
║  │  POST /upload       POST /chat        GET  /files              │  ║
║  │  POST /parse        POST /search      GET  /file/{id}         │  ║
║  │  GET  /health       DELETE /file/{id}                          │  ║
║  │  POST /feishu/webhook                                          │  ║
║  └───────────┬────────────────────────────┬───────────────────────┘  ║
║              │                            │                          ║
║  ┌───────────▼───────────┐   ┌────────────▼────────────────────┐   ║
║  │   飞书 Bot 模块        │   │          核心业务层              │   ║
║  │                       │   │                                  │   ║
║  │  ● 接收文件消息        │   │  ┌──────────────────────────┐  │   ║
║  │    → 解析 → 入库      │   │  │   文件解析模块             │  │   ║
║  │  ● 接收文字提问        │   │  │   (Pluggable Parsers)    │  │   ║
║  │    → RAG → 回复       │   │  │                          │  │   ║
║  │  ● 主动推送通知        │   │  │   BaseParser (ABC)       │  │   ║
║  │  ● 发送文件给用户      │   │  │    ├── PdfParser         │  │   ║
║  │                       │   │  │    ├── DocxParser        │  │   ║
║  └───────────────────────┘   │  │    ├── TextParser        │  │   ║
║                              │  │    └── [扩展点...]       │  │   ║
║                              │  └──────────────────────────┘  │   ║
║                              │                                  │   ║
║                              │  ┌──────────────────────────┐  │   ║
║                              │  │   RAG Pipeline            │  │   ║
║                              │  │                          │  │   ║
║                              │  │   文本分块 (Hierarchical) │  │   ║
║                              │  │        ↓                 │  │   ║
║                              │  │   向量嵌入 (Embedding)    │  │   ║
║                              │  │        ↓                 │  │   ║
║                              │  │   混合检索 (Vec + KW)    │  │   ║
║                              │  │        ↓                 │  │   ║
║                              │  │   LLM 生成回答           │  │   ║
║                              │  └──────────────────────────┘  │   ║
║                              └──────────────────────────────────┘   ║
╚═══════════════╤═══════════════════╤════════════════╤════════════════╝
                │                   │                │
       ┌────────▼────────┐  ┌──────▼────────┐  ┌────▼──────────┐
       │   SQLite DB     │  │  Gemini API   │  │ 飞书开放平台   │
       │                 │  │               │  │               │
       │  向量库          │  │  Flash (Chat) │  │  Bot 消息收发  │
       │  文件元数据      │  │  Embedding    │  │  文件上传下载  │
       │  Chunk 索引     │  │  Vision (OCR) │  │  Webhook 回调  │
       │  对话历史        │  │               │  │               │
       └─────────────────┘  └───────────────┘  └───────────────┘
```

---

## 2. 系统架构图 (Mermaid)

```mermaid
graph TD
    %% ========== 客户端层 ==========
    subgraph Clients ["客户端层"]
        direction LR
        Browser["Web 浏览器<br/>React + Vite + TypeScript"]
        FeishuApp["飞书 App<br/>Mobile / Desktop"]
    end

    %% ========== Python 后端 ==========
    subgraph Backend ["Python 后端 — FastAPI :8788"]
        direction TB

        API["API 路由层<br/>/upload /chat /search /parse<br/>/files /health /feishu/webhook"]

        subgraph CoreServices ["核心业务层"]
            direction LR
            FileService["文件管理服务"]
            RAGService["RAG 知识库服务"]
            FeishuService["飞书集成服务"]
        end

        subgraph Parsers ["文件解析模块 — 插件化"]
            direction TB
            BaseParser["BaseParser<br/>(ABC 抽象基类)<br/>can_handle() + parse()"]
            PdfParser["PdfParser<br/>pymupdf + OCR 回退"]
            DocxParser["DocxParser<br/>mammoth + markdownify"]
            TextParser["TextParser<br/>UTF-8 直读"]
            FutureParser["[扩展点]<br/>pptx / xlsx / epub ..."]

            PdfParser -.->|继承| BaseParser
            DocxParser -.->|继承| BaseParser
            TextParser -.->|继承| BaseParser
            FutureParser -.->|继承| BaseParser
        end

        subgraph RAG ["RAG Pipeline"]
            direction TB
            Chunker["文本分块<br/>Hierarchical Tree"]
            Embedder["向量嵌入<br/>Gemini Embedding"]
            Search["混合检索<br/>向量 + 关键词"]
            LLMChat["LLM 问答<br/>Gemini Flash"]
            Chunker --> Embedder --> Search --> LLMChat
        end
    end

    %% ========== 存储层 ==========
    subgraph Storage ["存储层"]
        direction LR
        SQLite[("SQLite<br/>向量 + 元数据 + 对话")]
        FileStore[("文件存储<br/>data/files/")]
    end

    %% ========== 外部服务 ==========
    subgraph External ["外部服务"]
        direction LR
        GeminiAPI["Google Gemini API<br/>Chat / Embed / Vision"]
        FeishuPlatform["飞书开放平台<br/>Bot Webhook + API"]
    end

    %% ========== 连线 ==========
    Browser <-->|"REST API"| API
    FeishuApp <-->|"消息/文件"| FeishuPlatform
    FeishuPlatform <-->|"Webhook 回调"| API

    API --> FileService
    API --> RAGService
    API --> FeishuService

    FileService -->|"调用解析器"| Parsers
    FileService -->|"存储文件"| FileStore
    Parsers -->|"解析结果"| RAGService

    RAGService -->|"存取向量/元数据"| SQLite
    RAGService -->|"Embed / Chat"| GeminiAPI

    FeishuService -->|"查询知识库"| RAGService
    FeishuService -->|"获取/发送文件"| FileService
    FeishuService -->|"回复消息"| FeishuPlatform
```

---

## 3. 核心模块设计

### 3.1 前端 (React + Vite + TypeScript)

迁移后前端变为**纯 UI 层**，不再直接调用 Gemini API 或执行文件解析。

| 职责 | 说明 |
|------|------|
| 文件上传 | 拖拽/选择文件 → `POST /upload` 发送到后端 |
| 文件管理 | 列表展示、删除 → `GET /files`, `DELETE /file/{id}` |
| Chat / Q&A | 对话界面 → `POST /chat` |
| 搜索 | 关键词/语义搜索 → `POST /search` |
| 设置 | 配置后端地址、API Key、飞书参数等 |

前端不再需要：`pdfjs-dist`, `mammoth`, 向量计算逻辑、Gemini API 直连。

### 3.2 后端 — 文件解析模块（插件化设计）

采用**策略模式 + 注册表**实现插件化，每种文件类型一个独立模块。

#### 抽象基类

```python
# backend/app/parsers/base.py
from abc import ABC, abstractmethod

class BaseParser(ABC):
    """所有文件解析器的抽象基类"""

    @classmethod
    @abstractmethod
    def can_handle(cls, filename: str, mime_type: str) -> bool:
        """判断是否能处理该文件类型"""
        ...

    @abstractmethod
    async def parse(
        self,
        file_bytes: bytes,
        filename: str,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
    ) -> str:
        """解析文件，返回 Markdown 格式文本"""
        ...
```

#### 解析器注册表

```python
# backend/app/parsers/__init__.py
from .pdf_parser import PdfParser
from .docx_parser import DocxParser
from .text_parser import TextParser

# 注册所有解析器，按优先级排列
PARSERS = [PdfParser, DocxParser, TextParser]

def get_parser(filename: str, mime_type: str) -> BaseParser:
    for cls in PARSERS:
        if cls.can_handle(filename, mime_type):
            return cls()
    return TextParser()  # 兜底：作为纯文本处理
```

#### 已实现的解析器

| 解析器 | 文件类型 | 技术方案 | 特殊能力 |
|--------|----------|----------|----------|
| `PdfParser` | `.pdf` | PyMuPDF (fitz) | TOC 结构化检测、页码偏移计算、扫描版 Gemini OCR 回退 |
| `DocxParser` | `.docx` | mammoth → HTML → markdownify | 保留标题层级结构 |
| `TextParser` | `.txt .md .json .csv` 等 | UTF-8 直读 | 兜底处理所有文本格式 |

#### 扩展方式

新增文件类型只需两步：
1. 创建 `backend/app/parsers/xxx_parser.py`，继承 `BaseParser`
2. 在 `__init__.py` 的 `PARSERS` 列表中注册

```python
# 示例：新增 PPTX 支持
# backend/app/parsers/pptx_parser.py
class PptxParser(BaseParser):
    @classmethod
    def can_handle(cls, filename, mime_type):
        return filename.lower().endswith('.pptx')

    async def parse(self, file_bytes, filename, **kwargs):
        # python-pptx 实现 ...
```

### 3.3 后端 — RAG Pipeline

从前端完整迁移到 Python 后端，实现 Web 和飞书共用同一套知识库。

```
输入文本 (Markdown)
    │
    ▼
┌─────────────────────────────────┐
│  文本分块 (Hierarchical Tree)    │
│  ● Markdown 标题感知分块         │
│  ● 树形父子结构保留上下文        │
│  ● 大段落滑动窗口切分            │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│  向量嵌入 (Gemini Embedding)     │
│  ● 批量 embed，超限分批处理      │
│  ● 所有 chunk 存储，超限部分     │
│    仅关键词可搜                  │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│  SQLite 存储                     │
│  ● 向量索引 (sqlite-vec)         │
│  ● Chunk 全文 + 元数据           │
│  ● 文件元信息 + 对话历史          │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│  混合检索                        │
│  ● 向量余弦相似度 Top-K          │
│  ● 关键词匹配 (中文 bigram)      │
│  ● 得分融合 + 去重排序           │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│  LLM 生成回答                    │
│  ● 检索上下文注入 Prompt         │
│  ● Tree-aware 父 chunk 补全     │
│  ● Gemini Flash 流式输出         │
└─────────────────────────────────┘
```

### 3.4 后端 — 飞书集成服务

| 功能 | 实现方式 |
|------|---------|
| 接收消息 | 飞书开放平台 → `POST /feishu/webhook` → 验证签名 → 分发处理 |
| 文字提问 | 提取文本 → RAG Pipeline → 回复消息 (Feishu Send API) |
| 文件入库 | 下载飞书文件 → 调用 FileService 解析+入库 → 回复确认 |
| 发送文件 | FileService 获取文件 → 上传飞书临时素材 → 发送文件消息 |
| 主动推送 | 定时/事件触发 → 飞书 Bot 消息推送 |

### 3.5 存储层

统一使用 **SQLite**（零外部依赖，单文件部署），替代原有 Node.js JSON 文件存储。

| 表/索引 | 内容 | 说明 |
|---------|------|------|
| `files` | 文件元数据 | id, name, size, type, upload_time, chunk_count |
| `chunks` | 文本分块 | id, file_id, content, heading, tree_path, position |
| `vectors` | 向量索引 | chunk_id, embedding (sqlite-vec) |
| `conversations` | 对话历史 | id, role, content, timestamp, file_context |
| `data/files/` | 原始文件 | 磁盘目录存储上传的原始文件 |

---

## 4. API 接口设计

### 4.1 文件管理

| 方法 | 路径 | 说明 | 请求 | 响应 |
|------|------|------|------|------|
| `POST` | `/upload` | 上传文件并入库 | `multipart: file` | `{ file_id, filename, chunk_count }` |
| `POST` | `/parse` | 仅解析不入库 | `multipart: file` | `{ content, metadata }` |
| `GET` | `/files` | 文件列表 | — | `[{ id, name, size, type, upload_time }]` |
| `GET` | `/file/{id}` | 获取文件详情/下载 | — | 文件元数据或二进制 |
| `DELETE` | `/file/{id}` | 删除文件及其向量 | — | `{ ok: true }` |

### 4.2 知识库 / 问答

| 方法 | 路径 | 说明 | 请求 | 响应 |
|------|------|------|------|------|
| `POST` | `/chat` | RAG 问答 | `{ query, file_ids? }` | `{ answer, sources[] }` |
| `POST` | `/search` | 语义+关键词搜索 | `{ query, top_k? }` | `{ results: [{ chunk, score }] }` |

### 4.3 系统

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 → `{ status: "ok" }` |

### 4.4 飞书 Webhook

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/feishu/webhook` | 接收飞书事件回调（消息、文件等） |

---

## 5. 目录结构

```
project_root/
│
├── frontend/                    # 前端（现有 React 代码迁入）
│   ├── components/
│   ├── services/
│   │   └── apiClient.ts         # 统一后端 API 调用（替代原 geminiService + storageService）
│   ├── utils/
│   ├── App.tsx
│   ├── index.tsx
│   ├── package.json
│   └── vite.config.ts
│
├── backend/                     # Python 后端
│   ├── app/
│   │   ├── main.py              # FastAPI 入口，CORS，路由注册
│   │   ├── config.py            # 配置管理（env / .env 文件）
│   │   │
│   │   ├── api/                 # API 路由
│   │   │   ├── files.py         # /upload, /parse, /files, /file/{id}
│   │   │   ├── chat.py          # /chat, /search
│   │   │   └── feishu.py        # /feishu/webhook
│   │   │
│   │   ├── parsers/             # 文件解析模块（插件化）
│   │   │   ├── __init__.py      # PARSERS 注册表 + get_parser()
│   │   │   ├── base.py          # BaseParser ABC
│   │   │   ├── pdf_parser.py    # PDF: pymupdf + TOC + OCR
│   │   │   ├── docx_parser.py   # DOCX: mammoth + markdownify
│   │   │   └── text_parser.py   # TXT/MD/JSON: UTF-8
│   │   │
│   │   ├── services/            # 业务逻辑
│   │   │   ├── rag_service.py   # RAG pipeline: chunk → embed → search → answer
│   │   │   ├── file_service.py  # 文件存储 + 管理
│   │   │   └── feishu_service.py# 飞书 Bot 消息收发
│   │   │
│   │   └── storage/             # 数据层
│   │       ├── database.py      # SQLite 连接 + 表初始化
│   │       └── vector_store.py  # sqlite-vec 向量操作
│   │
│   ├── requirements.txt
│   ├── .env.example
│   └── data/                    # 运行时数据（git ignore）
│       ├── aetherfile.db        # SQLite 数据库
│       └── files/               # 上传的原始文件
│
└── ARCHITECTURE_DESIGN.md       # 本文档
```

---

## 6. 关键数据流

### 6.1 Web 用户上传文件 → 入库

```
用户拖入 report.pdf
       │
       ▼
Frontend: POST /upload (multipart: file)
       │
       ▼  Python Backend
get_parser("report.pdf", "application/pdf")
       │  → 匹配 PdfParser
       ▼
PdfParser.parse(file_bytes)
       │  ① pymupdf 提取每页文本
       │  ② 检测 TOC → 结构化 Markdown（带 # 标题）
       │  ③ 文本过少 → Gemini Vision OCR 回退
       ▼
RAG Pipeline:
  text_chunker(markdown) → chunks[]    # 标题感知分块
  gemini_embed(chunks)   → vectors[]   # 向量嵌入
  sqlite_store(chunks, vectors)        # 持久化
       │
       ▼
返回 { file_id: "xxx", filename: "report.pdf", chunk_count: 42 }
       │
       ▼
Frontend 更新文件列表
```

### 6.2 飞书用户提问 → 知识库回答

```
飞书用户: @机器人 "项目的技术架构是什么？"
       │
       ▼
飞书开放平台 → POST /feishu/webhook
       │  { event_type: "message", content: "项目的技术架构是什么？" }
       ▼
FeishuService: 解析消息 → 提取问题文本
       │
       ▼
RAG Pipeline:
  embed(query)             → query_vector
  vector_search(top_k=10)  → 相似 chunks
  keyword_search(bigrams)  → 匹配 chunks
  merge + rerank           → top_contexts[]
  llm_chat(query, contexts)→ answer
       │
       ▼
FeishuService: 调用飞书 API 回复消息
       │
       ▼
飞书用户收到 AI 回答（附带引用来源）
```

### 6.3 飞书用户发文件 → 自动入库

```
飞书用户: 发送 spec.docx 给机器人
       │
       ▼
飞书开放平台 → POST /feishu/webhook
       │  { event_type: "message", message_type: "file", file_key: "xxx" }
       ▼
FeishuService:
  ① 调用飞书 API 下载文件 → file_bytes
  ② 调用 FileService.upload(file_bytes, "spec.docx")
       │
       ▼
FileService → get_parser → DocxParser.parse()
       │  mammoth(docx) → HTML → markdownify → Markdown
       ▼
RAG Pipeline → chunk → embed → store
       │
       ▼
FeishuService: 回复 "已解析 spec.docx，共 28 个分块，可以开始提问了"
```

---

## 7. 技术选型

| 层级 | 技术 | 选型理由 |
|------|------|---------|
| **前端框架** | React + Vite + TypeScript | 保持现有，仅剥离后端逻辑 |
| **后端框架** | FastAPI | 异步高性能，自带 OpenAPI 文档，Python 生态丰富 |
| **PDF 解析** | PyMuPDF (fitz) | 速度快，支持文本+TOC+图像提取，OCR 可选 |
| **DOCX 解析** | mammoth + markdownify | mammoth 语义化 HTML 输出，markdownify 转 Markdown |
| **向量存储** | SQLite + sqlite-vec | 零依赖，单文件，适合单用户/小团队场景 |
| **LLM / Embed** | Google Gemini API | 已有集成，Flash 模型性价比高，支持 OpenAI 兼容接口 |
| **飞书集成** | 飞书开放平台 SDK / HTTP API | 官方 Webhook + 消息 API |
| **HTTP 客户端** | httpx | Python 异步 HTTP，用于调用 Gemini API 和飞书 API |

---

## 8. 迁移策略

分阶段进行，每阶段独立可用：

| 阶段 | 内容 | 完成标志 |
|------|------|---------|
| **Phase 1** | Python 文件解析服务 (`/parse`, `/health`) | curl 上传 PDF/DOCX 返回 Markdown |
| **Phase 2** | RAG Pipeline 迁移 (`/upload`, `/chat`, `/search`) | 前端通过 API 完成上传+问答 |
| **Phase 3** | 前端改造为纯 API 客户端 | 移除 pdfjs/mammoth/gemini 直连 |
| **Phase 4** | 飞书机器人集成 | 飞书内收发文件+问答 |
| **Phase 5** | 退役 Node.js storage-server | 统一由 Python 后端管理存储 |
