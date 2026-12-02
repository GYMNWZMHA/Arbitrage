@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 崩铁货币战争 自动套利

echo ============================================
echo   崩铁货币战争 自动套利 - 启动
echo ============================================
echo.

set "PY_CMD="
where py >nul 2>nul && set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>nul && set "PY_CMD=python"
)
if not defined PY_CMD (
  if exist "C:\Users\%USERNAME%\AppData\Local\Python\bin\python.exe" set "PY_CMD=C:\Users\%USERNAME%\AppData\Local\Python\bin\python.exe"
)
if not defined PY_CMD (
  echo [错误] 没有找到 Python。
  echo 请先安装 Python 3.10 以上版本，安装时勾选 "Add Python to PATH"。
  echo 下载地址：https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

echo 使用解释器：%PY_CMD%
echo.

echo 检查依赖...
%PY_CMD% -c "import cv2, numpy, PIL" >nul 2>nul
if errorlevel 1 (
  echo 缺少依赖，正在安装：opencv-python numpy pillow pytesseract
  %PY_CMD% -m pip install --upgrade pip
  %PY_CMD% -m pip install opencv-python numpy pillow pytesseract
  if errorlevel 1 (
    echo.
    echo [错误] 依赖安装失败。可以手动执行：
    echo   %PY_CMD% -m pip install -r requirements.txt
    pause
    exit /b 1
  )
)
echo 依赖齐全。
echo.

echo 启动界面...
%PY_CMD% 启动器.py
if errorlevel 1 (
  echo.
  echo 程序异常退出，把上面的报错发到 Issue 里。
  pause
)
