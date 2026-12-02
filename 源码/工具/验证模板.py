# -*- coding: utf-8 -*-
"""验证名称模板在全部样品帧上的区分度。"""
import glob
import os

import cv2
import numpy as np

DIR = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\样本"
TPL = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\模板"
BARS = [(875, 1195), (1275, 1595), (1680, 2000)]
SEARCH = (630, 706)


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def white_mask(img, th=190):
    return ((img.min(axis=2) > th) * 255).astype(np.float32)


def score(region_bgr, tpl_mask):
    r = white_mask(region_bgr)
    h, w = tpl_mask.shape
    if r.shape[0] < h or r.shape[1] < w:
        return -1, (0, 0)
    res = cv2.matchTemplate(r, tpl_mask, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    return float(mx), loc


def main():
    names = ["完美投影仪", "员工投影仪", "追逐星辰"]
    tpls = {n: white_mask(load(os.path.join(TPL, f"名称_{n}.png"))) for n in names}

    files = sorted(glob.glob(os.path.join(DIR, "shot-*.png")))
    print(f"{'帧':<10}", end="")
    for c in range(3):
        print(f"| 卡{c+1}: 完美 / 员工 / 追逐  ", end="")
    print()
    for f in files:
        img = load(f)
        line = f"{os.path.basename(f)[5:8]:<10}"
        for c, (x0, x1) in enumerate(BARS):
            reg = img[SEARCH[0]:SEARCH[1], x0:x1 - 60]
            vals = []
            for n in names:
                s, _ = score(reg, tpls[n])
                vals.append(s)
            line += "| {:.2f} {:.2f} {:.2f} ".format(*vals)
        print(line)


if __name__ == "__main__":
    main()
