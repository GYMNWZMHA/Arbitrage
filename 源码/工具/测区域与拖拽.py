# -*- coding: utf-8 -*-
"""一次跑两个试验：
  A. 拖拽是否被游戏识别（零成本：把后台区域的角色在空格间搬动再搬回）
  B. 判稳区域缩小到「单个商品的图标+描述」后，动画结束时刻是否更早

判稳指标对比（同一批帧上算）：
  strip   三张卡名称带整条的白字掩膜差
  cards   三张卡（图标+名称）各自白字掩膜差之和
  raw     三张卡（图标+名称）原始像素差之和
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import find_game, click, send_mouse, MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, \
    MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP  # noqa: E402
from probe_cleanup import force_foreground  # noqa: E402
from 采样 import check_fg  # noqa: E402

user32 = ctypes.windll.user32

BENCH_A = (851, 1148)     # 后台区域第一个角色
BENCH_B = (1446, 1148)    # 后台区域空位
SHOP_TOGGLE = (400, 440)
REFRESH = (1446, 850)

# 抓帧区域：覆盖三张卡（比整屏小得多）
SCAN = (840, 280, 2020, 830)
SX, SY = SCAN[0], SCAN[1]

STRIP = (860 - SX, 630 - SY, 2010 - SX, 706 - SY)
CARD_BOXES = [(875 - SX, 300 - SY, 1195 - SX, 820 - SY),
              (1275 - SX, 300 - SY, 1595 - SX, 820 - SY),
              (1680 - SX, 300 - SY, 2000 - SX, 820 - SY)]


def move_to(x, y):
    send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, x, y)


def drag(x0, y0, x1, y1, steps=14, dur=0.40, hold=0.10):
    move_to(x0, y0)
    time.sleep(0.12)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    for i in range(1, steps + 1):
        k = i / steps
        move_to(int(x0 + (x1 - x0) * k), int(y0 + (y1 - y0) * k))
        time.sleep(dur / steps)
    time.sleep(0.12)
    send_mouse(MOUSEEVENTF_LEFTUP)
    time.sleep(0.05)


def grab_full(hwnd, r):
    _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
    return arr


def mask(a):
    return a.min(axis=2) > 190


def metrics(prev, cur):
    ps, cs = mask(prev[STRIP[1]:STRIP[3], STRIP[0]:STRIP[2]]), mask(cur[STRIP[1]:STRIP[3], STRIP[0]:STRIP[2]])
    strip = int(np.logical_xor(ps, cs).sum())
    cards = 0
    raw = 0
    for x0, y0, x1, y1 in CARD_BOXES:
        a, b = prev[y0:y1, x0:x1], cur[y0:y1, x0:x1]
        cards += int(np.logical_xor(mask(a), mask(b)).sum())
        raw += int((np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > 25).sum())
    return strip, cards, raw


def settle_time(series, thresh, start_idx=1):
    """最后一次超过阈值之后的时刻（毫秒）。"""
    last = 0
    for t, v in series[start_idx:]:
        if v >= thresh:
            last = t
    return last


def test_drag(hwnd, r, out):
    print("== A. 拖拽测试 ==")
    before = grab_full(hwnd, r)
    Image.fromarray(before).save(os.path.join(out, "drag-before.png"))

    drag(*BENCH_A, *BENCH_B)
    a1 = grab_full(hwnd, r)
    Image.fromarray(a1).save(os.path.join(out, "drag-after.png"))
    d = int((np.abs(a1.astype(np.int16) - before.astype(np.int16)).max(axis=2) > 25).sum())
    print(f"  拖拽后画面变化像素 {d}")

    drag(*BENCH_B, *BENCH_A)
    a2 = grab_full(hwnd, r)
    Image.fromarray(a2).save(os.path.join(out, "drag-back.png"))
    d2 = int((np.abs(a2.astype(np.int16) - before.astype(np.int16)).max(axis=2) > 25).sum())
    print(f"  拖回后与原图差异像素 {d2}")
    return a1, a2


def test_settle(hwnd, r, out, cycles=6):
    print("== B. 判稳区域对比 ==")
    click(*SHOP_TOGGLE)
    time.sleep(1.4)
    print(f"  {'轮次':<4} {'strip':>7} {'cards':>7} {'raw':>7}   帧数")
    agg = {"strip": [], "cards": [], "raw": []}
    for k in range(cycles):
        click(*REFRESH)
        t0 = time.perf_counter()
        series = []
        prev = None
        while time.perf_counter() - t0 < 1.9:
            _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
            cur = arr[SY:SCAN[3], SX:SCAN[2]]
            t = int((time.perf_counter() - t0) * 1000)
            if prev is not None:
                series.append((t,) + metrics(prev, cur))
            prev = cur
        ts = settle_time([(t, s) for t, s, c, rw in series], 300)
        tc = settle_time([(t, c) for t, s, c, rw in series], 300)
        tr = settle_time([(t, rw) for t, s, c, rw in series], 3000)
        agg["strip"].append(ts)
        agg["cards"].append(tc)
        agg["raw"].append(tr)
        print(f"  {k + 1:<4} {ts:>7} {tc:>7} {tr:>7}   {len(series)}")
        Image.fromarray(arr).save(os.path.join(out, f"settle-{k + 1}.png"))
    for key, vals in agg.items():
        print(f"  {key} 平均 {sum(vals) / len(vals):.0f} ms  最大 {max(vals)} ms")
    return agg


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

    test_drag(hwnd, r, out)
    test_settle(hwnd, r, out)

    if check_fg(hwnd):
        click(*SHOP_TOGGLE)
        time.sleep(0.8)
    if prev_fg and prev_fg != hwnd:
        force_foreground(prev_fg)
    print(f"前台还原={user32.GetForegroundWindow() == prev_fg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
