# -*- coding: utf-8 -*-
"""
#47 主画面量『脚下平台往某个方向还有多远到边缘』。
平台表面在画面上是一条很明显的横向亮暗交界（Sobel-y 强）；走到边缘外面，这条线就断了。
从脚底往左 / 右扫，找『横线强度连续 8px 掉到附近一半以下』的位置当边缘。
看不清楚（被名牌 / 特效 / 怪挡住、线本来就弱）回传 None，交给小地图。
"""
import cv2
import numpy as np


def edge_distance(frame, feet, side, max_px=260):
    if frame is None or feet is None:
        return None
    fx, fy = int(feet[0]), int(feet[1])
    H, W = frame.shape[:2]
    y0, y1 = max(0, fy - 8), min(H, fy + 8)
    if y1 - y0 < 8:
        return None
    if side == "right":
        x0, x1 = fx, min(W, fx + max_px)
    else:
        x0, x1 = max(0, fx - max_px), fx
    if x1 - x0 < 30:
        return None
    band = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    gy = np.abs(cv2.Sobel(band, cv2.CV_32F, 0, 1, ksize=3))
    col = gy.max(axis=0)
    col = np.convolve(col, np.ones(5) / 5, mode="same")
    if side == "left":
        col = col[::-1]
    near = col[4:28]
    if near.size < 10:
        return None
    base = float(np.median(near))
    if base < 25:                       # 脚下的平台线本来就看不清楚
        return None
    low = col < base * 0.45
    run = 0
    for i in range(10, len(col)):
        run = run + 1 if low[i] else 0
        if run >= 8:
            return i - run + 1
    return None
