@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "TITLE=FastAPI Admin - Worker"
set "FOUND=0"

rem 按命令行查找并结束 worker 进程（只匹配 python 进程，避免误伤 PowerShell 自身）
for /f "usebackq" %%p in (`powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*celery*app.worker.celery_app*' } | Select-Object -ExpandProperty ProcessId"`) do (
  if not "%%p"=="" (
    echo [worker] 发现 Celery worker 进程 PID=%%p，正在结束...
    taskkill /PID %%p /T /F >nul 2>&1
    set "FOUND=1"
  )
)

rem 关闭 start.bat 打开的 worker 命令行窗口（taskkill 无匹配时也返回 0，故不据此判断结果）
taskkill /FI "WINDOWTITLE eq %TITLE%*" /T /F >nul 2>&1

if "!FOUND!"=="0" (
  echo [worker] 未发现正在运行的 Celery worker。
) else (
  echo [worker] 已停止。
)

endlocal
