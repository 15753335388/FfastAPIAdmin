@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "PORT=5173"
set "TITLE=FastAPI Admin - Frontend"
set "FOUND=0"

rem 优先结束 start.bat 打开的窗口（同时清理 pnpm / node 子进程）
taskkill /FI "WINDOWTITLE eq %TITLE%*" /T /F >nul 2>&1
if not errorlevel 1 (
  set "FOUND=1"
  echo [frontend] 已关闭标题为 "%TITLE%" 的命令行窗口。
)

rem 按 Vite 命令锁记录清理进程（兼容非 start.bat 启动的情况）
if exist "%~dp0frontend\node_modules\.vite\lock" (
  powershell -NoProfile -Command "Get-ChildItem '%~dp0frontend\node_modules\.vite\lock' -Filter *.json | ForEach-Object { try { $r = Get-Content $_.FullName -Raw | ConvertFrom-Json; if ($r.pid) { taskkill /PID $r.pid /T /F 2>$null | Out-Null } } catch {} }" >nul 2>&1
)

rem 再按监听端口兜底清理（含 IPv6 监听，如 [::1]:5173）
for /f "tokens=1-5" %%a in ('netstat -ano ^| findstr /R /C:"LISTENING"') do (
  echo %%b | findstr /R /C:":%PORT%$" >nul
  if not errorlevel 1 (
    echo [frontend] 发现监听端口 %PORT% 的进程 PID=%%e，正在结束...
    taskkill /PID %%e /T /F >nul 2>&1
    set "FOUND=1"
  )
)

if "!FOUND!"=="0" (
  echo [frontend] 未发现正在运行的 %PORT% 服务。
) else (
  echo [frontend] 已停止。
)

endlocal
