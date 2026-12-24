"""
撷取方式诊断：对游戏视窗试所有撷取方法，结果存在 diag 资料夹
（测试时请让 MapleBot 介面或其他视窗『盖住』游戏的一部分）
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
import traceback

import cv2
import numpy as np

os.chdir(_layout.CORE if _layout.CLASSIFIED else os.path.dirname(os.path.abspath(sys.argv[0])))
os.makedirs(_layout.locate("诊断截图"), exist_ok=True)
out = open(_layout.locate("诊断截图/结果.txt"), "w", encoding="utf-8")


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    out.write(s + "\n")
    out.flush()


from 视觉识别.小地图识别 import _win32, list_windows, get_window_client_rect, process  # noqa

kw = "帕鲁岛"
if os.path.exists(_layout.locate("config.json")):
    kw = json.load(open(_layout.locate("config.json"), encoding="utf-8")).get("WINDOW_KEYWORD") or kw
user32, gdi32 = _win32()
hwnd = next((h for h, t in list_windows() if kw in t), None)
log("关键字:", kw, " hwnd:", hwnd)
if not hwnd:
    log("找不到游戏视窗")
    sys.exit()
r = get_window_client_rect(hwnd=hwnd)
w, h = r["width"], r["height"]
log("客户区:", r, " 最小化:", bool(user32.IsIconic(hwnd)))
log("Windows 版本:", sys.getwindowsversion())


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


def dib(memdc, bmp, bw, bh):
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth, bmi.biHeight, bmi.biPlanes, bmi.biBitCount = bw, -bh, 1, 32
    buf = (ctypes.c_ubyte * (bw * bh * 4))()
    gdi32.GetDIBits(memdc, bmp, 0, bh, buf, ctypes.byref(bmi), 0)
    return np.frombuffer(buf, np.uint8).reshape(bh, bw, 4)[:, :, :3].copy()


user32.GetDC.restype = ctypes.c_void_p
user32.GetDC.argtypes = [ctypes.c_void_p]
gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wt.DWORD]


def printwindow(flag, use_window_dc=True):
    hdc = user32.GetWindowDC(hwnd) if use_window_dc else user32.GetDC(hwnd)
    memdc = gdi32.CreateCompatibleDC(hdc)
    # flag 含 PW_CLIENTONLY(1) 时只拍客户区，否则拍整个视窗（含标题列），先用大一点的画布
    bw, bh = (w, h) if flag & 1 else (w + 64, h + 64)
    bmp = gdi32.CreateCompatibleBitmap(hdc, bw, bh)
    old = gdi32.SelectObject(memdc, bmp)
    ok = user32.PrintWindow(hwnd, memdc, flag)
    img = dib(memdc, bmp, bw, bh)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(hwnd, hdc)
    return img, ok


def bitblt(use_window_dc):
    hdc = user32.GetWindowDC(hwnd) if use_window_dc else user32.GetDC(hwnd)
    memdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(memdc, bmp)
    ok = gdi32.BitBlt(memdc, 0, 0, w, h, hdc, 0, 0, 0x00CC0020)  # SRCCOPY
    img = dib(memdc, bmp, w, h)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(hwnd, hdc)
    return img, ok


tests = [
    ("A_PrintWindow_0", lambda: printwindow(0)),
    ("B_PrintWindow_1_clientonly", lambda: printwindow(1)),
    ("C_PrintWindow_2_fullcontent", lambda: printwindow(2)),
    ("D_PrintWindow_3", lambda: printwindow(3)),
    ("E_BitBlt_GetDC", lambda: bitblt(False)),
    ("F_BitBlt_GetWindowDC", lambda: bitblt(True)),
]

for name, fn in tests:
    try:
        t = time.perf_counter()
        img, ok = fn()
        ms = (time.perf_counter() - t) * 1000
        cv2.imencode(".png", img)[1].tofile(_layout.locate(f"诊断截图/{name}.png"))
        mm = process(img)
        log(f"{name}: ok={ok} 平均亮度={img.mean():.1f} 标准差={img.std():.1f} {ms:.0f}ms "
            f"小地图={'找到' if mm['box'] else '没找到'} 黄点={'找到' if mm['dot'] else '没找到'}")
    except Exception:
        log(f"{name}: 错误\n{traceback.format_exc()}")

# Windows Graphics Capture（需要 pip install windows-capture）
try:
    import windows_capture  # noqa
    log("windows-capture 已安装，版本", getattr(windows_capture, "__version__", "?"))
except Exception as e:
    log("windows-capture 未安装：", e)

log("完成，请把 diag 资料夹的结果交给 Claude")
out.close()
