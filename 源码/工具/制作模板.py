# -*- coding: utf-8 -*-
"""从样品帧裁出名称模板与价格数字模板。

用法：
  python 制作模板.py 帧路径 卡号(0/1/2) 输出名
  python 制作模板.py --digit 帧路径 卡号 数字 输出名
"""
import os
import sys

import cv2
import numpy as np

TPL_DIR = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\模板"
BARS = [(875, 1195), (1275, 1595), (1680, 2000)]  # 三张轮换卡名称条左右边界
NAME_Y = (636, 700)
PRICE_Y = (640, 696)


def load(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def save(path, img):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cv2.imencode(".png", img)[1].tofile(path)


def white_mask(img, th=190):
    return ((img.min(axis=2) > th) * 255).astype(np.uint8)


def trim(img, pad=2, th=190):
    m = white_mask(img, th)
    ys, xs = np.where(m > 0)
    if len(xs) == 0:
        raise SystemExit("区域内没有白色文字像素")
    x0, x1 = xs.min() - pad, xs.max() + pad + 1
    y0, y1 = ys.min() - pad, ys.max() + pad + 1
    x0, y0 = max(0, x0), max(0, y0)
    return img[y0:y1, x0:x1], (x0, y0)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--digit":
        _, path, card, digit, name = args
        img = load(path)
        x0, x1 = BARS[int(card)]
        y0, y1 = PRICE_Y
        # 价格数字右对齐在条右侧，取右边 110px
        crop = img[y0:y1, x1 - 110:x1 - 4]
        tpl, off = trim(crop, pad=3)
        out = os.path.join(TPL_DIR, f"价格_{name}.png")
        save(out, tpl)
        print(f"{out} 尺寸={tpl.shape[1]}x{tpl.shape[0]} 裁剪原点=({x1-110+off[0]},{y0+off[1]})")
        return

    path, card, name = args
    img = load(path)
    x0, x1 = BARS[int(card)]
    y0, y1 = NAME_Y
    crop = img[y0:y1, x0 + 4:x0 + 240]
    tpl, off = trim(crop, pad=2)
    out = os.path.join(TPL_DIR, f"名称_{name}.png")
    save(out, tpl)
    print(f"{out} 尺寸={tpl.shape[1]}x{tpl.shape[0]} 裁剪原点=({x0+4+off[0]},{y0+off[1]})")


if __name__ == "__main__":
    main()
