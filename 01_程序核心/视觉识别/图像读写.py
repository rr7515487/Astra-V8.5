# -*- coding: utf-8 -*-
"""
支援中文路径的读图 / 存图。
Windows 上 cv2.imread / cv2.imwrite 遇到路径里有中文（例如『桌面\\视觉系』）会读不到、存不了，
改用 numpy 读档再解码。
"""
from 配置与维护 import 目录布局 as _layout
import os

import cv2
import numpy as np


def imread(path, flags=cv2.IMREAD_COLOR):
    path = _layout.locate(path)
    if not path or not os.path.exists(path):
        return None
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, flags)
    except Exception:
        return None


def imwrite(path, img, params=None):
    path = _layout.locate(path)
    ext = os.path.splitext(path)[1] or ".png"
    ok, buf = cv2.imencode(ext, img, params or [])
    if ok:
        buf.tofile(path)
    return bool(ok)
