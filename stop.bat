@echo off
chcp 65001 >nul
setlocal

echo 正在停止后端与前端开发服务...
call "%~dp0stop-backend.bat"
call "%~dp0stop-frontend.bat"
echo 完成。

endlocal
