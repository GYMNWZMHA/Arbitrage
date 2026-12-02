# -*- coding: utf-8 -*-
"""探测：定位游戏窗口、物理像素尺寸、PrintWindow 与桌面 BitBlt 两种截图方式是否可用。

用法：python probe_capture.py [输出目录]
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys

import numpy as np
from PIL import Image

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

user32.SetProcessDPIAware()

PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


def enum_windows():
    rows = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if not buf.value:
            return True
        cbuf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cbuf, 256)
        r = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        rows.append((hwnd, cbuf.value, buf.value, r))
        return True

    user32.EnumWindows(cb, 0)
    return rows


def capture_printwindow(hwnd, w, h):
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    ok = user32.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)[:, :, :3]
    return ok, arr


def capture_desktop(x, y, w, h):
    hdc = user32.GetDC(0)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    gdi32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, SRCCOPY)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = w
    bmi.biHeight = -h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(0, hdc)
    return np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)[:, :, :3]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out_dir, exist_ok=True)
    print("物理屏幕:", user32.GetSystemMetrics(0), "x", user32.GetSystemMetrics(1))

    target = None
    for hwnd, cls, title, r in enum_windows():
        if "星穹铁道" in title or "StarRail" in title:
            target = (hwnd, cls, title, r)
            print(f"找到窗口 hwnd=0x{hwnd:X} class={cls} title={title} "
                  f"rect=({r.left},{r.top},{r.right},{r.bottom}) "
                  f"size={r.right-r.left}x{r.bottom-r.top}")
    if not target:
        print("未找到游戏窗口")
        return 1

    hwnd, cls, title, r = target
    w, h = r.right - r.left, r.bottom - r.top

    ok, arr = capture_printwindow(hwnd, w, h)
    print(f"PrintWindow 返回={ok} 尺寸={arr.shape} 均值={arr.mean():.2f} 标准差={arr.std():.2f}")
    Image.fromarray(arr).save(os.path.join(out_dir, "cap-printwindow.png"))

    arr2 = capture_desktop(r.left, r.top, w, h)
    print(f"桌面BitBlt 尺寸={arr2.shape} 均值={arr2.mean():.2f} 标准差={arr2.std():.2f}")
    Image.fromarray(arr2).save(os.path.join(out_dir, "cap-desktop.png"))

    fg = user32.GetForegroundWindow()
    print(f"当前前台 hwnd=0x{fg:X} 是否游戏={fg == hwnd}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
