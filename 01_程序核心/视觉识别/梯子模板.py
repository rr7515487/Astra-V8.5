"""
每张地图的梯子/绳子模板：从 maplestory.io 的整张地图渲染图，依地图资料里梯子的位置切出来。
  ladders/<地图ID>_L<编号>.png

渲染图的座标原点不一定刚好等于地图资料的 vrBounds，所以：
  1. 先用 vrBounds 估位置
  2. 在估计位置附近找「直的线条」最强的地方（梯子的直杆），算出所有梯子的共同偏移
  3. 用修正后的位置切模板
"""
from 配置与维护 import 目录布局 as _layout
import os

import cv2
import numpy as np

TPL_W, TPL_H = 44, 96          # 模板大小（宽含左右直杆，高约 3~4 根横杆）
SEARCH_X, SEARCH_Y = 80, 160   # 校正时左右/上下找多远


def _vertical_energy(gray):
    """每个像素的『直线条』强度：水平方向的亮度变化（梯子直杆、绳子的左右边）。"""
    gx = cv2.Sobel(gray.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3)
    return np.abs(gx)


def _ladder_offset(E, ix, iy1, iy2, win=24):
    """在估计位置附近找梯子真正的位置：回传 (dx, dy, 分数)。"""
    H, W = E.shape
    best = (0, 0, 0.0)
    span = max(40, iy2 - iy1)
    for dy in range(-SEARCH_Y, SEARCH_Y + 1, 8):
        y0, y1 = iy1 + dy, iy1 + dy + span
        if y0 < 0 or y1 > H:
            continue
        x0, x1 = max(0, ix - SEARCH_X - 20), min(W, ix + SEARCH_X + 20)
        if x1 - x0 < 40:
            continue
        col = E[y0:y1, x0:x1].mean(axis=0)
        # 梯子 = 宽约 20~40 px 的一对直线；用 24px 视窗加总
        k = np.ones(win, np.float32)
        sm = np.convolve(col, k, mode="same")
        j = int(sm.argmax())
        if sm[j] > best[2]:
            best = (x0 + j - ix, dy, float(sm[j]))
    return best


def build_templates(md_raw, render_bgr, out_dir="ladders", log=print):
    """md_raw：地图 JSON（dict）；render_bgr：整张地图渲染图。回传存下来的档名清单。"""
    ladders = md_raw.get("ladderRopes", [])
    if not ladders or render_bgr is None:
        return []
    vr = md_raw.get("vrBounds") or {}
    left, top = vr.get("left", vr.get("x", 0)), vr.get("top", vr.get("y", 0))
    gray = cv2.cvtColor(render_bgr, cv2.COLOR_BGR2GRAY)
    E = _vertical_energy(gray)
    H, W = gray.shape

    # (1) 每条梯子各自找偏移，再取中位数当整张图的共同偏移（渲染原点的误差）
    offs = []
    for r in ladders:
        y1, y2 = min(r["y1"], r["y2"]), max(r["y1"], r["y2"])
        dx, dy, sc = _ladder_offset(E, int(r["x"] - left), int(y1 - top), int(y2 - top),
                                    34 if r.get("isLadder") else 12)
        if sc > 0:
            offs.append((dx, dy))
    if not offs:
        log("   ⚠ 渲染图上找不到梯子，略过")
        return []
    gdx = int(np.median([o[0] for o in offs]))
    gdy = int(np.median([o[1] for o in offs]))
    if abs(gdx) > 4 or abs(gdy) > 8:
        log(f"   渲染图原点校正：dx={gdx} dy={gdy}")

    os.makedirs(_layout.locate(out_dir), exist_ok=True)
    mid = md_raw.get("id")
    saved = []
    for i, r in enumerate(ladders, 1):
        y1, y2 = min(r["y1"], r["y2"]), max(r["y1"], r["y2"])
        ix = int(r["x"] - left) + gdx
        # 每条再微调 ±12px（各梯子宽度不同）
        x0, x1 = max(0, ix - 30), min(W, ix + 30)
        cy = int((y1 + y2) / 2 - top) + gdy
        ys0, ys1 = max(0, cy - TPL_H // 2), min(H, cy + TPL_H // 2)
        if x1 - x0 < 30 or ys1 - ys0 < 40:
            continue
        col = E[ys0:ys1, x0:x1].mean(axis=0)
        sm = np.convolve(col, np.ones(34 if r.get("isLadder") else 12, np.float32), mode="same")
        ix = x0 + int(sm.argmax())
        tx0, tx1 = max(0, ix - TPL_W // 2), min(W, ix + TPL_W // 2)
        crop = render_bgr[ys0:ys1, tx0:tx1]
        if crop.size == 0 or crop.std() < 6:
            continue
        fn = _layout.locate(os.path.join(out_dir, ladder_filename(mid, i, r.get("isLadder"))))
        cv2.imencode(".png", crop)[1].tofile(fn)
        saved.append(fn)
    return saved


def safe_name(s):
    """去掉档名不能用的字元。"""
    return "".join("_" if c in '\\/:*?"<>|' else c for c in str(s or "")).strip() or "未命名"


def ladder_filename(map_id, lid, is_ladder=True):
    """例：101030112_L1_第3军营_梯子.png（开头的『地图ID_L编号』是程式认的，后面是给人看的中文）。"""
    try:
        from 地图与寻路.地图名称 import map_name
        zh = map_name(str(map_id))
    except Exception:
        zh = ""
    tail = ("_" + safe_name(zh) if zh else "") + ("_梯子" if is_ladder else "_绳子")
    return f"{map_id}_L{lid}{tail}.png"


def load_templates(map_id, out_dir="ladders"):
    """回传 {梯子编号: 灰阶模板}。档名开头是『地图ID_L编号』，后面可以接中文；同一条有好几个档就用最新的。"""
    import re
    out, when = {}, {}
    if not os.path.isdir(_layout.locate(out_dir)):
        return out
    pat = re.compile(rf"^{re.escape(str(map_id))}_L(\d+)(?:_.*)?\.png$")
    for fn in os.listdir(_layout.locate(out_dir)):
        m = pat.match(fn)
        if not m:
            continue
        lid = int(m.group(1))
        path = _layout.locate(os.path.join(out_dir, fn))
        t = os.path.getmtime(_layout.locate(path))
        if lid in when and when[lid] >= t:
            continue
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            out[lid], when[lid] = img, t
    return out
