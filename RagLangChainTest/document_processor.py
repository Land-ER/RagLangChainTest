"""
文档处理器 — 将 PDF 文件进行文本提取、分块、向量化并追加到 ChromaDB。

用法:
    from document_processor import process_pdf
    process_pdf("input/我的文档.pdf", language="Chinese")
"""

import logging
import uuid
import config
from openai import OpenAI
import chromadb

# 根据 API_TYPE 选择 Embedding 客户端
if config.API_TYPE == "oneapi":
    _client = OpenAI(
        base_url=config.ONEAPI_API_BASE,
        api_key=config.ONEAPI_EMBEDDING_API_KEY
    )
    _embed_model = config.ONEAPI_EMBEDDING_MODEL
else:
    _client = OpenAI(
        base_url=config.OPENAI_API_BASE,
        api_key=config.OPENAI_EMBEDDING_API_KEY
    )
    _embed_model = config.OPENAI_EMBEDDING_MODEL

# 根据 API_TYPE 选择 Vision 客户端（用于 OCR 回退）
if config.OCR_ENABLED:
    if config.API_TYPE == "oneapi":
        _vision_client = OpenAI(
            base_url=config.ONEAPI_API_BASE,
            api_key=config.ONEAPI_CHAT_API_KEY
        )
    else:
        _vision_client = OpenAI(
            base_url=config.OPENAI_API_BASE,
            api_key=config.OPENAI_CHAT_API_KEY
        )
    _ocr_vision_model = config.OCR_VISION_MODEL
else:
    _vision_client = None
    _ocr_vision_model = ""

logger = logging.getLogger(__name__)


def get_embeddings(texts):
    """批量获取文本的向量表示"""
    try:
        data = _client.embeddings.create(input=texts, model=_embed_model).data
        return [x.embedding for x in data]
    except Exception as e:
        logger.error(f"生成向量时出错: {e}")
        return []


def generate_vectors(data, max_batch_size=25):
    """对文本按批次进行向量计算"""
    results = []
    for i in range(0, len(data), max_batch_size):
        batch = data[i:i + max_batch_size]
        response = get_embeddings(batch)
        results.extend(response)
    return results


def process_pdf(file_path: str, language: str = "Chinese",
                force_ocr: bool = False) -> dict:
    """
    处理 PDF 文件并追加到 ChromaDB 向量库。

    对扫描版 / 图片型 PDF 自动回退到 Vision LLM OCR 识别。

    参数:
        file_path: PDF 文件的绝对路径
        language:  "Chinese" 或 "English"
        force_ocr: 若为 True，跳过 pdfminer 直接使用 OCR

    返回:
        {"success": True/False, "chunks": int, "error": str}
    """
    from pathlib import Path
    file_path = str(Path(file_path).resolve())

    # 1. 根据语言选择对应的 PDF 文本提取工具
    if language == "Chinese":
        from tools import pdfSplitTest_Ch as splitter
    else:
        from tools import pdfSplitTest_En as splitter

    # ── 提取阶段 ──────────────────────────────────────
    use_ocr = force_ocr           # force_ocr 跳过 pdfminer
    fallback_reason = ""
    pdfminer_chunks = []          # pdfminer 成功时的已分块文本

    if not use_ocr:
        logger.info(f"正在使用 pdfminer 提取: {file_path} (语言={language})")
        try:
            pdfminer_chunks = splitter.getParagraphs(
                filename=file_path,
                page_numbers=None,
                min_line_length=1
            )
            total_chars = sum(len(c) for c in pdfminer_chunks)
            logger.info(f"pdfminer 提取到 {len(pdfminer_chunks)} 个文本块，共 {total_chars} 字符")

            # 文本不足 → 触发 OCR 回退
            if total_chars < config.OCR_MIN_TEXT_LENGTH:
                fallback_reason = (f"pdfminer 提取文本过少 ({total_chars} < "
                                   f"{config.OCR_MIN_TEXT_LENGTH} 字符)")
                logger.warning(fallback_reason + "，回退到 OCR...")
                use_ocr = True
            elif config.OCR_ENABLED:
                logger.info("pdfminer 提取文本充足，跳过 OCR")
        except Exception as e:
            fallback_reason = f"pdfminer 提取异常: {e}"
            logger.warning(fallback_reason + "，回退到 OCR...")
            use_ocr = True

    # ── OCR 回退路径 ──────────────────────────────────
    if use_ocr:
        if not config.OCR_ENABLED:
            # OCR 被禁用，且 pdfminer 也失败
            if pdfminer_chunks:
                paragraphs = pdfminer_chunks
            else:
                reason = fallback_reason or "pdfminer 未能提取文本，且 OCR 已被禁用"
                return {"success": False, "chunks": 0, "error": reason}
        else:
            from tools.pdfOcrEngine import ocr_pdf
            logger.info(f"正在使用 Vision LLM OCR: {file_path}")
            raw_text = ocr_pdf(file_path, language, _vision_client,
                               _ocr_vision_model)
            if raw_text:
                # OCR 返回纯文本 → 按双换行拆成段落 → 分块
                raw_paragraphs = [p.strip() for p in raw_text.split("\n\n")
                                  if p.strip()]
                if not raw_paragraphs:
                    raw_paragraphs = [raw_text.strip()]
                paragraphs = splitter.split_text(raw_paragraphs,
                                                 chunk_size=800,
                                                 overlap_size=200)
                logger.info(f"OCR 提取到 {len(paragraphs)} 个文本块")
            else:
                # OCR 也失败了
                if pdfminer_chunks:
                    logger.warning("OCR 失败，使用 pdfminer 的部分结果")
                    paragraphs = pdfminer_chunks
                else:
                    return {"success": False, "chunks": 0,
                            "error": "OCR 识别失败，且 pdfminer 无可用结果"}
    else:
        # pdfminer 成功，无需 OCR
        paragraphs = pdfminer_chunks

    # ── 向量化阶段 ────────────────────────────────────
    if not paragraphs:
        return {"success": False, "chunks": 0, "error": "未能从 PDF 中提取到文本"}

    logger.info(f"共 {len(paragraphs)} 个文本块，正在向量化...")
    vectors = generate_vectors(paragraphs)
    if len(vectors) != len(paragraphs):
        return {"success": False, "chunks": len(paragraphs),
                "error": f"向量化失败: 仅生成 {len(vectors)}/{len(paragraphs)} 个向量"}

    # ── 追加到 ChromaDB ──────────────────────────────
    try:
        chroma_client = chromadb.PersistentClient(path=config.CHROMADB_DIRECTORY)
        collection = chroma_client.get_or_create_collection(
            name=config.CHROMADB_COLLECTION_NAME)
        collection.add(
            embeddings=vectors,
            documents=paragraphs,
            ids=[str(uuid.uuid4()) for _ in range(len(paragraphs))]
        )
        logger.info(f"成功向 ChromaDB 追加 {len(paragraphs)} 个文本块")
        return {"success": True, "chunks": len(paragraphs), "error": None}
    except Exception as e:
        logger.error(f"写入 ChromaDB 失败: {e}")
        return {"success": False, "chunks": len(paragraphs), "error": str(e)}
