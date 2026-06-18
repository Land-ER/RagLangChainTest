@echo off
chcp 65001 >nul
:: ═══════════════════════════════════════════════════════════
:: 知源引擎 — 关闭脚本 (Windows)
:: 停止 RAG 服务和 Web 服务
:: ═══════════════════════════════════════════════════════════

cd /d "%~dp0"
set "PROJECT_ROOT=%cd%"

echo [信息] 正在停止知源引擎服务...

:: ── 按端口停止 ──
echo.
echo [RAG 服务] 查找端口 8012 ...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8012 " ^| findstr LISTEN 2^>nul') do (
    taskkill /f /pid %%a >nul 2>nul && echo   ✓ 已停止 RAG 服务 (PID %%a)
)
if errorlevel 1 echo   - 未找到运行中的 RAG 服务

echo [Web 服务] 查找端口 5000 ...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5000 " ^| findstr LISTEN 2^>nul') do (
    taskkill /f /pid %%a >nul 2>nul && echo   ✓ 已停止 Web 服务 (PID %%a)
)
if errorlevel 1 echo   - 未找到运行中的 Web 服务

:: ── 补充清理: 按进程名停止 ──
echo.
echo [清理] 检查残留进程...
taskkill /f /im "uvicorn.exe" >nul 2>nul && echo   ✓ 已清理 uvicorn 进程
taskkill /f /im "flask.exe" >nul 2>nul && echo   ✓ 已清理 flask 进程

echo.
echo ✓ 所有服务已停止
echo.
pause
exit /b 0
