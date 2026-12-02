# -*- coding: utf-8 -*-
"""分析样品帧：定位三张卡的文字区与价格数字区，输出候选文本框，供裁模板。"""
import os
import sys

import cv2
import numpy as np

DIR = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\样本"


def white_mask(img_bgr, th=195):
    mn = img_bgr.min(axis=2)
    return ((mn > th) * 255).astype(np.uint8)


def text_boxes(frame, y0, y1, x0, x1, th=195, min_w=8, min_h=18):
    band = frame[y0:y1, x0:x1]
    m = white_mask(band, th)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if w >= min_w and h >= min_h and area > 60:
            out.append((x0 + x, y0 + y, w, h, area))
    out.sort(key=lambda b: b[0])
    return out


def main():
    frame_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DIR, "shot-004.png")
    img = cv2.imdecode(np.fromfile(frame_path, dtype=np.uint8), cv2.IMREAD_COLOR)
    print("帧:", os.path.basename(frame_path), img.shape)
    boxes = text_boxes(img, 615, 715, 820, 2120)
    for b in boxes:
        print(f"  盒子 x={b[0]:4d} y={b[1]:4d} w={b[2]:3d} h={b[3]:3d} 面积={b[4]}")

    # 把整条名称带打出来，方便对照
    band = img[600:730, 820:2120]
    cv2.imencode(".png", band)[1].tofile(os.path.join(DIR, "_band-check.png"))
    mask = white_mask(band)
    cv2.imencode(".png", mask)[1].tofile(os.path.join(DIR, "_band-mask.png"))
    print("已存 _band-check.png / _band-mask.png")


if __name__ == "__main__":
    main()
