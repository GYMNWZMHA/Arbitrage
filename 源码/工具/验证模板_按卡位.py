# -*- coding: utf-8 -*-
"""验证：按卡位分开的模板，分数是否干净分离。"""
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


def main():
    tpls = {}
    for c in range(3):
        for n in ("完美投影仪", "员工投影仪"):
            p = os.path.join(TPL, f"名称_{n}_卡{c+1}.png")
            tpls[(n, c)] = white_mask(load(p))

    print(f"{'帧':<6}| 卡1 完美/员工 | 卡2 完美/员工 | 卡3 完美/员工")
    for f in sorted(glob.glob(os.path.join(DIR, "shot-*.png"))):
        img = load(f)
        line = f"{os.path.basename(f)[5:8]:<6}"
        for c, (x0, x1) in enumerate(BARS):
            reg = img[SEARCH[0]:SEARCH[1], x0:x1 - 60]
            r = white_mask(reg)
            a = cv2.matchTemplate(r, tpls[("完美投影仪", c)], cv2.TM_CCOEFF_NORMED).max()
            b = cv2.matchTemplate(r, tpls[("员工投影仪", c)], cv2.TM_CCOEFF_NORMED).max()
            line += "| {:.3f} {:.3f} ".format(a, b)
        print(line)


if __name__ == "__main__":
    main()
