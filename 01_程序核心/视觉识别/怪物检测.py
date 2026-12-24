"""
第 3 步：找怪（多模板 + 金字塔粗精两段比对 + NMS）
=====================================================
流程：
  1. 载入模板：每只怪的 GIF 有 4 帧动画，每帧再做左右翻转 → 8 张模板
     GIF 的透明部分做成 mask，比对时只看怪物本体，不看背景
  2. 粗找：画面和模板都缩小一半、转灰阶，只用第 0 帧快速扫全画面
     → 用宽松门槛捞出「可能有怪」的候选位置
  3. 精修：回到原图，在候选位置附近的小区域，用全部 4 帧、彩色比对
     → 得到准确的分数和位置
  4. NMS（非极大值抑制）：同一只怪被框到好几次时，只留分数最高的

用法：
  python 视觉识别/怪物检测.py --image shot.png     # 用截图测试
  python 视觉识别/怪物检测.py                      # 即时

需要的档案：
  mobs/6230602.gif   军官骷髅
  mobs/5150001.gif   骷髅士兵
  （其他怪：从 maplestory.io 下载 /api/GMS/83/mob/<怪物ID>/render/stand，放进 mobs/ 即可）
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout


import argparse
import glob
import os
import sys
import time
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageSequence

# ---------------------------------------------------------------
# 可调参数
# ---------------------------------------------------------------
MOB_DIR = "mobs"
from 视觉识别.怪物名称 import mob_name


class _Names(dict):
    """相容旧写法 MOB_NAMES.get(id, id)：改从 monster_names.json 查中文名。"""
    def get(self, k, default=None):
        return mob_name(k)


MOB_NAMES = _Names()
COARSE_SCALE = 0.5          # 粗找缩放比例
COARSE_THRESHOLD = 0.30     # 粗找门槛（宽松，宁可多捞）
COARSE_MAX_PEAKS = 12       # 每张模板最多捞几个候选
FINE_MARGIN = 10            # 精修时候选位置周围多找几 px
FINE_THRESHOLD = {"6230602": 0.55, "5150001": 0.60, "default": 0.60}
NMS_IOU = 0.50              # 重叠超过 50% 才算同一只（怪物常常挤在一起）
UI_BOTTOM = 80              # 画面底部多少 px 是 UI（血条、技能栏），不找怪


@dataclass
class MobHit:
    mob_id: str
    x: int
    y: int
    w: int
    h: int
    score: float
    facing: str              # "left" / "right"（GIF 原图面向左）

    @property
    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2

    @property
    def feet(self):
        return self.x + self.w // 2, self.y + self.h


def _load_frames(path):
    """读取 GIF / PNG，回传 BGRA 帧列表。"""
    frames = []
    with Image.open(_layout.locate(path)) as image:
        for fr in ImageSequence.Iterator(image):
            rgba = np.array(fr.convert("RGBA"))
            frames.append(cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    return frames


class Template:
    def __init__(self, bgra):
        self.bgr = np.ascontiguousarray(bgra[:, :, :3])
        self.mask = np.ascontiguousarray(((bgra[:, :, 3] > 127) * 255).astype(np.uint8))
        self.h, self.w = self.mask.shape
        small = cv2.resize(bgra, None, fx=COARSE_SCALE, fy=COARSE_SCALE, interpolation=cv2.INTER_AREA)
        self.small_gray = np.ascontiguousarray(cv2.cvtColor(small[:, :, :3], cv2.COLOR_BGR2GRAY))
        self.small_mask = np.ascontiguousarray(((small[:, :, 3] > 127) * 255).astype(np.uint8))


def _match(img, tpl, mask):
    r = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
    # 带 mask 时，平坦区域会算出 NaN / inf，要清掉
    return np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0)


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    return inter / float(aw * ah + bw * bh - inter + 1e-9)


def nms(hits, iou_th=NMS_IOU):
    hits = sorted(hits, key=lambda h: h.score, reverse=True)
    keep = []
    for h in hits:
        if all(_iou((h.x, h.y, h.w, h.h), (k.x, k.y, k.w, k.h)) < iou_th for k in keep):
            keep.append(h)
    return keep


class MobDetector:
    def __init__(self, mob_dir=MOB_DIR, only_ids=None):
        """only_ids：只载入这些怪（例如目前地图上有的怪），资料夹里有很多地图的怪时比较快、比较不会认错。"""
        # self.templates[mob_id][facing] = [Template(帧0), Template(帧1), ...]
        self.templates = {}
        only = {str(i) for i in only_ids} if only_ids else None
        for path in sorted(glob.glob(os.path.join(mob_dir, "*.gif")) + glob.glob(os.path.join(mob_dir, "*.png"))):
            mob_id = os.path.splitext(os.path.basename(path))[0]
            if only is not None and mob_id not in only:
                continue
            frames = _load_frames(path)
            self.templates[mob_id] = {
                "left": [Template(f) for f in frames],
                "right": [Template(f[:, ::-1]) for f in frames],
            }
        if not self.templates:
            sys.exit(f"{mob_dir}/ 资料夹里没有" + ("这张地图的" if only else "") + "怪物图片")

    def detect(self, frame, exclude_boxes=()):
        H, W = frame.shape[:2]
        small = cv2.resize(frame, None, fx=COARSE_SCALE, fy=COARSE_SCALE, interpolation=cv2.INTER_AREA)
        small_gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        hits = []
        for mob_id, by_facing in self.templates.items():
            fine_th = FINE_THRESHOLD.get(mob_id, FINE_THRESHOLD["default"])
            for facing, tpls in by_facing.items():
                # ---- (1) 粗找：只用第 0 帧，缩小 + 灰阶 ----
                t0 = tpls[0]
                res = _match(small_gray, t0.small_gray, t0.small_mask)
                candidates = []
                for _ in range(COARSE_MAX_PEAKS):
                    _, score, _, (cx, cy) = cv2.minMaxLoc(res)
                    if score < COARSE_THRESHOLD:
                        break
                    candidates.append((int(cx / COARSE_SCALE), int(cy / COARSE_SCALE)))
                    # 把这个峰值附近清掉，才能找下一个
                    rx, ry = t0.small_gray.shape[1] // 2, t0.small_gray.shape[0] // 2
                    res[max(0, cy - ry):cy + ry, max(0, cx - rx):cx + rx] = -1

                # ---- (2) 精修：原图 + 彩色 + 全部帧 ----
                for (px, py) in candidates:
                    best_score, best_loc, best_t = -1.0, None, None
                    for t in tpls:
                        x0, y0 = max(0, px - FINE_MARGIN), max(0, py - FINE_MARGIN)
                        x1, y1 = min(W, px + t.w + FINE_MARGIN), min(H, py + t.h + FINE_MARGIN)
                        roi = frame[y0:y1, x0:x1]
                        if roi.shape[0] < t.h or roi.shape[1] < t.w:
                            continue
                        r = _match(roi, t.bgr, t.mask)
                        _, s, _, loc = cv2.minMaxLoc(r)
                        if s > best_score:
                            best_score, best_loc, best_t = s, (x0 + loc[0], y0 + loc[1]), t
                    if best_t is not None and best_score >= fine_th:
                        hits.append(MobHit(mob_id, best_loc[0], best_loc[1], best_t.w, best_t.h,
                                           float(best_score), facing))

        # ---- (3) 排除 UI 区域 ----
        def in_ui(h):
            cx, cy = h.center
            if cy > H - UI_BOTTOM:
                return True
            for (bx, by, bw, bh) in exclude_boxes:
                if bx <= cx <= bx + bw and by <= cy <= by + bh:
                    return True
            return False

        hits = [h for h in hits if not in_ui(h)]
        # ---- (4) NMS：不同模板、不同种类框到同一只 → 留最高分 ----
        return nms(hits)


def draw(frame, hits):
    vis = frame.copy()
    for h in hits:
        color = (60, 60, 255) if h.mob_id == "6230602" else (60, 220, 60)
        cv2.rectangle(vis, (h.x, h.y), (h.x + h.w, h.y + h.h), color, 2)
        arrow = "<" if h.facing == "left" else ">"
        cv2.putText(vis, f"{h.mob_id} {h.score:.2f} {arrow}", (h.x, h.y - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    return vis


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", help="用截图档测试")
    ap.add_argument("--title", default="帕鲁岛", help="游戏视窗标题包含的文字")
    args = ap.parse_args()
    det = MobDetector()

    if args.image:
        frame = cv2.imread(args.image)
        t = time.perf_counter()
        hits = det.detect(frame)
        print(f"{(time.perf_counter() - t) * 1000:.0f} ms，找到 {len(hits)} 只：")
        for h in hits:
            print(f"  {MOB_NAMES.get(h.mob_id, h.mob_id)}  中心={h.center}  分数={h.score:.3f}  面向={h.facing}")
        cv2.imshow("mobs", draw(frame, hits))
        cv2.waitKey(0)
        return

    from 视觉识别.小地图识别 import Grabber
    grabber = Grabber(args.title)
    while True:
        frame = grabber.grab()
        t = time.perf_counter()
        hits = det.detect(frame)
        ms = (time.perf_counter() - t) * 1000
        vis = draw(frame, hits)
        cv2.putText(vis, f"{len(hits)} mobs  {ms:.0f} ms", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.imshow("mobs", vis)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
