# 知源引擎 — RAG 知识库问答系统

基于 LangChain + FastAPI + Flask 的 RAG 知识库问答系统。上传 PDF 文档自动索引，让 AI 基于你的私有资料回答问题。

## 系统架构

```
┌─────────────────────────────────────────────────┐
│                  用户浏览器                        │
│            http://localhost:5000                  │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────┐
│  Web 服务 (Flask)              Server/app.py     │
│  端口 5000                                       │
│  路由: / /chat /library /upload /delete         │
└──────────────────────┬──────────────────────────┘
                       │ HTTP
┌──────────────────────▼──────────────────────────┐
│  RAG 服务 (FastAPI)   RagLangChainTest/main.py   │
│  端口 8012                                       │
│  接口: /v1/chat/completions                      │
│        /v1/documents/upload                      │
├──────────────────────────────────────────────────┤
│  ChromaDB (向量数据库)                            │
│  LLM (OpenAI / OneAPI)                           │
│  Embedding 模型                                   │
└──────────────────────────────────────────────────┘
```

**工作流程：** 用户提问 → Web 服务转发到 RAG 服务 → RAG 检索向量数据库 → 将相关内容注入 Prompt → 调用 LLM 生成回答 → 返回浏览器。

## 目录结构

```
RagLangChainTest/
├── start.sh / start.bat     # 启动脚本 (Linux / Windows)
├── stop.sh / stop.bat       # 关闭脚本
├── .env.example             # 环境变量模板
├── .gitignore
│
├── RagLangChainTest/        # ★ RAG 核心服务
│   ├── main.py              #   FastAPI 统一入口（基础/记忆/重排序，通过.env切换）
│   ├── config.py            #   统一配置 (环境变量)
│   ├── document_processor.py#   PDF 文本提取 & 向量化灌库
│   ├── vectorSaveTest.py    #   单独灌库脚本
│   ├── tools/               #   工具集（分句/OCR/表格预处理）
│   ├── apiTest.py           #   API 调用测试
│   ├── prompt_template.txt  #   Prompt 模板
│   ├── input/               #   PDF 输入目录
│   └── chromaDB/            #   向量数据库持久化目录
│
└── Server/                  # ★ Web 前端
    ├── app.py               #   Flask 应用
    ├── templates/           #   Jinja2 模板
    │   ├── base.html        #   基础布局 (导航栏/页脚/深色模式)
    │   ├── home.html        #   首页
    │   ├── chat.html        #   问答页
    │   └── library.html     #   资料库页
    ├── static/css/          #   样式
    └── data/                #   上传的文件存储
```

## 快速开始

### 1. 配置环境变量

复制 `.env.example` 为 `.env`，填写你的 API Key：

```bash
cp RagLangChainTest/.env.example RagLangChainTest/.env
```

关键配置项：

| 变量 | 说明 | 示例值 |
|---|---|---|
| `API_TYPE` | 模型类型 | `oneapi` 或 `openai` |
| `ONEAPI_API_BASE` | OneAPI 地址 | `http://localhost:3000/v1` |
| `ONEAPI_CHAT_API_KEY` | 对话模型 Key | `sk-xxx` |
| `ONEAPI_EMBEDDING_API_KEY` | Embedding 模型 Key | `sk-xxx` |
| `RAG_PORT` | RAG 服务端口 | `8012` |
| `MEMORY_ENABLED` | 对话历史记忆 | `true` 或 `false` |
| `RERANKER_ENABLED` | 重排序 | `true` 或 `false` |

### 2. 安装依赖

```bash
# RAG 服务
cd RagLangChainTest
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Web 服务
cd ../Server
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 灌库 — 将文档导入向量数据库

将 PDF 文件放入 `RagLangChainTest/input/`，然后运行灌库脚本：

```bash
cd RagLangChainTest
source venv/bin/activate
python vectorSaveTest.py
```

灌库前需在 `config.py` 或 `.env` 中配置：
- `API_TYPE` / `INPUT_PDF` / `TEXT_LANGUAGE`
- 对应的 API Key 和 Embedding 模型

### 4. 启动服务

```bash
# Linux
bash start.sh

# Windows
双击 start.bat
```

访问 **http://localhost:5000** 即可使用。

### 5. 停止服务

```bash
# Linux
bash stop.sh

# Windows
双击 stop.bat
```

## 使用指南

### 💬 问答页面

- 在对话框中输入问题，按 Enter 发送
- 回答支持 **Markdown** 和 **LaTeX 公式**
- 代码块自动语法高亮，支持一键复制
- 点击建议问题快速开始

### 📚 资料库

- 上传 PDF / TXT / Markdown / CSV 文件（最大 100 MB）
- 支持拖拽上传，实时进度条
- 上传后自动触发 RAG 索引
- 可按文件名搜索，支持删除文件

### 🌙 深色模式

点击导航栏右侧的太阳/月亮图标切换，设置持久化到本地。

## API 参考

### RAG 服务 (端口 8012)

**对话接口**
```bash
POST /v1/chat/completions
Content-Type: application/json

{
    "messages": [{"role": "user", "content": "你的问题"}],
    "stream": false
}
```

**上传文档**
```bash
POST /v1/documents/upload
Content-Type: multipart/form-data

file: @文档.pdf
language: "Chinese"
```

### Web 服务 (端口 5000)

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | 首页 |
| `GET` | `/chat` | 问答页面 |
| `GET` | `/library` | 资料库 |
| `POST` | `/chat/send` | 发送消息 |
| `POST` | `/upload` | 上传文件 |
| `POST` | `/delete` | 删除文件 |

## Python 脚本速查

| 脚本 | 功能 |
|---|---|
| `python vectorSaveTest.py` | 灌库 — 处理 PDF → 向量化 → 写入 ChromaDB |
| `python main.py` | 启动 RAG 服务（支持基础/记忆/重排序，通过.env切换） |
| `python apiTest.py` | 测试 RAG 接口 |

## 技术栈

- **框架：** LangChain + FastAPI + Flask
- **向量数据库：** ChromaDB
- **LLM 接入：** OpenAI / OneAPI（通义千问、智谱等）
- **前端：** 原生 HTML/CSS/JS、Prism.js、MathJax
- **文档处理：** PyMuPDF、PaddleOCR

---

> 详细 RAG 原理和基础概念见 [RagLangChainTest/README.md](RagLangChainTest/README.md)
