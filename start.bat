@echo off
chcp 65001 >nul
:: ═══════════════════════════════════════════════════════════
:: 知源引擎 — 启动脚本 (Windows)
:: 同时启动 RAG 服务 (FastAPI, 端口 8012) 和 Web 服务 (Flask, 端口 5000)
:: ═══════════════════════════════════════════════════════════

setlocal enabledelayedexpansion
cd /d "%~dp0"
set "PROJECT_ROOT=%cd%"
set "RAG_LOG=%PROJECT_ROOT%\logs\rag.log"
set "SERVER_LOG=%PROJECT_ROOT%\logs\server.log"

if not exist "%PROJECT_ROOT%\logs\" mkdir "%PROJECT_ROOT%\logs"

:: ── 环境检测 ──
set "RAG_VENV=%PROJECT_ROOT%\RagLangChainTest\venv"
set "SERVER_VENV=%PROJECT_ROOT%\Server\venv"

if not exist "%RAG_VENV%\Scripts\activate.bat" (
    echo [错误] RAG 虚拟环境未找到: %RAG_VENV%
    echo   请先运行: cd RagLangChainTest ^&^& python -m venv venv ^&^& venv\Scripts\activate ^&^& pip install -r requirements.txt
    pause
    exit /b 1
)

if not exist "%SERVER_VENV%\Scripts\activate.bat" (
    echo [错误] Server 虚拟环境未找到: %SERVER_VENV%
    echo   请先运行: cd Server ^&^& python -m venv venv ^&^& venv\Scripts\activate ^&^& pip install -r requirements.txt
    pause
    exit /b 1
)

:: ── 清理旧进程 ──
echo [信息] 检查并清理旧进程...
call :stop_process 8012 "RAG 服务"
call :stop_process 5000 "Web 服务"

:: ── 启动 RAG 服务 ──
echo [启动] RAG 服务 (FastAPI) ...
start "RAG Service" /B cmd /c ""%RAG_VENV%\Scripts\activate.bat" ^&^& python -m uvicorn main:app --host 0.0.0.0 --port 8012 > "%RAG_LOG%" 2^>^&1"
set "RAG_PID=!ERRORLEVEL!"
echo   日志: %RAG_LOG%

:: ── 启动 Server (Flask) ──
echo [启动] Web 服务 (Flask) ...
start "Flask Server" /B cmd /c ""%SERVER_VENV%\Scripts\activate.bat" ^&^& cd /d "%PROJECT_ROOT%\Server" ^&^& python app.py > "%SERVER_LOG%" 2^>^&1"
echo   日志: %SERVER_LOG%

:: ── 等待就绪 ──
echo.
echo [等待] 服务启动中...
timeout /t 4 /nobreak >nul

echo.
echo ═══════════════════════════════════
echo  Web 界面:  http://localhost:5000
echo  RAG 接口:  http://localhost:8012
echo  停止命令:  stop.bat
echo ═══════════════════════════════════
echo.
echo 提示: 关闭此窗口不会停止服务，请运行 stop.bat 停止。
echo.
pause
exit /b 0

:: ── 工具函数: 按端口停止进程 ──
:stop_process
set "port=%~1"
set "label=%~2"
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%port% " ^| findstr LISTEN 2^>nul') do (
    taskkill /f /pid %%a >nul 2>nul
    echo   已停止 %label% (PID %%a, 端口 %port%)
)
exit /b 0
