# -*- coding: utf-8 -*-
"""0.2 秒节奏的复制测试 + 数字字形采集。

每次复制消耗 1 个完美投影仪，物品栏数量会依次减 1。
连做 10 次，个位数正好走完一轮（例如 56→46），把每个数字的渲染都采到。
相邻两次裁剪完全相同 ⇒ 这一次复制没生效。
"""
import ctypes
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import find_game, send_mouse, MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, \
    MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP  # noqa: E402
from probe_cleanup import force_foreground  # noqa: E402
from 采样 import check_fg  # noqa: E402

user32 = ctypes.windll.user32

COPY_FROM = (2950, 300)
COPY_TO = (2200, 1100)
DRAG_DUR = 0.20
GAP = 0.20

COUNT_BOX = (2890, 285, 3060, 365)   # 完美投影仪格子右下角的数量


def move_to(x, y):
    send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, x, y)


def drag(x0, y0, x1, y1, dur=DRAG_DUR, steps=8, hold=0.05):
    move_to(x0, y0)
    time.sleep(0.03)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    for i in range(1, steps + 1):
        k = i / steps
        move_to(int(x0 + (x1 - x0) * k), int(y0 + (y1 - y0) * k))
        time.sleep(dur / steps)
    send_mouse(MOUSEEVENTF_LEFTUP)


def main():
    out = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    os.makedirs(out, exist_ok=True)
    hwnd, title, r = find_game()
    prev_fg = user32.GetForegroundWindow()
    if not check_fg(hwnd):
        force_foreground(hwnd)
    if not check_fg(hwnd):
        print("无法取得前台")
        return 2

    def grab_count():
        _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
        x0, y0, x1, y1 = COUNT_BOX
        return arr[y0:y1, x0:x1].copy(), arr

    shot, full = grab_count()
    Image.fromarray(shot).save(os.path.join(out, "count-00.png"))
    prev = shot
    ok = 0
    t_start = time.time()
    for i in range(1, n + 1):
        if user32.GetForegroundWindow() != hwnd:
            print("失去前台，中止")
            break
        t0 = time.perf_counter()
        drag(*COPY_FROM, *COPY_TO)
        time.sleep(GAP)
        shot, full = grab_count()
        Image.fromarray(shot).save(os.path.join(out, f"count-{i:02d}.png"))
        d = int((np.abs(shot.astype(np.int16) - prev.astype(np.int16)).max(axis=2) > 12).sum())
        changed = d > 30
        ok += 1 if changed else 0
        print(f"  第 {i:2d} 次 变化像素 {d:6d} {'生效' if changed else '**没生效**'} "
              f"耗时 {(time.perf_counter() - t0) * 1000:.0f} ms")
        prev = shot
    total = time.time() - t_start
    print(f"共 {n} 次，生效 {ok} 次，总耗时 {total:.1f} s，平均 {total / max(n, 1):.2f} s/次")

    Image.fromarray(full).save(os.path.join(out, "after-all.png"))
    if prev_fg and prev_fg != hwnd:
        force_foreground(prev_fg)
    print(f"前台还原={user32.GetForegroundWindow() == prev_fg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
