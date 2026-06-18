"""
集中配置模块 — 所有 API Key 和运行参数统一从环境变量读取。

优先级: 环境变量 > .env 文件 > 内置默认值
"""

import os
from pathlib import Path

# 项目根目录 (RagLangChainTest/)
PROJECT_ROOT = Path(__file__).parent.resolve()

# 加载 .env 文件
try:
    from dotenv import load_dotenv
    dotenv_path = PROJECT_ROOT / '.env'
    if dotenv_path.exists():
        load_dotenv(dotenv_path)
except ImportError:
    pass


# ── LangSmith ──────────────────────────────────────────
LANGCHAIN_TRACING_V2 = os.getenv("LANGCHAIN_TRACING_V2", "false")
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")


# ── 模型类型 ──────────────────────────────────────────
# "oneapi" | "openai"
API_TYPE = os.getenv("API_TYPE", "oneapi")


# ── OpenAI 直连 ────────────────────────────────────────
OPENAI_API_BASE = os.getenv("OPENAI_API_BASE", "https://api.wlai.vip/v1")
OPENAI_CHAT_API_KEY = os.getenv("OPENAI_CHAT_API_KEY", "")
OPENAI_CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
OPENAI_EMBEDDING_API_KEY = os.getenv("OPENAI_EMBEDDING_API_KEY", "")
OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


# ── OneAPI (通义千问等) ──────────────────────────────
ONEAPI_API_BASE = os.getenv("ONEAPI_API_BASE", "http://localhost:3000/v1")
ONEAPI_CHAT_API_KEY = os.getenv("ONEAPI_CHAT_API_KEY", "")
ONEAPI_CHAT_MODEL = os.getenv("ONEAPI_CHAT_MODEL", "qwen-plus")
ONEAPI_EMBEDDING_API_KEY = os.getenv("ONEAPI_EMBEDDING_API_KEY", "")
ONEAPI_EMBEDDING_MODEL = os.getenv("ONEAPI_EMBEDDING_MODEL", "text-embedding-v1")


# ── ChromaDB ────────────────────────────────────────────
CHROMADB_DIRECTORY = os.getenv("CHROMADB_DIRECTORY", str(PROJECT_ROOT / "chromaDB"))
CHROMADB_COLLECTION_NAME = os.getenv("CHROMADB_COLLECTION_NAME", "demo003")


# ── Prompt 模板 ────────────────────────────────────────
PROMPT_TEMPLATE_TXT = os.getenv(
    "PROMPT_TEMPLATE_TXT",
    str(PROJECT_ROOT / "prompt_template.txt")
)


# ── PDF 预处理 ──────────────────────────────────────────
TEXT_LANGUAGE = os.getenv("TEXT_LANGUAGE", "Chinese")       # Chinese | English
INPUT_PDF_DIR = os.getenv("INPUT_PDF_DIR", str(PROJECT_ROOT / "input"))
INPUT_PDF = os.getenv("INPUT_PDF", str(PROJECT_ROOT / "input/健康档案.pdf"))
PAGE_NUMBERS = os.getenv("PAGE_NUMBERS")  # None=全部, 或 "2,3,5"


# ── 服务端口 ────────────────────────────────────────────
RAG_PORT = int(os.getenv("RAG_PORT", "8012"))


# ── Reranker 模型 ──────────────────────────────────────
RERANK_MODEL = os.getenv("RERANK_MODEL", str(PROJECT_ROOT / "other/models/bge-reranker-large"))


# ── 功能开关 ───────────────────────────────────────────
MEMORY_ENABLED = os.getenv("MEMORY_ENABLED", "false").lower() == "true"
RERANKER_ENABLED = os.getenv("RERANKER_ENABLED", "false").lower() == "true"

# ── OCR 视觉模型（扫描 PDF 回退）─────────────────────────
OCR_ENABLED = os.getenv("OCR_ENABLED", "true").lower() == "true"
OCR_VISION_MODEL = os.getenv("OCR_VISION_MODEL", "gpt-4o-mini")
OCR_MIN_TEXT_LENGTH = int(os.getenv("OCR_MIN_TEXT_LENGTH", "100"))
