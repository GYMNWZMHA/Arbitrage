# -*- coding: utf-8 -*-
"""收尾：关闭商店面板、把前台还给原窗口（DSH）。"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import find_game, click  # noqa: E402

user32 = ctypes.windll.user32


def force_foreground(hwnd):
    """绕过前台锁：模拟一次 ALT 键后 SetForegroundWindow。"""
    VK_MENU = 0x12
    user32.keybd_event(VK_MENU, 0, 0, 0)
    user32.keybd_event(VK_MENU, 0, 2, 0)
    user32.ShowWindow(hwnd, 9)
    ok = user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    return ok, user32.GetForegroundWindow() == hwnd


def main():
    out = sys.argv[1]
    hwnd, title, r = find_game()
    prev_open = Image.open(os.path.join(out, "g-after-click400440.png"))
    prev_open = np.array(prev_open.convert("RGB"))
    print(f"游戏 hwnd=0x{hwnd:X} 当前前台={'游戏' if user32.GetForegroundWindow() == hwnd else '其他'}")

    if user32.GetForegroundWindow() != hwnd:
        force_foreground(hwnd)

    click(400, 440)
    time.sleep(1.3)
    _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
    Image.fromarray(arr).save(os.path.join(out, "g-after-close.png"))
    d = np.abs(arr.astype(np.int16) - prev_open.astype(np.int16)).max(axis=2)
    print(f"关闭后与开面板帧差异 {int((d > 20).sum())} 像素 ({(d > 20).mean()*100:.2f}%)")

    for cand in [h for h in range(0)]:
        pass
    # 找回 DSH 窗口
    target = None

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, lp):
        nonlocal target
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cls, 256)
        if cls.value == "Chrome_WidgetWin_1" and user32.IsWindowVisible(h):
            n = user32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, buf, n + 1)
            if "DeepSeek Harness" in buf.value:
                target = h
        return True

    user32.EnumWindows(cb, 0)
    if target:
        ok, done = force_foreground(target)
        print(f"归还前台 hwnd=0x{target:X} SetForegroundWindow={ok} 生效={done} 当前前台=0x{user32.GetForegroundWindow():X}")
    else:
        print("未找到 DSH 窗口")
    return 0


if __name__ == "__main__":
    sys.exit(main())
