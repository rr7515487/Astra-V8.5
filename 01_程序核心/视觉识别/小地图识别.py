"""
第 1 步：小地图定位 + 角色黄点侦测
=====================================
功能：
  1. 在游戏画面左上角找出小地图内框 (inner_box)：白框 → 去掉灰色填充条 → 地图缩图
  2. 在内框中用 HSV 找出角色黄点
  3. 输出黄点的「小地图像素座标」与「归一化座标 (0~1)」
  4. 开一个除错视窗，把侦测结果画出来

用法：
  pip install opencv-python numpy mss
  python 视觉识别/小地图识别.py                       # 即时撷取游戏视窗
  python 视觉识别/小地图识别.py --title "帕鲁岛"      # 视窗标题包含的文字
  python 视觉识别/小地图识别.py --image shot.png      # 用截图测试（建议先用这个调参数）

除错视窗按键：
  q = 离开    s = 存目前画面成 PNG（方便之后拿来测试）
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))


import argparse
import ctypes
import sys
from pathlib import Path
import time

import cv2
import numpy as np

# ---------------------------------------------------------------
# 可调参数（不同伺服器/解析度可能需要微调）
# ---------------------------------------------------------------
SEARCH_W_RATIO = 0.40          # 在画面左上角多大的范围找小地图
SEARCH_H_RATIO = 0.35
MIN_BOX_W, MIN_BOX_H = 40, 40  # 小地图外框最小尺寸

YELLOW_LOWER = np.array([22, 80, 185], dtype=np.uint8)   # HSV 黄点范围
YELLOW_UPPER = np.array([32, 255, 255], dtype=np.uint8)
DOT_MIN_SIZE, DOT_MAX_SIZE = 3, 12   # 黄点宽高范围 (px)
DOT_MIN_AREA, DOT_MAX_AREA = 5, 60   # 黄点面积范围 (px)


# ---------------------------------------------------------------
# 1. 截图
# ---------------------------------------------------------------
_DPI_SET = False


def _win32():
    """载入 Win32 函式并设定正确的参数型别（64 位元下 handle 不能用预设的 int）。"""
    global _DPI_SET
    import ctypes.wintypes as wt
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    if not _DPI_SET:
        try:
            user32.SetProcessDPIAware()      # 避免高 DPI 缩放造成座标错位
        except Exception:
            pass
        _DPI_SET = True
    H = ctypes.c_void_p
    user32.GetWindowDC.restype = H
    user32.GetWindowDC.argtypes = [H]
    user32.ReleaseDC.argtypes = [H, H]
    user32.PrintWindow.argtypes = [H, H, wt.UINT]
    user32.GetClientRect.argtypes = [H, ctypes.c_void_p]
    user32.ClientToScreen.argtypes = [H, ctypes.c_void_p]
    user32.IsWindow.argtypes = [H]
    user32.IsIconic.argtypes = [H]
    user32.GetWindowTextLengthW.argtypes = [H]
    user32.GetWindowTextW.argtypes = [H, ctypes.c_wchar_p, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [H]
    gdi32.CreateCompatibleDC.restype = H
    gdi32.CreateCompatibleDC.argtypes = [H]
    gdi32.CreateCompatibleBitmap.restype = H
    gdi32.CreateCompatibleBitmap.argtypes = [H, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype = H
    gdi32.SelectObject.argtypes = [H, H]
    gdi32.DeleteObject.argtypes = [H]
    gdi32.DeleteDC.argtypes = [H]
    gdi32.GetDIBits.argtypes = [H, H, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
    return user32, gdi32


def window_title(hwnd):
    user32, _ = _win32()
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def list_windows():
    """列出所有可见、有标题的视窗：[(hwnd, 标题), ...]（给介面的下拉选单用）。"""
    if sys.platform != "win32":
        return []
    user32, _ = _win32()
    out = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            t = window_title(hwnd)
            if t.strip():
                out.append((hwnd, t))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


PINNED_HWND = None   # 介面下拉选单选中的那个视窗（双开时两个视窗标题一样，只靠标题分不出来）


def _find_window_by_keyword(user32, keyword: str):
    """回传标题『包含』keyword 的视窗：介面有指定（双开时选的那个）就用它，否则第一个可见的。"""
    if PINNED_HWND:
        try:
            if user32.IsWindow(ctypes.c_void_p(PINNED_HWND)) and keyword and keyword in window_title(PINNED_HWND):
                return PINNED_HWND
        except Exception:
            pass
    for hwnd, t in list_windows():
        if keyword and keyword in t:
            return hwnd
    return None


def get_window_client_rect(title: str = None, hwnd=None):
    """视窗『客户区』(不含标题列) 在萤幕上的位置。只在 Windows 有效。"""
    if sys.platform != "win32":
        return None
    user32, _ = _win32()
    hwnd = hwnd or _find_window_by_keyword(user32, title)
    if not hwnd:
        return None

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    rect = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return {"left": pt.x, "top": pt.y, "width": rect.right, "height": rect.bottom}


class _BMIH(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


def _read_bitmap(gdi32, memdc, bmp, w, h):
    bmi = _BMIH()
    bmi.biSize = ctypes.sizeof(_BMIH)
    bmi.biWidth, bmi.biHeight, bmi.biPlanes, bmi.biBitCount = w, -h, 1, 32   # 负高度 = 由上往下
    buf = (ctypes.c_ubyte * (w * h * 4))()
    gdi32.GetDIBits(memdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    return np.frombuffer(buf, np.uint8).reshape(h, w, 4)[:, :, :3].copy()


def capture_window(hwnd):
    """
    直接从游戏视窗自己的画面拷贝（被其他视窗挡住也拍得到；最小化时拍不到，回传 None）。
    先用 BitBlt（实测你的电脑可用，8ms），拍到全黑再试 PrintWindow。
    """
    import ctypes.wintypes as wt
    user32, gdi32 = _win32()
    if user32.IsIconic(hwnd):
        return None
    r = get_window_client_rect(hwnd=hwnd)
    if not r or r["width"] <= 0 or r["height"] <= 0:
        return None
    w, h = r["width"], r["height"]
    user32.GetDC.restype = ctypes.c_void_p
    user32.GetDC.argtypes = [ctypes.c_void_p]
    gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wt.DWORD]
    hdc = user32.GetDC(hwnd)                 # 客户区的 DC（不含标题列）
    memdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(memdc, bmp)
    try:
        img = None
        if gdi32.BitBlt(memdc, 0, 0, w, h, hdc, 0, 0, 0x00CC0020):          # SRCCOPY
            img = _read_bitmap(gdi32, memdc, bmp, w, h)
        if img is None or img.mean() <= 3:
            # 3 = PW_CLIENTONLY | PW_RENDERFULLCONTENT（有些电脑只有这个能用）
            if user32.PrintWindow(hwnd, memdc, 3):
                img = _read_bitmap(gdi32, memdc, bmp, w, h)
        return img
    finally:
        gdi32.SelectObject(memdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(memdc)
        user32.ReleaseDC(hwnd, hdc)


class Grabber:
    """
    撷取游戏画面。method：
      "window" 视窗撷取（PrintWindow）：被挡住也拍得到
      "screen" 萤幕撷取（mss）：拍萤幕上那块区域，被挡住就会拍到挡住的东西
      "auto"   绑定目标时使用视窗撷取，未指定目标时允许抓主屏
      "wgc"    使用 Windows.Graphics.Capture 抓绑定视窗
    """

    def __init__(self, title: str, method: str = "auto"):
        self.title = title
        self.method = method
        self.hwnd = None
        self.used = ""               # 这一帧实际用的方式（显示在介面上）
        self._sct = None
        self._wgc = None
        self.frame_time = None
        self._wgc_hwnd = None
        self._wgc_retry = 0.0
        self._wgc_error = ""

    def close(self):
        control, self._wgc = self._wgc, None
        self.frame_time = None
        self._wgc_hwnd = None
        self._wgc_frame = None
        self._wgc_generation = object()
        if control is not None:
            try:
                control.stop()
            except RuntimeError:
                pass

    def _grab_wgc(self, hwnd, region):
        self.frame_time = None
        if self._wgc_hwnd != hwnd or (self._wgc and self._wgc.is_finished()):
            self.close()
            if time.monotonic() < self._wgc_retry:
                return None
            try:
                deps = str(Path(__file__).resolve().parent.parent / ".wgc_deps")
                if Path(deps).is_dir() and deps not in sys.path:
                    sys.path.insert(0, deps)
                from windows_capture import WindowsCapture
                generation = self._wgc_generation
                capture = WindowsCapture(window_hwnd=int(hwnd), cursor_capture=False)

                @capture.event
                def on_frame_arrived(frame, control):
                    if generation is self._wgc_generation:
                        image = frame.frame_buffer[:, :, :3].copy()
                        if generation is self._wgc_generation:
                            self._wgc_frame = (time.monotonic(), image)

                @capture.event
                def on_closed():
                    if generation is self._wgc_generation:
                        self._wgc_frame = None

                self._wgc = capture.start_free_threaded()
                self._wgc_hwnd = hwnd
            except (ImportError, OSError, RuntimeError, TypeError) as exc:
                self._wgc_retry = time.monotonic() + 2
                self._wgc_error = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
                return None
        self._wgc_error = ""
        cached = self._wgc_frame
        if cached is None or not 0 <= time.monotonic() - cached[0] <= 0.6:
            return None
        img = cached[1]
        w, h = region["width"], region["height"]
        if img.shape[:2] == (h, w):
            self.frame_time = cached[0]
            return img
        from ctypes.wintypes import RECT
        dwm = ctypes.windll.dwmapi.DwmGetWindowAttribute
        bounds = RECT()
        if dwm(ctypes.c_void_p(hwnd), 9, ctypes.byref(bounds), ctypes.sizeof(bounds)) != 0:
            return None
        if img.shape[:2] != (bounds.bottom - bounds.top, bounds.right - bounds.left):
            return None
        x, y = region["left"] - bounds.left, region["top"] - bounds.top
        if x < 0 or y < 0 or x + w > img.shape[1] or y + h > img.shape[0]:
            return None
        self.frame_time = cached[0]
        return np.ascontiguousarray(img[y:y+h, x:x+w])

    def resolve(self):
        if sys.platform != "win32":
            return None
        user32, _ = _win32()
        if PINNED_HWND and self.hwnd != PINNED_HWND:         # 介面改选了另一个（双开）：换过去
            self.hwnd = None
        if self.hwnd and user32.IsWindow(self.hwnd) and self.title and self.title in window_title(self.hwnd):
            return self.hwnd
        self.hwnd = _find_window_by_keyword(user32, self.title)
        return self.hwnd

    def _screen(self, region):
        if self._sct is None:
            import mss
            self._sct = mss.mss()
        if region is None or region["width"] <= 0:
            region = self._sct.monitors[1]  # 找不到视窗就抓整个主萤幕
        img = np.array(self._sct.grab(region))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

    def grab(self):
        self.frame_time = None
        hwnd = self.resolve()
        region = get_window_client_rect(hwnd=hwnd) if hwnd else None
        if self.method != "wgc" and self._wgc is not None:
            self.close()
        if self.title or PINNED_HWND or self.method in ("window", "wgc"):
            if not hwnd or _win32()[0].IsIconic(hwnd) or not region or min(region["width"], region["height"]) <= 0:
                if self._wgc is not None:
                    self.close()
                self.used = "抓图失败：游戏视窗未找到或已最小化"
                return None
        if self.method == "wgc":
            img = self._grab_wgc(hwnd, region)
            self.used = "WGC视窗撷取" if img is not None else "WGC抓图失败：" + (self._wgc_error or "暂未收到可用画面")
            return img
        if hwnd and self.method in ("auto", "window"):
            img = capture_window(hwnd)
            if img is not None and img.mean() > 3:
                self.used = "视窗撷取"
                return img
            self.used = "抓图失败：视窗未返回可用画面，可尝试 WGC 或手动选 screen"
            return None
        self.used = "萤幕撷取"
        return self._screen(region)


# ---------------------------------------------------------------
# 2. 找小地图内框
#    这个伺服器的小地图长这样：
#      白色外框 → 灰色填充条 (RGB 119) → 中间才是真正的地图缩图
#    所以做法是：先找「白框围起来的洞」，再把左右/上下的灰色条剥掉。
# ---------------------------------------------------------------
def _largest_run(flags):
    """flags 是一串 True/False，回传最长一段 False 的 (起点, 终点+1)。"""
    best, start = (0, 0), None
    for i, f in enumerate(list(flags) + [True]):
        if not f and start is None:
            start = i
        elif f and start is not None:
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def _is_pad(lines, axis):
    """判断每一栏(axis=0)或每一列(axis=1)是不是『灰色填充条』或『白线』。
    用『比例』而不用标准差：就算混到一两个白框像素也不会误判。"""
    gray_ratio = ((lines >= 105) & (lines <= 135)).mean(axis=axis)
    white_ratio = (lines >= 240).mean(axis=axis)
    return (gray_ratio > 0.9) | (white_ratio > 0.9)


def find_minimap_inner_box(frame):
    """回传 (x, y, w, h)，座标是相对于整张游戏画面。找不到回传 None。"""
    fh, fw = frame.shape[:2]
    sw = min(fw, max(360, int(fw * SEARCH_W_RATIO)))
    sh = min(fh, max(320, int(fh * SEARCH_H_RATIO)))
    roi = frame[0:sh, 0:sw]

    # (1) 白色像素遮罩，找出被白框围住的「洞」
    white = np.all(roi >= 245, axis=2).astype(np.uint8) * 255
    contours, hier = cv2.findContours(white, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return None
    holes = []
    for i, c in enumerate(contours):
        if hier[0][i][3] == -1:          # 只要「洞」（有父轮廓的内轮廓）
            continue
        x, y, w, h = cv2.boundingRect(c)
        if w >= MIN_BOX_W and h >= MIN_BOX_H:
            holes.append((x, y, w, h))
    if not holes:
        return None
    # 最外层的游戏视窗也会被当成洞，所以取「最小」的那个
    x, y, w, h = min(holes, key=lambda b: b[2] * b[3])

    # (2) 剥掉灰色填充条：找最长一段「不是灰条」的栏，就是地图缩图的左右范围
    gray = cv2.cvtColor(roi[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY).astype(np.float32)
    l, r = _largest_run(_is_pad(gray, axis=0))
    if r - l < 10:
        return None
    # (3) 上下同理（宽地图的灰条会在上下）
    t, b = _largest_run(_is_pad(gray[:, l:r], axis=1))
    if b - t < 10:
        return None
    return (x + l, y + t, r - l, b - t)


# ---------------------------------------------------------------
# 3. 找黄点
# ---------------------------------------------------------------
class RecoveredDot(tuple):
    """弱色点只可维持局部搜索，不能参与下一帧常规候选排序。"""


def find_yellow_dot(minimap_bgr, bg_bgr=None, previous=None):
    """在小地图内框中找角色黄点。回传 (cx, cy) 浮点质心，找不到回传 None。
    bg_bgr：这张图的小地图原图（同尺寸）。原图本来就是黄色的地方（黄色地形、灯泡）不算（#55）。"""
    hsv = cv2.cvtColor(minimap_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, YELLOW_LOWER, YELLOW_UPPER)
    if bg_bgr is not None and bg_bgr.shape[:2] == minimap_bgr.shape[:2]:
        bgm = cv2.inRange(cv2.cvtColor(bg_bgr[:, :, :3], cv2.COLOR_BGR2HSV), YELLOW_LOWER, YELLOW_UPPER)
        if 0 < cv2.countNonZero(bgm) < bgm.size * 0.2:
            bgm = cv2.dilate(bgm, np.ones((3, 3), np.uint8))
            clean = cv2.bitwise_and(mask, cv2.bitwise_not(bgm))
            if cv2.countNonZero(clean) >= DOT_MIN_AREA:      # 扣掉后还找得到东西才用（人物黄点刚好站在黄地形上时照旧）
                mask = clean
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    b, g, r = cv2.split(minimap_bgr.astype(np.int16))
    yellow_core = (np.abs(r-g) <= 24) & (np.minimum(r,g)-b >= 65)

    prior=previous
    if isinstance(previous,RecoveredDot):previous=None
    best, best_score = None, -1.0
    for i in range(1, n):  # 0 是背景
        x, y, w, h, area = stats[i]
        if not (DOT_MIN_SIZE <= w <= DOT_MAX_SIZE and DOT_MIN_SIZE <= h <= DOT_MAX_SIZE):
            continue
        if not (DOT_MIN_AREA <= area <= DOT_MAX_AREA):
            continue
        density = area / float(w * h)        # 黄点是实心的
        squareness = min(w, h) / max(w, h)   # 黄点接近正方形；平台线是细长的
        core_ratio = np.count_nonzero(yellow_core[y:y+h, x:x+w] & (labels[y:y+h, x:x+w] == i)) / area
        score = area * density * squareness * (0.75 + 0.25 * core_ratio)
        if previous is not None:
            distance = np.linalg.norm(centroids[i] - previous)
            score *= 1 + 0.3 * max(0, 1 - distance / 20)
        if score > best_score:
            best, best_score = tuple(centroids[i]), score
    if best is None and prior is not None:
        previous=prior
        px, py = previous
        x0, y0 = max(0,int(px)-6), max(0,int(py)-6)
        x1, y1 = int(px)+7, int(py)+7
        yy, xx = np.nonzero(yellow_core[y0:y1,x0:x1] & (mask[y0:y1,x0:x1] != 0))
        if not isinstance(previous,RecoveredDot) and 3 <= len(xx) <= DOT_MAX_AREA and np.ptp(xx) <= DOT_MAX_SIZE and np.ptp(yy) <= DOT_MAX_SIZE:
            best = (float(xx.mean()+x0), float(yy.mean()+y0))
        # 压缩后黄点中心偏黄绿。仅跟随已知点，不用弱信号初始化。
        if best is None:
            roi=hsv[y0:y1,x0:x1]
            if roi.size:
                soft=cv2.inRange(roi,(24,80,190),(38,255,255))
                if bg_bgr is not None and bg_bgr.shape[:2]==mask.shape:
                    background=bg_bgr[y0:y1,x0:x1,:3]
                    blocked=cv2.inRange(cv2.cvtColor(background,cv2.COLOR_BGR2HSV),(22,75,165),(39,255,255))
                    soft[blocked!=0]=0
                n2,_,stats2,centers=cv2.connectedComponentsWithStats(soft)
                parts=[j for j in range(1,n2) if stats2[j,4]>=4]
                if len(parts)==1:
                    j=parts[0]
                    a,b,w,h,size=stats2[j]
                    u,v=centers[j]+(x0,y0)
                    if (3<=w<=7 and 3<=h<=7 and 8<=size<=32 and size>=.52*w*h
                            and (u-px)**2+(v-py)**2<=16
                            and np.count_nonzero(roi[b:b+h,a:a+w,2]>=225)>=3):
                        best=RecoveredDot((float(u),float(v)))
    return best, mask


