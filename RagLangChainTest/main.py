"""
统一 RAG 服务 — 支持三种模式（基础 / 记忆 / 重排序），通过配置开关切换。

模式选择（.env）:
    MEMORY_ENABLED=false   # 对话记忆（需 langchain-community）
    RERANKER_ENABLED=false # 重排序（需 sentence-transformers）

组合关系:
    MEMORY=false, RERANKER=false → 基础 RAG（原 main.py）
    MEMORY=true                 → 带记忆 RAG（原 mainMemory.py）
    RERANKER=true               → 带重排序 RAG（原 mainReranker.py）
    MEMORY=true + RERANKER=true → 记忆 + 重排序（新模式）
"""

import os
import re
import json
import asyncio
import uuid
import time
import logging
from contextlib import asynccontextmanager
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, PromptTemplate
from fastapi import FastAPI, HTTPException, File, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
import uvicorn
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings
from langchain_core.runnables import RunnablePassthrough

import config

# ── 条件导入 ──────────────────────────────────────────

# 对话记忆
if config.MEMORY_ENABLED:
    from langchain_core.runnables import ConfigurableFieldSpec
    from langchain_core.runnables.history import RunnableWithMessageHistory
    from langchain_community.chat_message_histories import SQLChatMessageHistory
    from langchain_core.prompts import MessagesPlaceholder

# 重排序
if config.RERANKER_ENABLED:
    from sentence_transformers import CrossEncoder

# ── LangSmith ──────────────────────────────────────────
os.environ["LANGCHAIN_TRACING_V2"] = config.LANGCHAIN_TRACING_V2
if config.LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_API_KEY"] = config.LANGCHAIN_API_KEY

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ── 全局变量 ──────────────────────────────────────────
model = None          # LLM 模型
embeddings = None     # Embedding 模型
vectorstore = None    # Chroma 实例
prompt = None         # ChatPromptTemplate
chain = None          # 最终 chain（或 RunnableWithMessageHistory）
with_message_history = None  # 仅记忆模式使用
query_content = ''    # 仅重排序模式使用，存储用户 query


# ── Pydantic 模型 ────────────────────────────────────

