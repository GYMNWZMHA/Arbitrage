# -*- coding: utf-8 -*-
"""把采集到的数量裁剪拼成一张长图，便于肉眼确认数字序列。"""
import glob
import os
import sys

from PIL import Image

d = sys.argv[1] if len(sys.argv) > 1 else r"E:\DeepSeekHarmess_WorkFile\崩铁货币战争黑市套利自动化\资源\数字采集"
fs = sorted(glob.glob(os.path.join(d, "count-*.png")))
ims = [Image.open(f) for f in fs]
w, h = ims[0].size
m = Image.new("RGB", (w, h * len(ims)))
for i, im in enumerate(ims):
    m.paste(im, (0, i * h))
m.resize((w * 2, h * len(ims) * 2)).save(os.path.join(d, "_montage.png"))
print(len(ims), (w, h))
