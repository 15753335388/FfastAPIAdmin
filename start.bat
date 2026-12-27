@echo off
chcp 65001 >nul
setlocal

echo 正在启动后端与前端开发服务（已运行则重启）...
rem 先关闭此前由 start.bat 打开的旧窗口，避免残留；未运行时为空操作
call "%~dp0stop-backend.bat" >nul
call "%~dp0stop-frontend.bat" >nul

start "FastAPI Admin - Backend" cmd /k ""%~dp0start-backend.bat""
start "FastAPI Admin - Frontend" cmd /k ""%~dp0start-frontend.bat""

echo 后端: http://127.0.0.1:8000  (Swagger: http://127.0.0.1:8000/docs)
echo 前端: http://localhost:5173
echo 关闭对应的命令行窗口即可停止服务。

endlocal
