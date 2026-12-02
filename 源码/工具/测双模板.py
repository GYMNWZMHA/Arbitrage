# -*- coding: utf-8 -*-
"""对比：三张卡同时匹配「完美 + 员工」两个模板　vs　只匹配「完美」一个模板。"""
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import 识别  # noqa: E402

DIR = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\样本"


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def main():
    f = sorted(glob.glob(os.path.join(DIR, "shot-*.png")))[0]
    full = load(f)
    x0, y0, x1, y1 = 638, 122, 2674, 972
    panel = full[y0:y1, x0:x1]
    tpls = 识别.load_templates()
    origin = (x0, y0)

    def both():
        return 识别.find_target(panel, tpls, origin)

    t0 = time.perf_counter()
    for _ in range(200):
        both()
    t_both = (time.perf_counter() - t0) / 200 * 1000

    # 只匹目标模板
    only = {k: v for k, v in tpls.items() if k[0] == 识别.TARGET}

    def one():
        out = []
        for c in range(3):
            reg = 识别.white_mask(识别.card_region(panel, c, origin))
            res = cv2.matchTemplate(reg, tpls[(识别.TARGET, c)], cv2.TM_CCOEFF_NORMED)
            out.append(float(res.max()))
        return out

    t0 = time.perf_counter()
    for _ in range(200):
        one()
    t_one = (time.perf_counter() - t0) / 200 * 1000

    print(f"两模板（完美+员工）：{t_both:.2f} ms")
    print(f"单模板（只比完美）：{t_one:.2f} ms")
    print(f"差值：{t_both - t_one:+.2f} ms")


if __name__ == "__main__":
    main()
