import json
import logging
import os
import requests
from typing import Dict, Any

# 默认 RAG 服务地址，可通过环境变量覆盖
_RAG_BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:8012")
_RAG_TIMEOUT = int(os.getenv("RAG_TIMEOUT", "60"))

logger = logging.getLogger(__name__)

class ChatModel:
    """封装与 AI 模型通信的逻辑"""

    def __init__(self, base_url: str = None, timeout: int = None):
        self.base_url = (base_url or _RAG_BASE_URL).rstrip('/')
        self.chat_endpoint = f"{self.base_url}/v1/chat/completions"
        self.upload_endpoint = f"{self.base_url}/v1/documents/upload"
        self.timeout = timeout if timeout is not None else _RAG_TIMEOUT
        self.headers = {"Content-Type": "application/json"}

    def send_message(self, user_message: str, **kwargs) -> Dict[str, Any]:
        """
        发送用户消息到模型，返回包含回答或错误的字典

        Args:
            user_message: 用户输入的问题
            **kwargs: 可传递给模型的其他参数（如 model, temperature 等）

        Returns:
            dict: 成功时包含 'reply' 键，失败时包含 'error' 键
        """
        try:
            data = {
                "model": kwargs.get("model", "default"),
                "messages": [
                    {"role": "user", "content": user_message}
                ],
                "stream": False,
                **{k: v for k, v in kwargs.items() if k not in ['model']}
            }

            logger.info(f"向模型发送请求: {user_message[:50]}...")
            response = requests.post(
                self.chat_endpoint,
                headers=self.headers,
                data=json.dumps(data),
                timeout=self.timeout
            )
            response.raise_for_status()

            response_data = response.json()
            content = response_data['choices'][0]['message']['content']
            logger.info(f"模型响应: {content[:50]}...")

            return {"reply": content}

        except requests.exceptions.Timeout:
            logger.error("模型请求超时")
            return {"error": "AI 服务响应超时，请稍后重试"}
        except requests.exceptions.ConnectionError:
            logger.error("无法连接到模型服务")
            return {"error": "无法连接到 AI 服务，请检查模型是否运行"}
        except requests.exceptions.RequestException as e:
            logger.error(f"请求模型接口失败: {str(e)}")
            return {"error": "AI 服务暂时不可用，请稍后重试"}
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            logger.error(f"解析模型响应失败: {str(e)}")
            return {"error": "AI 响应格式异常"}
        except Exception as e:
            logger.error(f"未知错误: {str(e)}")
            return {"error": "服务器内部错误"}

    def send_message_stream(self, user_message: str):
        """
        流式发送消息，返回一个逐行 yield SSE 数据的生成器。

        Args:
            user_message: 用户输入的问题

        Yields:
            SSE 格式的文本行（data: <json>\\n\\n）
        """
        data = {
            "messages": [{"role": "user", "content": user_message}],
            "stream": True,
        }
        try:
            logger.info(f"流式请求: {user_message[:50]}...")
            with requests.post(
                self.chat_endpoint,
                headers=self.headers,
                data=json.dumps(data),
                stream=True,
                timeout=self.timeout,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if line:
                        yield line + '\n'
        except requests.exceptions.Timeout:
            logger.error("流式请求超时")
            yield self._sse_error("AI 服务响应超时，请稍后重试")
        except requests.exceptions.ConnectionError:
            logger.error("无法连接到模型服务")
            yield self._sse_error("无法连接到 AI 服务，请检查模型是否运行")
        except requests.exceptions.RequestException as e:
            logger.error(f"流式请求失败: {str(e)}")
            yield self._sse_error(f"AI 服务暂时不可用")
        except Exception as e:
            logger.error(f"流式未知错误: {str(e)}")
            yield self._sse_error("服务器内部错误")

    def _sse_error(self, message: str) -> str:
        """生成 SSE 格式的错误消息。"""
        return f"data: {json.dumps({'error': message})}\n\n"

    def upload_document(self, file_path: str, language: str = "Chinese",
                        force_ocr: bool = False) -> Dict[str, Any]:
        """
        上传 PDF 文档到 RAG 服务进行灌库处理

        Args:
            file_path: 本地 PDF 文件路径
            language: "Chinese" 或 "English"
            force_ocr: 若为 True，跳过 pdfminer 直接 OCR 识别

        Returns:
            dict: 包含处理结果的字典
        """
        try:
            with open(file_path, "rb") as f:
                files = {"file": (os.path.basename(file_path), f, "application/pdf")}
                data = {"language": language, "force_ocr": str(force_ocr).lower()}
                logger.info(f"上传文档到 RAG 服务: {file_path} (force_ocr={force_ocr})")
                resp = requests.post(
                    self.upload_endpoint,
                    files=files,
                    data=data,
                    timeout=self.timeout
                )
                resp.raise_for_status()
                result = resp.json()
                logger.info(f"文档处理结果: {result}")
                return result
        except requests.exceptions.Timeout:
            logger.error("RAG 服务上传超时")
            return {"error": "RAG 服务响应超时"}
        except requests.exceptions.ConnectionError:
            logger.error("无法连接到 RAG 服务")
            return {"error": "无法连接到 RAG 服务，请确认模型服务已启动"}
        except Exception as e:
            logger.error(f"上传文档失败: {str(e)}")
            return {"error": f"上传文档失败: {str(e)}"}


# 创建默认实例，便于直接导入使用
chat_model = ChatModel()