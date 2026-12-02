# -*- coding: utf-8 -*-
"""从购买阶段的金币流水里采金币字体（深色字、比数量字体大一号）。

每次购买扣 9，采到的 20 帧数值由流水图逐帧核对后写死在 SEQ 里。
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 数字工具 as T  # noqa: E402

SEQ = ["1928", "1919", "1910", "1901", "1892", "1883", "1874", "1934", "1925", "1916",
       "1907", "1898", "1889", "1880", "1871", "1862", "1853", "1844", "1835", "1826"]
CANVAS = (44, 34)


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def dark_boxes(img, th=110, hmin=28, hmax=46, wmin=10, wmax=32):
    m = ((img.max(axis=2) < th) * 255).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if hmin <= h <= hmax and wmin <= w <= wmax and a > 100:
            boxes.append((x, y, w, h))
    boxes.sort()
    return boxes


def norm(img, box):
    x, y, w, h = box
    g = img[y:y + h, x:x + w]
    if g.ndim == 3:
        g = g.max(axis=2)
    nh = CANVAS[1]
    nw = max(1, int(round(w * nh / h)))
    g = cv2.resize(g, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((CANVAS[1], CANVAS[0]), dtype=np.uint8)
    nw = min(nw, CANVAS[0] - 4)
    canvas[:, 4:4 + nw] = g[:, :nw]
    return canvas


def main():
    d = sys.argv[1]
    fs = sorted(glob.glob(os.path.join(d, "金币*.png")))
    print(f"{len(fs)} 帧")
    samples = {str(i): [] for i in range(10)}
    for f, label in zip(fs, SEQ):
        img = load(f)
        boxes = dark_boxes(img)
        if len(boxes) > len(label):
            boxes = boxes[-len(label):]
        if len(boxes) != len(label):
            print(f"  {os.path.basename(f)} 期望 {label} 切出 {len(boxes)} 块，跳过")
            continue
        for b, ch in zip(boxes, label):
            samples[ch].append(norm(img, b))

    for digit, arrs in samples.items():
        if not arrs:
            print(f"  {digit} 未采到")
            continue
        tpl = np.clip(np.stack([a.astype(np.float32) for a in arrs]).mean(axis=0), 0, 255).astype(np.uint8)
        p = os.path.join(T.TPL_DIR, f"金币数字_{digit}.png")
        cv2.imencode(".png", tpl)[1].tofile(p)
        print(f"  {digit}: {len(arrs)} 个样本 -> {p}")


if __name__ == "__main__":
    main()
