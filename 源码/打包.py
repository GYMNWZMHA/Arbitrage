# -*- coding: utf-8 -*-
"""打包脚本：把 启动器.py 打成单文件 exe（管理员权限、无控制台）。

需要先装 PyInstaller：
    C:\\Users\\HONOR\\AppData\\Local\\Python\\bin\\python.exe -m pip install pyinstaller
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
TPL = os.path.join(PROJ, "资源", "模板")
DIST = os.path.join(PROJ, "交付")
BUILD = os.path.join(HERE, "build")
NAME = "崩铁货币战争自动套利"


def main():
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("未安装 PyInstaller。请先执行：")
        print(f'  "{sys.executable}" -m pip install pyinstaller')
        return 2

    if not os.path.isdir(TPL):
        print(f"模板目录不存在：{TPL}")
        return 3
    os.makedirs(DIST, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile", "--noconsole", "--uac-admin",
        "--name", NAME,
        "--add-data", f"{TPL};资源/模板",
        "--distpath", DIST,
        "--workpath", BUILD,
        "--specpath", BUILD,
        os.path.join(HERE, "启动器.py"),
    ]
    print("执行：", " ".join(cmd))
    rc = subprocess.call(cmd)
    exe = os.path.join(DIST, NAME + ".exe")
    if rc == 0 and os.path.exists(exe):
        print(f"完成：{exe}  {os.path.getsize(exe) / 1024 / 1024:.1f} MB")
    else:
        print(f"打包失败，返回码 {rc}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
