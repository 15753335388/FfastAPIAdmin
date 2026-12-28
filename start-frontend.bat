@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "PORT=5173"

cd /d "%~dp0frontend"

rem 清理 Vite 命令锁记录指向的旧进程（Vite 8 会在启动时校验该锁）
if exist "node_modules\.vite\lock" (
  powershell -NoProfile -Command "Get-ChildItem 'node_modules\.vite\lock' -Filter *.json | ForEach-Object { try { $r = Get-Content $_.FullName -Raw | ConvertFrom-Json; if ($r.pid) { taskkill /PID $r.pid /T /F 2>$null | Out-Null } } catch {} }" >nul 2>&1
)

rem 服务已运行时先停止再启动；未运行时直接启动
set "FOUND=0"
for /f "tokens=1-5" %%a in ('netstat -ano ^| findstr /R /C:"LISTENING"') do (
  echo %%b | findstr /R /C:":%PORT%$" >nul
  if not errorlevel 1 (
    if not "%%e"=="0" (
      if "!FOUND!"=="0" echo [frontend] 检测到服务正在运行（PID=%%e），正在重启...
      set "FOUND=1"
      taskkill /PID %%e /T /F >nul 2>&1
    )
  )
)

if "!FOUND!"=="1" (
  rem 等待端口释放，最多约 10 秒
  for /L %%i in (1,1,20) do (
    netstat -ano | findstr /R /C:"LISTENING" | findstr /R /C:":%PORT%$" >nul
    if errorlevel 1 goto :stopped
    ping -n 2 127.0.0.1 >nul
  )
  echo [frontend] 端口 %PORT% 仍被占用，请检查进程后重试。
  exit /b 1
)

:stopped
echo [frontend] 启动地址: http://localhost:5173
call pnpm dev

endlocal
