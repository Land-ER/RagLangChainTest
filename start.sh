#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
# 知源引擎 — 启动脚本
# 同时启动 RAG 服务 (FastAPI, 端口 8012) 和 Web 服务 (Flask, 端口 5000)
# RAG 功能模式通过 .env 中的 MEMORY_ENABLED / RERANKER_ENABLED 切换
# ═══════════════════════════════════════════════════════════
set -euo pipefail

cd "$(dirname "$0")"
PROJECT_ROOT="$(pwd)"
RAG_LOG="$PROJECT_ROOT/logs/rag.log"
SERVER_LOG="$PROJECT_ROOT/logs/server.log"
PID_FILE="$PROJECT_ROOT/logs/.pids"

# 颜色
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

mkdir -p "$PROJECT_ROOT/logs"

# ── 环境检测 ──
RAG_VENV="$PROJECT_ROOT/RagLangChainTest/venv"
SERVER_VENV="$PROJECT_ROOT/Server/venv"

if [ ! -d "$RAG_VENV" ]; then
    echo -e "${RED}✗ RAG 虚拟环境未找到: $RAG_VENV${NC}"
    echo "  请先运行: cd RagLangChainTest && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

if [ ! -d "$SERVER_VENV" ]; then
    echo -e "${RED}✗ Server 虚拟环境未找到: $SERVER_VENV${NC}"
    echo "  请先运行: cd Server && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# ── 清理旧进程 ──
if [ -f "$PID_FILE" ]; then
    echo -e "${YELLOW}检测到上次运行的 PID 文件，正在清理旧进程…${NC}"
    while IFS= read -r pid; do
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null && echo "  已停止旧进程 PID $pid"
        fi
    done < "$PID_FILE"
    rm -f "$PID_FILE"
fi

# ── 启动 RAG 服务 ──
echo -e "${GREEN}启动 RAG 服务 (FastAPI)…${NC}"
source "$RAG_VENV/bin/activate"
cd "$PROJECT_ROOT/RagLangChainTest"
nohup python -m uvicorn main:app --host 0.0.0.0 --port 8012 > "$RAG_LOG" 2>&1 &
cd "$PROJECT_ROOT"
RAG_PID=$!
deactivate
echo "$RAG_PID" > "$PID_FILE"
echo "  PID: $RAG_PID  → 日志: $RAG_LOG"

# ── 启动 Server (Flask) ──
echo -e "${GREEN}启动 Web 服务 (Flask)…${NC}"
source "$SERVER_VENV/bin/activate"
cd "$PROJECT_ROOT/Server"
nohup python app.py > "$SERVER_LOG" 2>&1 &
SERVER_PID=$!
deactivate
cd "$PROJECT_ROOT"
echo "$SERVER_PID" >> "$PID_FILE"
echo "  PID: $SERVER_PID  → 日志: $SERVER_LOG"

# ── 等待就绪 ──
echo ""
echo -e "${YELLOW}等待服务就绪…${NC}"
sleep 3

# 检测 RAG 服务
if kill -0 "$RAG_PID" 2>/dev/null; then
    echo -e "${GREEN}✓ RAG 服务    运行中  (PID $RAG_PID)  http://localhost:8012${NC}"
else
    echo -e "${RED}✗ RAG 服务启动失败，查看日志: $RAG_LOG${NC}"
fi

# 检测 Server
if kill -0 "$SERVER_PID" 2>/dev/null; then
    echo -e "${GREEN}✓ Web 服务    运行中  (PID $SERVER_PID)  http://localhost:5000${NC}"
else
    echo -e "${RED}✗ Web 服务启动失败，查看日志: $SERVER_LOG${NC}"
fi

echo ""
echo -e "${GREEN}═══════════════════════════════════╕${NC}"
echo -e "${GREEN}  Web 界面:  http://localhost:5000   ${NC}"
echo -e "${GREEN}  RAG 接口:  http://localhost:8012   ${NC}"
echo -e "${GREEN}  停止命令:  bash stop.sh            ${NC}"
echo -e "${GREEN}╘══════════════════════════════════╛${NC}"
