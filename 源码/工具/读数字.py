# -*- coding: utf-8 -*-
"""数字读数验证：在已存样本上跑一遍，对照已知真值。

用法：
  python 读数字.py 数量      # 校验 数字采集/count-*.png 应为 56..46
  python 读数字.py 金币 目录  # 读目录下每张整帧的金币数
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 数字工具 as T  # noqa: E402

COUNT_BOX = (2890, 285, 3060, 365)
GOLD_BOX = (2570, 1605, 2700, 1690)       # 金币数字本体窄框
SEQ = ["56", "55", "54", "53", "52", "51", "50", "49", "48", "47", "46"]


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def read_gold(arr, tpls):
    x0, y0, x1, y1 = GOLD_BOX
    return T.read_number(arr[y0:y1, x0:x1], tpls, hmin=30, hmax=52, wmin=8, wmax=34)


def read_count(arr, tpls):
    x0, y0, x1, y1 = COUNT_BOX
    return T.read_number(arr[y0:y1, x0:x1], tpls)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "数量"
    tpls = T.load_templates()
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if mode == "数量":
        d = os.path.join(base, "资源", "数字采集")
        ok = 0
        fs = sorted(glob.glob(os.path.join(d, "count-*.png")))
        for f, truth in zip(fs, SEQ):
            v, detail = T.read_number(load(f), tpls)   # 采集文件本身就是数量区域的裁剪
            hit = str(v) == truth
            ok += hit
            print(f"  {os.path.basename(f)} 读出 {v} 真值 {truth} {'✓' if hit else '✗'} {detail}")
        print(f"数量读数 {ok}/{len(fs)} 正确")
        return

    d = sys.argv[2] if len(sys.argv) > 2 else os.path.join(base, "资源", "运行日志")
    for f in sorted(glob.glob(os.path.join(d, "*.png"))):
        if os.path.basename(f).startswith("_"):
            continue
        arr = load(f)
        x0, y0, x1, y1 = GOLD_BOX
        cv2.imencode(".png", arr[y0:y1, x0:x1])[1].tofile(
            os.path.join(d, "_goldbox-" + os.path.basename(f)))
        v, detail = read_gold(arr, tpls)
        print(f"  {os.path.basename(f)} 金币读出 {v} 详情 {detail}")


if __name__ == "__main__":
    main()
