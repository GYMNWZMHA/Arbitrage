# -*- coding: utf-8 -*-
"""按几何位置裁道具栏图标：先找 5 个八边形框，再从各自左上角裁 63×63。"""
import os

import cv2
import numpy as np
from PIL import Image

from probe_capture import capture_printwindow
from probe_shop import find_game

TPL = r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\模板"

hwnd, t, r = find_game()
_, arr = capture_printwindow(hwnd, r.right - r.left, r.bottom - r.top)

y0, y1, x0, x1 = 200, 360, 2340, 3072
strip = arr[y0:y1, x0:x1]
gray = cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY)
# 图标框是明亮的八边形，用高亮阈值找连通块
_, m = cv2.threshold(gray, 118, 255, cv2.THRESH_BINARY)
m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
boxes = []
for i in range(1, n):
    x, y, w, h, a = stats[i]
    if 60 <= w <= 130 and 60 <= h <= 130 and a > 3000:
        boxes.append((x, y, w, h))
boxes.sort()
print("找到图标数：", len(boxes))
names = ["图标_完美投影仪", "图标_灰色干扰项", "图标_绿色干扰项", "图标_员工投影仪"]
for i, (x, y, w, h) in enumerate(boxes):
    ax, ay = x0 + x, y0 + y
    print(f"  第{i+1}个 位置({ax},{ay}) 尺寸{w}x{h}")
    if i < len(names):
        tpl = arr[ay + 5:ay + 68, ax + 5:ax + 68][:, :, ::-1]   # 通道翻回真实颜色
        Image.fromarray(tpl).save(os.path.join(TPL, names[i] + ".png"))
print("已保存 4 个模板（完美、灰、绿、员工）")
