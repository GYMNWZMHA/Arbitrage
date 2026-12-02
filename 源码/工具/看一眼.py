# -*- coding: utf-8 -*-
"""抓当前一帧，报备战席占位并把金币区裁出来。"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import find_game  # noqa: E402

Y0, Y1, X0, X1 = 1545, 1705, 400, 2600


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "当前"
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "资源", "运行日志")
    os.makedirs(out, exist_ok=True)
    hwnd, title, r = find_game()
    _, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)
    Image.fromarray(arr).save(os.path.join(out, f"{tag}.png"))
    Image.fromarray(arr[1500:1800, 2560:2800]).resize((480, 600)).save(os.path.join(out, f"_gold-{tag}.png"))

    band = arr[Y0:Y1, X0:X1].astype(np.float32)
    prof = band.std(axis=(0, 2))
    hot = prof > 28
    segs, start = [], None
    for i, v in enumerate(hot):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > 60:
                segs.append(X0 + (start + i) // 2)
            start = None
    if start is not None and len(hot) - start > 60:
        segs.append(X0 + (start + len(hot)) // 2)
    print(f"{tag}: 备战席占位中心 {segs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
