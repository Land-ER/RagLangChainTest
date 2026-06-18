"""
RAG 服务 API 测试脚本 — 同时支持基础模式和记忆模式。

用法:
    python apiTest.py          # 基础模式测试（原 apiTest.py）
    python apiTest.py --memory # 记忆模式测试（原 apiMemoryTest.py）

统一服务已合并三种模式，且 Request 模型始终支持 userId/conversationId。
"""

import requests
import json
import logging
import sys

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

url = "http://localhost:8012/v1/chat/completions"
headers = {"Content-Type": "application/json"}
stream_flag = False

MEMORY_MODE = '--memory' in sys.argv

# ── 测试用例 ──

if MEMORY_MODE:
    # 记忆模式测试：不同 userId/conversationId 组合
    tests = [
        {
            "name": "第一次请求 (userId=123, session=123)",
            "data": {
                "messages": [{"role": "user", "content": "张三九的基本信息是什么"}],
                "stream": stream_flag,
                "userId": "123",
                "conversationId": "123"
            }
        },
        # 取消注释以测试更多场景：
        # {
        #     "name": "第二次 (userId=123, session=456 — 新会话，不记得之前)",
        #     "data": {
        #         "messages": [{"role": "user", "content": "张三九的配偶是谁以及其联系方式"}],
        #         "stream": stream_flag,
        #         "userId": "123",
        #         "conversationId": "456"
        #     }
        # },
        # {
        #     "name": "第三次 (userId=456, session=123 — 不同用户，不共享历史)",
        #     "data": {
        #         "messages": [{"role": "user", "content": "李四六的基本信息是什么"}],
        #         "stream": stream_flag,
        #         "userId": "456",
        #         "conversationId": "123"
        #     }
        # },
        # {
        #     "name": "第四次 (userId=123, session=123 — 回到第一次，记得对话)",
        #     "data": {
        #         "messages": [{"role": "user", "content": "张三九有哪些生活方式和习惯"}],
        #         "stream": stream_flag,
        #         "userId": "123",
        #         "conversationId": "123"
        #     }
        # },
    ]
else:
    # 基础模式测试：不同问题
    tests = [
        # {"name": "基本信息", "data": {"messages": [{"role": "user", "content": "张三九的基本信息是什么"}], "stream": stream_flag}},
        # {"name": "生活方式", "data": {"messages": [{"role": "user", "content": "张三九有哪些生活方式和习惯"}], "stream": stream_flag}},
        {"name": "工作场所", "data": {"messages": [{"role": "user", "content": "张三九的工作是什么以及工作场所是在哪里"}], "stream": stream_flag}},
        # {"name": "配偶联系方式", "data": {"messages": [{"role": "user", "content": "张三九的配偶是谁以及其联系方式"}], "stream": stream_flag}},
        # {"name": "健康建议", "data": {"messages": [{"role": "user", "content": "给李四六的健康建议是什么"}], "stream": stream_flag}},
        # {"name": "幻觉测试", "data": {"messages": [{"role": "user", "content": "LangChain是什么，详细介绍下?"}], "stream": stream_flag}},
    ]


# ── 执行测试 ──

if stream_flag:
    for test in tests:
        logger.info(f"--- 测试: {test['name']} ---")
        try:
            with requests.post(url, stream=True, headers=headers, data=json.dumps(test['data'])) as response:
                for line in response.iter_lines():
                    if line:
                        json_str = line.decode('utf-8').strip("data: ")
                        if not json_str:
                            continue
                        if json_str.startswith('{') and json_str.endswith('}'):
                            try:
                                d = json.loads(json_str)
                                if d['choices'][0]['finish_reason'] == "stop":
                                    logger.info("接收JSON数据结束")
                                else:
                                    logger.info(f"流式输出: {d['choices'][0]['delta']['content']}")
                            except json.JSONDecodeError:
                                logger.info(f"JSON解析错误")
        except Exception as e:
            print(f"Error: {e}")
else:
    for test in tests:
        logger.info(f"--- 测试: {test['name']} ---")
        try:
            response = requests.post(url, headers=headers, data=json.dumps(test['data']))
            content = response.json()['choices'][0]['message']['content']
            logger.info(f"非流式输出，响应内容: {content}\n")
        except Exception as e:
            logger.error(f"请求失败: {e}")