class Message(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    messages: List[Message]
    stream: Optional[bool] = False
    # 记忆模式专用（始终可选，非记忆模式下忽略）
    userId: Optional[str] = None
    conversationId: Optional[str] = None


class ChatCompletionResponseChoice(BaseModel):
    index: int
    message: Message
    finish_reason: Optional[str] = None


class ChatCompletionResponse(BaseModel):
    id: str = Field(default_factory=lambda: f"chatcmpl-{uuid.uuid4().hex}")
    object: str = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    choices: List[ChatCompletionResponseChoice]
    system_fingerprint: Optional[str] = None


# ── 辅助函数（共同）───────────────────────────────────

def getPrompt(prompt):
    """记录最终给到 LLM 的 prompt 内容。"""
    logger.info(f"最后给到LLM的prompt的内容: {prompt}")
    return prompt


def format_response(response):
    """对响应文本进行段落分隔、代码块标记美化。"""
    paragraphs = re.split(r'\n{2,}', response)
    formatted_paragraphs = []
    for para in paragraphs:
        if '```' in para:
            parts = para.split('```')
            for i, part in enumerate(parts):
                if i % 2 == 1:
                    parts[i] = f"\n```\n{part.strip()}\n```\n"
            para = ''.join(parts)
        else:
            para = para.replace('. ', '.\n')
        formatted_paragraphs.append(para.strip())
    return '\n\n'.join(formatted_paragraphs)


# ── 辅助函数（记忆模式）───────────────────────────────

if config.MEMORY_ENABLED:
    def get_session_history(user_id: str, conversation_id: str):
        """根据用户 ID 和会话 ID 获取 SQLite 中的聊天历史。"""
        return SQLChatMessageHistory(
            f"{user_id}--{conversation_id}", "sqlite:///memory.db"
        )


# ── 辅助函数（重排序模式）─────────────────────────────

if config.RERANKER_ENABLED:
    def getQueryContent(query):
        """捕获用户输入到全局变量，供 format_docs 使用。"""
        global query_content
        query_content = query
        logger.info(f"chain中传递的用户输入的信息为: {query_content}\n")
        return query_content

    def format_docs(docs):
        """用 CrossEncoder 对检索结果重排序，取 top-2。"""
        global query_content
        reranker = CrossEncoder(config.RERANK_MODEL, max_length=512)
        logger.info(f"chain中retriever检索器返回的数据:")
        for doc in docs:
            logger.info(f"{doc}\n\n")
        scores = reranker.predict(
            [(query_content, doc.page_content) for doc in docs]
        )
        sorted_list = sorted(
            zip(scores, docs), key=lambda x: x[0], reverse=True)
        for score, doc in sorted_list:
            logger.info(f"重新排序的数据: {score}\t{doc}\n")
        documents = '\n\n'.join(
            [item[1].page_content for item in sorted_list[:2]]
        )
        logger.info(f"返回排序靠前的两条: {documents}")
        return documents


# ── Lifespan（启动 / 关闭）───────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动
    # 申明引用全局变量
    global model, embeddings, vectorstore, prompt, chain
    global with_message_history, query_content

    try:
        logger.info("正在初始化模型、实例化 Chroma 对象、提取 prompt 模版、定义 chain...")

        # ── 1. 初始化模型与 Embedding ──
        if config.API_TYPE == "oneapi":
            model = ChatOpenAI(
                base_url=config.ONEAPI_API_BASE,
                api_key=config.ONEAPI_CHAT_API_KEY,
                model=config.ONEAPI_CHAT_MODEL,
            )
            embeddings = OpenAIEmbeddings(
                base_url=config.ONEAPI_API_BASE,
                api_key=config.ONEAPI_EMBEDDING_API_KEY,
                model=config.ONEAPI_EMBEDDING_MODEL,
                deployment=config.ONEAPI_EMBEDDING_MODEL,
            )
        elif config.API_TYPE == "openai":
            model = ChatOpenAI(
                base_url=config.OPENAI_API_BASE,
                api_key=config.OPENAI_CHAT_API_KEY,
                model=config.OPENAI_CHAT_MODEL,
            )
            embeddings = OpenAIEmbeddings(
                base_url=config.OPENAI_API_BASE,
                api_key=config.OPENAI_EMBEDDING_API_KEY,
                model=config.OPENAI_EMBEDDING_MODEL,
            )

        # ── 2. 实例化 Chroma ──
        vectorstore = Chroma(
            persist_directory=config.CHROMADB_DIRECTORY,
            collection_name=config.CHROMADB_COLLECTION_NAME,
            embedding_function=embeddings,
        )

        # ── 3. 构造 Prompt ──
        prompt_template = PromptTemplate.from_file(config.PROMPT_TEMPLATE_TXT)

        if config.MEMORY_ENABLED:
            # 记忆模式：system + history placeholder + human
            prompt = ChatPromptTemplate.from_messages([
                ("system",
                 "你是一个针对健康档案进行问答的机器人。"
                 "你的任务是根据下述给定的已知信息回答用户问题。"),
                MessagesPlaceholder(variable_name="history"),
                ("human", prompt_template.template),
            ])
        else:
            # 基础 / 重排序模式：仅 human
            prompt = ChatPromptTemplate.from_messages([
                ("human", str(prompt_template.template)),
            ])

        # ── 4. 构造 Retriever ──
        retriever = vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": 5},
        )

        # ── 5. 构造 Chain ──
        if config.RERANKER_ENABLED:
            chain = {
                "query": RunnablePassthrough() | getQueryContent,
                "context": retriever | format_docs,
            } | prompt | getPrompt | model

        elif config.MEMORY_ENABLED:
            # 记忆模式：chain 不含 retriever（在 endpoint 中手动检索）
            chain_base = prompt | getPrompt | model
            with_message_history = RunnableWithMessageHistory(
                chain_base,
                get_session_history,
                input_messages_key="query",
                history_messages_key="history",
                history_factory_config=[
                    ConfigurableFieldSpec(
                        id="user_id",
                        annotation=str,
                        name="User ID",
                        description="Unique identifier for the user.",
                        default="",
                        is_shared=True,
                    ),
                    ConfigurableFieldSpec(
                        id="conversation_id",
                        annotation=str,
                        name="Conversation ID",
                        description="Unique identifier for the conversation.",
                        default="",
                        is_shared=True,
                    ),
                ],
            )

        else:
            # 基础模式：标准 LCEL RAG chain
            chain = {
                "query": RunnablePassthrough(),
                "context": retriever,
            } | prompt | getPrompt | model

        logger.info("初始化完成")

    except Exception as e:
        logger.error(f"初始化过程中出错: {str(e)}")
        raise

    yield
    # 关闭
    logger.info("正在关闭...")


app = FastAPI(lifespan=lifespan)


# ── 聊天接口 ──────────────────────────────────────────

