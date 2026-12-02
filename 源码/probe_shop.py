# -*- coding: utf-8 -*-
"""探测：把游戏切到前台、点一下用户给的商店图标坐标，抓前后两帧。

安全约束：
- 只认 class=UnityWndClass 且标题含「星穹铁道」的窗口；
- 点击前断言 GetForegroundWindow 就是游戏窗口，否则不点；
- 结束后把原前台窗口（DSH）还给前台。
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()
SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def send_mouse(flags, x=None, y=None):
    i = INPUT()
    i.type = 0
    i.mi.dwFlags = flags
    if x is not None:
        i.mi.dx = int(x * 65535 / (SW - 1))
        i.mi.dy = int(y * 65535 / (SH - 1))
    if user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT)) != 1:
        raise RuntimeError("SendInput 失败")


def click(x, y, hold=0.06):
    send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, x, y)
    time.sleep(0.08)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    send_mouse(MOUSEEVENTF_LEFTUP)


def find_game():
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value == "UnityWndClass" and "星穹铁道" in buf.value:
            r = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            found.append((hwnd, buf.value, r))
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        raise SystemExit("找不到 Unity 游戏窗口")
    return found[0]


def grab(hwnd, r):
    _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
    return arr


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    hwnd, title, r = find_game()
    print(f"游戏 hwnd=0x{hwnd:X} {title} rect=({r.left},{r.top},{r.right},{r.bottom})")

    prev_fg = user32.GetForegroundWindow()
    print(f"原前台=0x{prev_fg:X}")

    user32.ShowWindow(hwnd, 9)          # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(1.0)
    fg = user32.GetForegroundWindow()
    print(f"切换后前台=0x{fg:X} 是游戏={fg == hwnd}")
    if fg != hwnd:
        print("游戏未取得前台，放弃点击")
        return 2

    before = grab(hwnd, r)
    Image.fromarray(before).save(os.path.join(out, "g-before.png"))

    click(400, 440)
    time.sleep(1.3)
    after = grab(hwnd, r)
    Image.fromarray(after).save(os.path.join(out, "g-after-click400440.png"))

    import numpy as np
    d = np.abs(after.astype(np.int16) - before.astype(np.int16)).max(axis=2)
    print(f"变化像素 {int((d > 20).sum())} / {d.size}")

    # 归还前台
    if prev_fg and prev_fg != hwnd:
        user32.SetForegroundWindow(prev_fg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
