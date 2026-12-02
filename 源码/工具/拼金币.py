# -*- coding: utf-8 -*-
"""把金币采样（已是裁剪）按次数上下拼成一张图，便于核对流水。"""
import glob
import os
import sys

import cv2
import numpy as np


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main():
    d = sys.argv[1]
    fs = sorted(glob.glob(os.path.join(d, "金币*.png")))
    tiles = [cv2.resize(load(f), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST) for f in fs]
    m = np.vstack(tiles)
    # 每 4 个一组加分隔线，方便数序号
    h = tiles[0].shape[0]
    for i in range(4, len(tiles), 4):
        m[i * h:i * h + 2, :] = (0, 255, 0)
    out = os.path.join(d, "_all.png")
    cv2.imencode(".png", m)[1].tofile(out)
    print(len(fs), m.shape, out)


if __name__ == "__main__":
    main()