@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    if not model or not embeddings or not vectorstore or not prompt:
        logger.error("服务未初始化")
        raise HTTPException(status_code=500, detail="服务未初始化")

    try:
        logger.info(f"收到聊天完成请求: {request}")
        query_prompt = request.messages[-1].content
        logger.info(f"用户问题是: {query_prompt}")

        # ── 流式路径：真正 LLM 逐 token 输出 ──
        if request.stream:
            return StreamingResponse(
                _stream_chat(query_prompt, request),
                media_type="text/event-stream",
            )

        # ── 非流式路径（保持原有逻辑）──
        if config.MEMORY_ENABLED:
            docs = vectorstore.similarity_search(query=query_prompt, k=3)
            context = "\n\n".join(d.page_content for d in docs)
            result = with_message_history.invoke(
                {"query": query_prompt, "context": context},
                config={
                    "configurable": {
                        "user_id": request.userId,
                        "conversation_id": request.conversationId,
                    }
                },
            )
        else:
            result = chain.invoke(query_prompt)

        formatted_response = str(format_response(result.content))
        logger.info(f"格式化的搜索结果: {formatted_response}")

        response = ChatCompletionResponse(
            choices=[
                ChatCompletionResponseChoice(
                    index=0,
                    message=Message(
                        role="assistant", content=formatted_response
                    ),
                    finish_reason="stop",
                )
            ]
        )
        logger.info(f"发送响应内容: \n{response}")
        return JSONResponse(content=response.model_dump())

    except Exception as e:
        logger.error(f"处理聊天完成时出错:\n\n {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


async def _stream_chat(query_prompt: str, request: ChatCompletionRequest):
    """真正的 LLM 流式生成，逐 token 以 SSE 格式推送。"""
    chunk_id = f"chatcmpl-{uuid.uuid4().hex}"

    try:
        if config.MEMORY_ENABLED:
            # 记忆模式：SQLChatMessageHistory 是同步的，在 executor 中运行
            docs = vectorstore.similarity_search(query=query_prompt, k=3)
            context = "\n\n".join(d.page_content for d in docs)

            def _sync_memory_stream():
                for c in with_message_history.stream(
                    {"query": query_prompt, "context": context},
                    config={
                        "configurable": {
                            "user_id": request.userId,
                            "conversation_id": request.conversationId,
                        }
                    },
                ):
                    yield c

            gen = _sync_memory_stream()
            loop = asyncio.get_event_loop()
            while True:
                try:
                    chunk = await loop.run_in_executor(None, lambda: next(gen))
                except StopIteration:
                    break
                token = getattr(chunk, "content", "")
                if token:
                    yield _sse_chunk(chunk_id, token)

        else:
            # 基础 / 重排序模式：astream 原生支持
            async for chunk in chain.astream(query_prompt):
                token = getattr(chunk, "content", "")
                if token:
                    yield _sse_chunk(chunk_id, token)

    except Exception as e:
        logger.error(f"流式生成出错: {e}")
        yield f"data: {json.dumps({'error': str(e)})}\n\n"
        return

    # 结束标记
    final = {
        "id": chunk_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    yield f"data: {json.dumps(final)}\n\n"


def _sse_chunk(chunk_id: str, token: str) -> str:
    """构建单条 SSE data 行。"""
    data = {
        "id": chunk_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "choices": [{"index": 0, "delta": {"content": token}, "finish_reason": None}],
    }
    return f"data: {json.dumps(data)}\n\n"


# ── 文档上传 & RAG 灌库 ──────────────────────────────

@app.post("/v1/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    language: str = "Chinese",
    force_ocr: bool = False,
):
    """接收上传的 PDF 文件，保存并执行 RAG 灌库处理。"""
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="仅支持 PDF 文件")

    input_dir = config.INPUT_PDF_DIR
    os.makedirs(input_dir, exist_ok=True)
    save_path = os.path.join(input_dir, file.filename)

    try:
        content = await file.read()
        with open(save_path, "wb") as f:
            f.write(content)
        logger.info(f"文件已保存: {save_path} ({len(content)} bytes)")
    except Exception as e:
        logger.error(f"保存文件失败: {e}")
        raise HTTPException(status_code=500, detail=f"保存文件失败: {str(e)}")

    try:
        from document_processor import process_pdf
        result = process_pdf(save_path, language=language, force_ocr=force_ocr)
        if result["success"]:
            return {
                "message": f"文件 '{file.filename}' 处理成功",
                "chunks": result["chunks"],
                "file": file.filename,
            }
        else:
            return {
                "message": f"文件已保存但处理失败: {result['error']}",
                "chunks": result["chunks"],
                "file": file.filename,
            }
    except Exception as e:
        logger.error(f"灌库处理异常: {e}")
        return {
            "message": f"文件已保存但灌库处理异常: {str(e)}",
            "file": file.filename,
        }


if __name__ == "__main__":
    logger.info(f"在端口 {config.RAG_PORT} 上启动服务器")
    uvicorn.run(app, host="0.0.0.0", port=config.RAG_PORT)
