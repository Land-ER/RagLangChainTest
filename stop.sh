#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
# 知源引擎 — 关闭脚本
# 停止 RAG 服务和 Web 服务
# ═══════════════════════════════════════════════════════════
set -euo pipefail

cd "$(dirname "$0")"
PROJECT_ROOT="$(pwd)"
PID_FILE="$PROJECT_ROOT/logs/.pids"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# ── 方式 1: 从 PID 文件停止 ──
if [ -f "$PID_FILE" ]; then
    echo -e "${YELLOW}从 PID 文件读取进程…${NC}"
    while IFS= read -r pid; do
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null && echo -e "  ${GREEN}已停止 PID $pid${NC}" || true
        else
            echo -e "  ${YELLOW}PID $pid 已不存在${NC}"
        fi
    done < "$PID_FILE"
    rm -f "$PID_FILE"
else
    echo -e "${YELLOW}未找到 PID 文件，尝试按端口查找进程…${NC}"
fi

# ── 方式 2: 按端口查找并停止（兜底）──
cleanup_by_port() {
    local port=$1 label=$2
    local pids
    pids=$(lsof -ti :"$port" 2>/dev/null || true)
    if [ -n "$pids" ]; then
        for pid in $pids; do
            kill "$pid" 2>/dev/null && echo -e "  ${GREEN}已停止 $label (PID $pid, 端口 $port)${NC}" || true
        done
    else
        echo -e "  ${YELLOW}$label (端口 $port) 未在运行${NC}"
    fi
}

cleanup_by_name() {
    local pattern=$1 label=$2
    local pids
    pids=$(pgrep -f "$pattern" 2>/dev/null || true)
    if [ -n "$pids" ]; then
        for pid in $pids; do
            kill "$pid" 2>/dev/null && echo -e "  ${GREEN}已停止 $label (PID $pid)${NC}" || true
        done
    fi
}

cleanup_by_port 8012 "RAG 服务"
cleanup_by_port 5000 "Web 服务"

# 额外清理残留的 uvicorn / flask 进程
cleanup_by_name "uvicorn main:app" "RAG 服务(uvicorn)"
cleanup_by_name "python app.py" "Web 服务(flask)"

echo -e "${GREEN}✓ 所有服务已停止${NC}"
