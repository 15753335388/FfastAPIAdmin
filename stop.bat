@echo off
chcp 65001 >nul
setlocal

echo 正在停止后端、前端与 Celery worker 开发服务...
call "%~dp0stop-backend.bat"
call "%~dp0stop-frontend.bat"
call "%~dp0stop-worker.bat"
echo 完成。

endlocal
