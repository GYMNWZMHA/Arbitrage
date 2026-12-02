@echo off
chcp 65001 >nul
echo 正在打包，请稍候……
"C:\Users\HONOR\AppData\Local\Python\bin\python.exe" "%~dp0打包.py"
echo.
pause
