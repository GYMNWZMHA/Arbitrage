# -*- coding: utf-8 -*-
"""数字字形工具：切块、归一、分类。数量、金币共用同一套 0-9 模板。"""
import os
import sys

import cv2
import numpy as np


def _base():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(here, "资源", "模板")):
        return here
    return os.path.dirname(here)


TPL_DIR = os.path.join(_base(), "资源", "模板")
CANVAS = (44, 34)      # 归一后的画布：宽 44，高 34
PAD_X = 4


def load_templates():
    tpls = {}
    for d in range(10):
        p = os.path.join(TPL_DIR, f"数字_{d}.png")
        img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        tpls[d] = img.astype(np.float32)
    return tpls


def glyph_boxes(img, th=245, hmin=20, hmax=30, wmin=4, wmax=24):
    m = ((img.min(axis=2) > th) * 255).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if hmin <= h <= hmax and wmin <= w <= wmax and a > 50:
            boxes.append((x, y, w, h))
    boxes.sort()
    return boxes


def normalize(img, box):
    """按高度归一到 34，左对齐放到 44x34 的画布上。"""
    x, y, w, h = box
    g = img[y:y + h, x:x + w]
    if g.ndim == 3:
        g = g.min(axis=2)
    nh = CANVAS[1]
    nw = max(1, int(round(w * nh / h)))
    g = cv2.resize(g, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((CANVAS[1], CANVAS[0]), dtype=np.uint8)
    nw = min(nw, CANVAS[0] - PAD_X)
    canvas[:, PAD_X:PAD_X + nw] = g[:, :nw]
    return canvas


def classify(glyph, tpls):
    """返回 (数字, 分数)。"""
    g = glyph.astype(np.float32)
    best, best_s = -1, -1.0
    for d, t in tpls.items():
        if t.shape != g.shape:
            t = cv2.resize(t, (g.shape[1], g.shape[0]))
        s = float(cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED)[0, 0])
        if s > best_s:
            best, best_s = d, s
    return best, best_s


def read_number(img, tpls, th=245, hmin=20, hmax=30, wmin=4, wmax=24, min_score=0.45):
    """从区域里读出整数。切不出够格的块就返回 (None, 详情)。"""
    boxes = glyph_boxes(img, th, hmin, hmax, wmin, wmax)
    if not boxes:
        return None, []
    out, detail = [], []
    for b in boxes:
        d, s = classify(normalize(img, b), tpls)
        detail.append((d, round(s, 3), b[2], b[3]))
        out.append(str(d) if s >= min_score else "?")
    if "?" in out:
        return None, detail
    return int("".join(out)), detail


# ---------- 金币：深色字，另有独立字形 ----------

def load_gold_templates():
    tpls = {}
    for d in range(10):
        p = os.path.join(TPL_DIR, f"金币数字_{d}.png")
        if not os.path.exists(p):
            continue
        img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        tpls[d] = img.astype(np.float32)
    return tpls


def dark_boxes(img, th=110, hmin=15, hmax=62, wmin=3, wmax=46):
    """深色字切块。金币位数越多字越小（4 位约 34 px，5 位约 27 px），所以范围放宽。"""
    m = ((img.max(axis=2) < th) * 255).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    boxes = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if hmin <= h <= hmax and wmin <= w <= wmax and a > 60:
            boxes.append((x, y, w, h))
    boxes.sort()
    return boxes


def normalize_dark(img, box):
    x, y, w, h = box
    g = img[y:y + h, x:x + w]
    if g.ndim == 3:
        g = g.max(axis=2)
    nh = CANVAS[1]
    nw = max(1, int(round(w * nh / h)))
    g = cv2.resize(g, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((CANVAS[1], CANVAS[0]), dtype=np.uint8)
    nw = min(nw, CANVAS[0] - PAD_X)
    canvas[:, PAD_X:PAD_X + nw] = g[:, :nw]
    return canvas


def group_rows(boxes):
    """按纵坐标把字块分行（同一行的高度中心差小于半个字高）。行内按 x 排序。"""
    rows = []
    for b in sorted(boxes, key=lambda t: t[1] + t[3] / 2):
        yc = b[1] + b[3] / 2
        placed = False
        for row in rows:
            ref = row[0][1] + row[0][3] / 2
            if abs(yc - ref) < max(row[0][3], b[3]) * 0.5:
                row.append(b)
                placed = True
                break
        if not placed:
            rows.append([b])
    for row in rows:
        row.sort(key=lambda t: t[0])
    return rows


def read_gold(img, tpls, th=110, min_score=0.45):
    """读金币。位数多时字号变小、6 位以上会折到第二行，这里按行拼接。"""
    boxes = dark_boxes(img, th)
    if not boxes:
        return None, []
    out, detail = [], []
    for row in group_rows(boxes):
        for b in row:
            d, s = classify(normalize_dark(img, b), tpls)
            detail.append((d, round(s, 3), b[2], b[3]))
            out.append(str(d) if s >= min_score else "?")
    if "?" in out or not out:
        return None, detail
    return int("".join(out)), detail
