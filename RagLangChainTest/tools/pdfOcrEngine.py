"""
OCR 引擎 — 对扫描版 / 图片型 PDF 使用 Vision LLM 进行文字提取。

工作流程:
  1. 用 PyMuPDF (fitz) 将 PDF 每页转为 PNG 图片
  2. 逐页调用 Vision LLM（GPT-4o-mini / Qwen-VL 等）提取文字
  3. 拼接所有页的结果，返回完整文本

用法:
    from tools.pdfOcrEngine import ocr_pdf
    text = ocr_pdf("扫描件.pdf", "Chinese", client, "gpt-4o-mini")
"""

import os
import base64
import logging
import shutil
import tempfile
import fitz  # PyMuPDF
from openai import OpenAI

logger = logging.getLogger(__name__)

# ── Vision 提取提示词 ──────────────────────────────────

PROMPT_ZH = (
    "请提取这张图片中所有可见的文字。\n"
    "文档语言为中文。请提取中文、数字和任何出现的英文。\n"
    "尽量保留原始换行和段落结构。\n"
    "不要添加任何评论、解释或 Markdown 格式。\n"
    "只返回提取的文字内容。"
)

PROMPT_EN = (
    "Extract ALL visible text from this page image.\n"
    "The document is written in English. Extract English text, numbers, "
    "and any special characters.\n"
    "Preserve the original line breaks and paragraph structure.\n"
    "Do NOT add any commentary, explanation, or markdown formatting.\n"
    "Return ONLY the extracted text content."
)


# ── 核心函数 ───────────────────────────────────────────

def pdf2images(pdf_file: str) -> tuple[str, list[str]]:
    """将 PDF 每页转为 PNG 图片。

    Args:
        pdf_file: PDF 文件路径。

    Returns:
        (临时目录路径, 图片文件路径列表)

    Raises:
        RuntimeError: PDF 无法打开或读取。
    """
    pdf_document = fitz.open(pdf_file)
    total_pages = pdf_document.page_count
    logger.info(f"PDF 共 {total_pages} 页，正在转换为图片...")

    # 创建临时目录
    output_dir = tempfile.mkdtemp(prefix="ocr_")
    image_paths = []

    try:
        for page_number in range(total_pages):
            page = pdf_document[page_number]
            # 200 DPI — 兼顾识别质量与视觉模型 token 消耗
            pix = page.get_pixmap(dpi=200)
            image_path = os.path.join(output_dir, f"page_{page_number + 1}.png")
            pix.save(image_path)
            image_paths.append(image_path)

        logger.info(f"成功生成 {len(image_paths)} 张图片 → {output_dir}")
    except Exception as e:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise RuntimeError(f"PDF 转图片失败: {e}") from e
    finally:
        pdf_document.close()

    return output_dir, image_paths


def encode_image(image_path: str) -> str:
    """将图片文件编码为 Base64 字符串。"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def ocr_page_with_vision(
    image_path: str, language: str, client: OpenAI, model: str
) -> str:
    """用 Vision LLM 提取单页图片中的文字。

    Args:
        image_path:   图片文件路径。
        language:     "Chinese" 或 "English"，决定提示词语言。
        client:       OpenAI 兼容客户端实例。
        model:        视觉模型名称（如 gpt-4o-mini, qwen-vl-max）。

    Returns:
        提取到的文本。若失败则返回空字符串。
    """
    try:
        base64_image = encode_image(image_path)
        prompt = PROMPT_ZH if language == "Chinese" else PROMPT_EN

        response = client.chat.completions.create(
            model=model,
            temperature=0,
            seed=42,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{base64_image}"
                            },
                        },
                    ],
                }
            ],
        )
        text = response.choices[0].message.content or ""
        logger.info(
            f"Vision 提取完成: {os.path.basename(image_path)} "
            f"({len(text)} 字符)"
        )
        return text
    except Exception as e:
        logger.error(f"Vision 提取失败 ({os.path.basename(image_path)}): {e}")
        return ""


def ocr_pdf(
    file_path: str, language: str, client: OpenAI, model: str
) -> str:
    """对扫描版 PDF 执行完整 OCR 流程。

    步骤:
      1. PDF 每页 → PNG 图片
      2. 每张图片 → Vision LLM 提取文字
      3. 拼接全部页面文字
      4. 清理临时图片文件

    Args:
        file_path: PDF 文件路径。
        language:  "Chinese" | "English"。
        client:    OpenAI 兼容客户端。
        model:     视觉模型名称。

    Returns:
        提取到的完整文本。完全失败时返回空字符串。
    """
    # 1. PDF → 图片
    try:
        temp_dir, image_paths = pdf2images(file_path)
    except RuntimeError as e:
        logger.error(str(e))
        return ""

    if not image_paths:
        return ""

    # 2. 逐页 OCR
    page_texts = []
    total_pages = len(image_paths)
    for idx, img_path in enumerate(image_paths):
        logger.info(f"OCR 处理第 {idx + 1}/{total_pages} 页...")
        text = ocr_page_with_vision(img_path, language, client, model)
        if text.strip():
            page_texts.append(text)

    # 3. 清理临时文件
    shutil.rmtree(temp_dir, ignore_errors=True)

    # 4. 拼接
    if not page_texts:
        logger.warning("OCR 未能从任何页面提取到文字")
        return ""

    full_text = "\n\n".join(page_texts)
    logger.info(
        f"OCR 完成: {len(page_texts)}/{total_pages} 页成功，"
        f"共 {len(full_text)} 字符"
    )
    return full_text
