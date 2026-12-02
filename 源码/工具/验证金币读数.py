# -*- coding: utf-8 -*-
"""金币读数验证：20 帧流水逐帧对照已知数值，再跑阶段帧做留出验证。"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 数字工具 as T  # noqa: E402

SEQ = ["1928", "1919", "1910", "1901", "1892", "1883", "1874", "1934", "1925", "1916",
       "1907", "1898", "1889", "1880", "1871", "1862", "1853", "1844", "1835", "1826"]
GOLD_BOX = (2560, 1600, 2720, 1690)


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tpls = T.load_gold_templates()
    d = os.path.join(base, "资源", "运行日志", "金币采样")
    fs = sorted(glob.glob(os.path.join(d, "金币*.png")))
    ok = 0
    for f, truth in zip(fs, SEQ):
        v, detail = T.read_gold(load(f), tpls)
        hit = str(v) == truth
        ok += hit
        print(f"  {os.path.basename(f)} 读出 {v} 真值 {truth} {'✓' if hit else '✗'} "
              f"{[(d_, s) for d_, s, _, _ in detail]}")
    print(f"金币流水 {ok}/{len(fs)} 正确")

    print("--- 留出帧 ---")
    for name in ["0.2秒整轮后.png", "购买结束-20次.png", "复制结束-60次.png"]:
        p = os.path.join(base, "资源", "运行日志", name)
        if not os.path.exists(p):
            continue
        arr = load(p)
        x0, y0, x1, y1 = GOLD_BOX
        v, detail = T.read_gold(arr[y0:y1, x0:x1], tpls)
        print(f"  {name} 读出 {v} {[(d_, s) for d_, s, _, _ in detail]}")


if __name__ == "__main__":
    main()
