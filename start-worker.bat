@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "TITLE=FastAPI Admin - Worker"

cd /d "%~dp0backend"

set "PYENV=D:\devSoftware\anaconda3\envs\py3.11\python.exe"
if exist "%PYENV%" (
  set "PY=%PYENV%"
) else (
  set "PY=python"
)

rem 已运行时先停止再启动（只匹配 python 进程，避免误伤 PowerShell 自身）
set "FOUND=0"
for /f "usebackq" %%p in (`powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*celery*app.worker.celery_app*' } | Select-Object -ExpandProperty ProcessId"`) do (
  if not "%%p"=="" (
    if "!FOUND!"=="0" echo [worker] 检测到 Celery worker 正在运行（PID=%%p），正在重启...
    set "FOUND=1"
    taskkill /PID %%p /T /F >nul 2>&1
  )
)
if "!FOUND!"=="1" ping -n 2 127.0.0.1 >nul

echo [worker] 使用解释器: %PY%
echo [worker] 需本机 RabbitMQ 已启动（127.0.0.1:5672）；未启动时日志会持续尝试重连。
"%PY%" -m celery -A app.worker.celery_app:celery_app worker --loglevel=INFO --pool=solo

endlocal
