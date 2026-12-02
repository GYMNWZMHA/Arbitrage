# -*- coding: utf-8 -*-
"""识别模块：从一帧画面判断三张轮换卡里哪张是「完美投影仪」。

设计要点
- 名称比对按卡位分别用模板：同一个字在卡 1/2/3 的次像素落点不同，用同一模板会掉到 0.88，
  按卡位分模板后真实命中稳定 1.000，与「员工投影仪」的 0.662 拉开差距。
- 先在白色文字掩膜上二值化再比对，背景的半透明动画与粒子不影响结果。
- 不用 OCR：词表封闭、字体固定。
"""
import os
import sys

import cv2
import numpy as np


def _base():
    """打包成 exe 后资源解压在 sys._MEIPASS；源码运行时优先用脚本同级的 资源 目录。"""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(here, "资源", "模板")):
        return here
    return os.path.dirname(here)


TPL_DIR = os.path.join(_base(), "资源", "模板")

# 三张轮换卡的名称条左右边界（物理像素，3072x1920）
BARS = [(875, 1195), (1275, 1595), (1680, 2000)]
# 名称文字所在的纵向范围
NAME_BAND = (630, 706)
# 名称文字右侧留出价格与金币图标
NAME_RIGHT_PAD = 60

TARGET = "完美投影仪"
DECOY = "员工投影仪"
SCORE_MIN = 0.90        # 判定为命中的最低分
SCORE_MARGIN = 0.15     # 相对干扰项的最小领先分


def _load(path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def white_mask(img, th=190):
    """白字掩膜：取三通道最小值，抑制彩色底与高光。"""
    return ((img.min(axis=2) > th) * 255).astype(np.float32)


def load_templates(tpl_dir=TPL_DIR):
    tpls = {}
    for c in range(len(BARS)):
        for name in (TARGET, DECOY):
            p = os.path.join(tpl_dir, f"名称_{name}_卡{c + 1}.png")
            img = _load(p)
            tpls[(name, c)] = white_mask(img)
    return tpls


def card_region(img, c, origin=(0, 0)):
    x0, x1 = BARS[c]
    y0, y1 = NAME_BAND
    ox, oy = origin
    return img[y0 - oy:y1 - oy, x0 - ox:x1 - ox - NAME_RIGHT_PAD]


def score_card(img, c, tpls, origin=(0, 0)):
    """返回该卡位上 目标名 与 干扰名 的最高相关分。"""
    reg = white_mask(card_region(img, c, origin))
    out = {}
    for name in (TARGET, DECOY):
        tpl = tpls[(name, c)]
        if reg.shape[0] < tpl.shape[0] or reg.shape[1] < tpl.shape[1]:
            out[name] = -1.0
            continue
        res = cv2.matchTemplate(reg, tpl, cv2.TM_CCOEFF_NORMED)
        out[name] = float(res.max())
    return out


def find_target(img, tpls, origin=(0, 0)):
    """返回 (卡位下标, 分数, 全部分数表)；没有命中返回 (None, 0, 表)。"""
    scores = [score_card(img, c, tpls, origin) for c in range(len(BARS))]
    best_c, best_s = None, 0.0
    for c, s in enumerate(scores):
        if s[TARGET] >= SCORE_MIN and s[TARGET] - s[DECOY] >= SCORE_MARGIN and s[TARGET] > best_s:
            best_c, best_s = c, s[TARGET]
    return best_c, best_s, scores


def card_center(c):
    """商品卡的点击点（名称条中心偏上的图标区）。"""
    x0, x1 = BARS[c]
    return ((x0 + x1) // 2, 560)


# ---------- 道具栏图标定位 ----------
# 道具栏每次启动都可能换格子位置，靠图标模板在整帧里找。
ICON_TPL_NAME = "图标_完美投影仪_彩色.png"
ICON_SEARCH = (2360, 120, 3072, 960)   # 右上角道具栏搜索范围
# 数量框相对图标模板左上角的偏移（模板裁自图标左上角 63×63）
COUNT_REL = (44, 88, 118, 128)   # 左边多留，避免首位数字被裁掉


def load_icon_template():
    """彩色读取整块图标。用灰度会抹平「黄色完美」和「蓝色员工」的差别。"""
    from PIL import Image
    return np.array(Image.open(os.path.join(TPL_DIR, ICON_TPL_NAME)).convert("RGB"))


def find_item_icon(img, tpl_icon=None, score_min=0.80):
    """在整帧里找完美投影仪图标。返回 (匹配左上角 x, y, 分数)。"""
    if tpl_icon is None:
        tpl_icon = load_icon_template()
    x0, y0, x1, y1 = ICON_SEARCH
    region = np.ascontiguousarray(img[y0:y1, x0:x1])
    if region.shape[0] < tpl_icon.shape[0] or region.shape[1] < tpl_icon.shape[1]:
        return None, None, -1.0
    res = cv2.matchTemplate(region, tpl_icon, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    if mx < score_min:
        return None, None, float(mx)
    return x0 + loc[0], y0 + loc[1], float(mx)


def icon_peaks(img, tpl_icon=None, floor=0.40, max_peaks=8):
    """返回区域内所有明显峰值 [(x, y, score)]，按分数从高到低。"""
    if tpl_icon is None:
        tpl_icon = load_icon_template()
    x0, y0, x1, y1 = ICON_SEARCH
    region = np.ascontiguousarray(img[y0:y1, x0:x1])
    if region.shape[0] < tpl_icon.shape[0] or region.shape[1] < tpl_icon.shape[1]:
        return []
    res = cv2.matchTemplate(region, tpl_icon, cv2.TM_CCOEFF_NORMED)
    peaks = []
    work = res.copy()
    for _ in range(max_peaks):
        _, mx, _, loc = cv2.minMaxLoc(work)
        if mx < floor:
            break
        peaks.append((x0 + loc[0], y0 + loc[1], float(mx)))
        cv2.circle(work, loc, 40, 0.0, -1)
    return peaks


def count_box_from_icon(x, y):
    dx0, dy0, dx1, dy1 = COUNT_REL
    return (x + dx0, y + dy0, x + dx1, y + dy1)


if __name__ == "__main__":
    import glob
    import sys

    proj = os.path.dirname(os.path.dirname(TPL_DIR))
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(proj, "资源", "样本")
    tpls = load_templates()
    for f in sorted(glob.glob(os.path.join(d, "shot-*.png"))):
        img = _load(f)
        c, s, _ = find_target(img, tpls)
        print(f"{os.path.basename(f)} -> " + (f"命中 卡{c + 1} 分数 {s:.3f} 点击点 {card_center(c)}" if c is not None else "无目标"))
