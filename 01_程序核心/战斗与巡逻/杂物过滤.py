# -*- coding: utf-8 -*-
"""不捡样本：认错过的垃圾（例如骷髅掉的白色骨头材料）放进『不捡样本』资料夹，
YOLO 认成装备时先跟样本比外形＋颜色，很像就当垃圾跳过。不用重新训练就能马上挡掉。"""
from 配置与维护 import 目录布局 as _layout
import os
import time

import cv2
import numpy as np

try:
    import 视觉识别.图像读写 as cvio
    _imread = lambda p: cvio.imread(p, cv2.IMREAD_COLOR)
except Exception:  # noqa: E731
    _imread = lambda p: cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)  # noqa: E731

S = 24          # 比对时缩成 24×24
INNER = 18      # 样本取中间 18×18 在 24×24 里滑动（容许框歪几 px）


def _feat(img):
    img = cv2.resize(img, (S, S), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    o = (S - INNER) // 2
    return gray, gray[o:o + INNER, o:o + INNER].copy(), hist


class JunkFilter:
    def __init__(self, folder):
        self.folder = folder
        self.samples = []
        self._sig = None
        self._chk = 0.0

    def _reload(self):
        now = time.time()
        if now - self._chk < 3.0:
            return
        self._chk = now
        try:
            names = sorted(f for f in os.listdir(_layout.locate(self.folder)) if f.lower().endswith((".png", ".jpg", ".bmp")))
            sig = tuple((n, os.path.getmtime(os.path.join(self.folder, n))) for n in names)
        except OSError:
            names, sig = [], ()
        if sig == self._sig:
            return
        self._sig = sig
        out = []
        for n in names:
            im = _imread(os.path.join(self.folder, n))
            if im is not None and im.size and min(im.shape[:2]) >= 8:
                out.append((n, _feat(im)))
        self.samples = out

    def score(self, crop):
        """回传 (最像的分数 0~1, 样本档名)。"""
        self._reload()
        if not self.samples or crop is None or crop.size == 0 or min(crop.shape[:2]) < 8:
            return 0.0, None
        g, _, h = _feat(crop)
        best, who = 0.0, None
        for n, (sg, sin, sh) in self.samples:
            ncc = float(cv2.matchTemplate(g, sin, cv2.TM_CCOEFF_NORMED).max())
            hc = float(cv2.compareHist(h, sh, cv2.HISTCMP_CORREL))
            s = 0.55 * max(0.0, ncc) + 0.45 * max(0.0, hc)
            if s > best:
                best, who = s, n
        return best, who
