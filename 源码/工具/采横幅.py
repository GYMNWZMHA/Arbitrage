# -*- coding: utf-8 -*-
"""采集黑市横幅模板并验证：展开时匹配分高、收起时匹配分低。"""
import os
import sys
import time

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 引擎 as c  # noqa: E402

BANNER = (1070, 90, 2222, 190)
TPL = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\模板\横幅_商店.png"

runner = c.Runner()
prev_fg = c.user32.GetForegroundWindow()
if not runner.ensure_front():
    print("无法取得前台")
    sys.exit(2)

closed = runner.grab()
x0, y0, x1, y1 = BANNER
closed_patch = closed[y0:y1, x0:x1]

c.click(*c.SHOP_TOGGLE)
time.sleep(1.2)
opened = runner.grab()
opened_patch = opened[y0:y1, x0:x1]
Image.fromarray(opened_patch).save(TPL)
print("横幅模板已保存", TPL, opened_patch.shape)

tpl = cv2.cvtColor(opened_patch, cv2.COLOR_RGB2GRAY).astype(np.float32)
def score(img):
    g = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    res = cv2.matchTemplate(g, tpl, cv2.TM_CCOEFF_NORMED)
    return float(res.max())

print("展开时分数 = %.3f" % score(opened))
print("收起时分数 = %.3f（应明显低于 0.9）" % score(closed))

c.click(*c.SHOP_TOGGLE)
time.sleep(0.6)
if prev_fg and prev_fg != runner.hwnd:
    c.force_foreground(prev_fg)
print("已还原")
