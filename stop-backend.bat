@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "PORT=8000"
set "TITLE=FastAPI Admin - Backend"
set "FOUND=0"

rem 优先结束 start.bat 打开的窗口（同时清理 uvicorn --reload 父进程）
taskkill /FI "WINDOWTITLE eq %TITLE%*" /T /F >nul 2>&1
if not errorlevel 1 (
  set "FOUND=1"
  echo [backend] 已关闭标题为 "%TITLE%" 的命令行窗口。
)

rem 再按监听端口兜底清理（兼容直接运行 start-backend.bat 的情况，含 IPv6 监听）
for /f "tokens=1-5" %%a in ('netstat -ano ^| findstr /R /C:"LISTENING"') do (
  echo %%b | findstr /R /C:":%PORT%$" >nul
  if not errorlevel 1 (
    echo [backend] 发现监听端口 %PORT% 的进程 PID=%%e，正在结束...
    taskkill /PID %%e /T /F >nul 2>&1
    set "FOUND=1"
  )
)

rem 清理残留的 uvicorn 父进程
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*uvicorn*app.main:app*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

if "!FOUND!"=="0" (
  echo [backend] 未发现正在运行的 %PORT% 服务。
) else (
  echo [backend] 已停止。
)

endlocal
