# -*- coding: utf-8 -*-
"""拖拽复核：每次拖动后等 0.7 秒再抓帧，用各槽位区域的像素标准差判断有没有单位。"""
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import find_game  # noqa: E402
from probe_cleanup import force_foreground  # noqa: E402
from 采样 import check_fg  # noqa: E402
from 测区域与拖拽 import drag, BENCH_A  # noqa: E402

import ctypes
user32 = ctypes.windll.user32

ROW_Y = (1055, 1205)
SLOTS = [835, 1085, 1335, 1585, 1835, 2085]   # 后台区域六个槽位中心 x


def grab(hwnd, r):
    _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
    return arr


def occupancy(arr):
    out = []
    for cx in SLOTS:
        patch = arr[ROW_Y[0]:ROW_Y[1], cx - 60:cx + 60]
        out.append(round(float(patch.astype(np.float32).std()), 1))
    return out


def show(tag, arr, out):
    occ = occupancy(arr)
    marks = "".join("#" if v > 40 else "." for v in occ)
    print(f"  {tag:<6} 标准差 {occ}  占位图 {marks}")
    Image.fromarray(arr[ROW_Y[0] - 20:ROW_Y[1] + 20, 700:2200]).save(
        os.path.join(out, f"drag2-{tag}.png"))
    return occ


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    hwnd, title, r = find_game()
    prev_fg = user32.GetForegroundWindow()
    if not check_fg(hwnd):
        force_foreground(hwnd)
    if not check_fg(hwnd):
        print("无法取得前台")
        return 2

    print("== 拖拽复核（每次等 0.7s 再抓）==")
    a0 = grab(hwnd, r)
    show("原始", a0, out)

    drag(*BENCH_A, 1085, 1148)
    time.sleep(0.7)
    a1 = grab(hwnd, r)
    show("拖到2", a1, out)

    drag(1085, 1148, *BENCH_A)
    time.sleep(0.7)
    a2 = grab(hwnd, r)
    show("拖回", a2, out)

    if prev_fg and prev_fg != hwnd:
        force_foreground(prev_fg)
    print(f"前台还原={user32.GetForegroundWindow() == prev_fg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