# ---------------------------------------------------------------
# 4. 主流程
# ---------------------------------------------------------------
def process(frame, cached_box=None, bg=None, previous=None):
    box = cached_box or find_minimap_inner_box(frame)
    result = {"box": box, "dot": None, "norm": None}
    if box is None:
        return result
    x, y, w, h = box
    minimap = frame[y:y + h, x:x + w]
    if x < 0 or y < 0 or minimap.shape[:2] != (h, w):
        result["box"] = None
        return result
    dot, _ = find_yellow_dot(minimap, bg, previous)
    if dot is not None:
        result["dot"] = dot
        result["norm"] = (dot[0] / w, dot[1] / h)
    return result


def draw_debug(frame, r):
    vis = frame.copy()
    if r["box"]:
        x, y, w, h = r["box"]
        cv2.rectangle(vis, (x, y), (x + w - 1, y + h - 1), (0, 255, 0), 1)
        if r["dot"]:
            dx, dy = r["dot"]
            cv2.circle(vis, (int(x + dx), int(y + dy)), 6, (0, 0, 255), 1)
            text = f"dot=({dx:.1f},{dy:.1f})  norm=({r['norm'][0]:.3f},{r['norm'][1]:.3f})"
        else:
            text = "minimap OK, dot NOT found"
        cv2.putText(vis, text, (x, y + h + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    else:
        cv2.putText(vis, "minimap NOT found", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    # 放大左上角，方便看清楚小地图
    crop = vis[0:min(400, vis.shape[0]), 0:min(500, vis.shape[1])]
    return cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="用截图档测试")
    ap.add_argument("--title", default="帕鲁岛", help="游戏视窗标题包含的文字")
    args = ap.parse_args()

    if args.image:
        frame = cv2.imread(args.image)
        if frame is None:
            sys.exit(f"读不到图片：{args.image}")
        r = process(frame)
        print("inner_box:", r["box"], " dot:", r["dot"], " norm:", r["norm"])
        cv2.imshow("debug", draw_debug(frame, r))
        cv2.waitKey(0)
        return

    grabber = Grabber(args.title)
    cached_box, miss = None, 0
    last_print = 0.0
    while True:
        t0 = time.perf_counter()
        frame = grabber.grab()
        r = process(frame, cached_box)

        # 小地图框找到后就快取起来，连续 3 帧找不到黄点才重新找框（文件 00/01 的做法）
        if r["dot"] is not None:
            cached_box, miss = r["box"], 0
        else:
            miss += 1
            if miss >= 3:
                cached_box = None

        ms = (time.perf_counter() - t0) * 1000
        if time.time() - last_print > 0.5:
            print(f"[{ms:5.1f} ms] box={r['box']} norm={r['norm']}")
            last_print = time.time()

        cv2.imshow("debug", draw_debug(frame, r))
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            name = f"shot_{int(time.time())}.png"
            cv2.imwrite(name, frame)
            print("已存档", name)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
