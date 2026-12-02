# -*- coding: utf-8 -*-
"""量一次运行里备战席的占位情况：给出被占用格子的中心 x。"""
import os
import sys

import numpy as np
from PIL import Image

d = sys.argv[1] if len(sys.argv) > 1 else r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\运行日志"
Y0, Y1 = 1545, 1705
X0, X1 = 400, 2600


def segments(arr):
    band = arr[Y0:Y1, X0:X1].astype(np.float32)
    prof = band.std(axis=(0, 2))          # 每一列的跨行标准差，单位卡牌区明显更高
    hot = prof > 28
    segs = []
    start = None
    for i, v in enumerate(hot):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > 60:
                segs.append((X0 + start, X0 + i, X0 + (start + i) // 2))
            start = None
    if start is not None and len(hot) - start > 60:
        segs.append((X0 + start, X0 + len(hot), X0 + (start + len(hot)) // 2))
    return segs


for name in sorted(os.listdir(d)):
    if not name.endswith(".png") or name.startswith("_"):
        continue
    arr = np.array(Image.open(os.path.join(d, name)).convert("RGB"))
    segs = segments(arr)
    print(f"{name}: 占用 {len(segs)} 格")
    for a, b, c in segs:
        print(f"    x {a}-{b}  中心 {c}")
