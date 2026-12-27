@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "PORT=8000"

cd /d "%~dp0backend"

set "PYENV=D:\devSoftware\anaconda3\envs\py3.11\python.exe"
if exist "%PYENV%" (
  set "PY=%PYENV%"
) else (
  set "PY=python"
)

rem 服务已运行时先停止再启动；未运行时直接启动
set "FOUND=0"
for /f "tokens=1-5" %%a in ('netstat -ano ^| findstr /R /C:"LISTENING"') do (
  echo %%b | findstr /R /C:":%PORT%$" >nul
  if not errorlevel 1 (
    if not "%%e"=="0" (
      if "!FOUND!"=="0" echo [backend] 检测到服务正在运行（PID=%%e），正在重启...
      set "FOUND=1"
      taskkill /PID %%e /T /F >nul 2>&1
    )
  )
)

if "!FOUND!"=="1" (
  rem 清理 uvicorn --reload 父进程，防止其自动拉起子进程
  powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*uvicorn*app.main:app*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

  rem 等待端口释放，最多约 10 秒
  for /L %%i in (1,1,20) do (
    netstat -ano | findstr /R /C:"LISTENING" | findstr /R /C:":%PORT%$" >nul
    if errorlevel 1 goto :stopped
    ping -n 2 127.0.0.1 >nul
  )
  echo [backend] 端口 %PORT% 仍被占用，请检查进程后重试。
  exit /b 1
)

:stopped
echo [backend] 使用解释器: %PY%
echo [backend] 启动地址: http://127.0.0.1:8000  (Swagger: http://127.0.0.1:8000/docs)
"%PY%" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

endlocal
