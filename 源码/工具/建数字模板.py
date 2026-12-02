# -*- coding: utf-8 -*-
"""从采集到的数量裁剪里切出 0-9 字形，生成数字模板。

采集序列固定为 56,55,54,...,46，个位数覆盖 6,5,4,3,2,1,0,9,8,7。
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 数字工具 as T  # noqa: E402

SEQ = ["56", "55", "54", "53", "52", "51", "50", "49", "48", "47", "46"]


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\数字采集"
    fs = sorted(glob.glob(os.path.join(d, "count-*.png")))
    print(f"共 {len(fs)} 帧，序列 {' '.join(SEQ)}")
    samples = {str(i): [] for i in range(10)}
    for f, label in zip(fs, SEQ):
        img = load(f)
        boxes = T.glyph_boxes(img)
        if len(boxes) > len(label):
            boxes = boxes[-len(label):]
        if len(boxes) != len(label):
            print(f"  {os.path.basename(f)} 期望 {label} 切出 {len(boxes)} 块，跳过")
            continue
        for b, ch in zip(boxes, label):
            samples[ch].append(T.normalize(img, b))

    os.makedirs(T.TPL_DIR, exist_ok=True)
    for digit, arrs in samples.items():
        if not arrs:
            print(f"  数字 {digit} 没采到")
            continue
        stack = np.stack([a.astype(np.float32) for a in arrs]).mean(axis=0)
        tpl = np.clip(stack, 0, 255).astype(np.uint8)
        p = os.path.join(T.TPL_DIR, f"数字_{digit}.png")
        cv2.imencode(".png", tpl)[1].tofile(p)
        print(f"  数字 {digit}: {len(arrs)} 个样本 -> {p} {tpl.shape[1]}x{tpl.shape[0]}")


if __name__ == "__main__":
    main()
