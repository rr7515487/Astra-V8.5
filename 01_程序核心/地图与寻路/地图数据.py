"""
地图资料：读取 maplestory.io 的地图 JSON，提供
  1. 小地图比例座标 → 世界座标
  2. 平台 (Platform) 与梯子 (Ladder) 列表
  3. 「我现在在哪个平台 / 梯子上」
  4. 画出拓扑图 (render_topology) 方便除错

世界座标系：官方 Foothold 座标，X 向右、Y 向下为正，单位 px。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout


import base64
import math
import time
import json
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np


MINI_X_HALF = 0.5    # 小地图 X 半格居中（#50）；设 0 回到旧算法


@dataclass
class Platform:
    id: int
    x_min: int
    x_max: int
    y: int                                  # 平台表面高度（这张图都是水平的）
    segments: List[dict] = field(default_factory=list)

    def surface_y_at(self, x: float) -> float:
        """在 x 处的实际表面高度（支援斜坡：对所在线段做线性内插）。"""
        for s in self.segments:
            x1, x2, y1, y2 = s["x1"], s["x2"], s["y1"], s["y2"]
            lo, hi = min(x1, x2), max(x1, x2)
            if lo <= x <= hi and x2 != x1:
                return y1 + (x - x1) / (x2 - x1) * (y2 - y1)
        return float(self.y)

    @property
    def center_x(self):
        return (self.x_min + self.x_max) // 2


@dataclass
class Ladder:
    id: int
    x: int
    y1: int      # 顶端（数值小）
    y2: int      # 底端（数值大）
    is_ladder: bool
    uf: int = 1  # 1＝爬到顶能直接上平台；0＝顶端出不去，要跳（官方资料 ladderRope.uf，#43）


class MapData:
    def __init__(self, json_path: str):
        from 地图与寻路.地图库 import resolve_map
        json_path=resolve_map(".",json_path)
        with open(_layout.locate(json_path), encoding="utf-8") as f:
            self.raw = json.load(f)
        self.id = self.raw.get("id") or self.raw.get("mapId")
        if self.id is None:                      # 档名就是地图 ID（例如 101000102.json）
            import os as _os
            stem = _os.path.splitext(_os.path.basename(str(json_path)))[0]
            self.id = int(stem) if stem.isdigit() else None
        self.name = self.raw.get("name", "")

        mm = self.raw["miniMap"]
        self.center_x, self.center_y = mm["centerX"], mm["centerY"]
        self.world_w, self.world_h = mm["width"], mm["height"]

        # canvas 尺寸以图片为准；没有图（例如从 MXD 汇出的地图）时：宽高 ÷ 2^magnification（取整数）
        self.canvas = None
        if mm.get("canvas"):
            png = base64.b64decode(mm["canvas"])
            self.canvas = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
        if self.canvas is not None:
            self.canvas_h, self.canvas_w = self.canvas.shape[:2]
        else:
            mag = int(mm.get("magnification", mm.get("mag", 4)) or 0)
            self.canvas_w, self.canvas_h = max(1, self.world_w >> mag), max(1, self.world_h >> mag)

        self.platforms = self._build_platforms(self.raw["footholds"])
        # Keep existing station IDs when a new platform appears mid-map.
        extra=self.raw.get('appendPlatform61')
        if extra:
            self.platforms.sort(key=lambda p:[p.x_min,p.x_max,p.y]==extra)
            for number,platform in enumerate(self.platforms,1):platform.id=number
        self.ladders = [
            Ladder(i + 1, r["x"], min(r["y1"], r["y2"]), max(r["y1"], r["y2"]), r.get("isLadder", False),
                   int(r.get("uf", 1) if r.get("uf") is not None else 1))
            for i, r in enumerate(self.raw.get("ladderRopes", []))
        ]
        self.portals = self.raw.get("portals", [])
        self.mobs = self.raw.get("mobs", [])

    # -----------------------------------------------------------
    # 座标换算
    # -----------------------------------------------------------
    def norm_to_world(self, norm_x: float, norm_y: float,
                      visible_w: Optional[int] = None, visible_h: Optional[int] = None,
                      offset_x: float = 0.0, offset_y: float = 0.0) -> Tuple[int, int]:
        """
        小地图归一化座标 (0~1) → 世界座标。
        visible_w/h：游戏画面上看到的小地图大小；没给就当作和 canvas 一样（没有卷轴）。
        offset_x/y：有卷轴时，可见窗口在完整 canvas 的左上角偏移（这张图不需要）。
        """
        vw = visible_w or self.canvas_w
        vh = visible_h or self.canvas_h
        canvas_x = offset_x + norm_x * vw + MINI_X_HALF          # #50：黄点质心是像素编号，像素中心要 +0.5（只修 X；Y 有 DOT_ABOVE_FEET 校正）
        canvas_y = offset_y + norm_y * vh
        wx = canvas_x * self.world_w / self.canvas_w - self.center_x
        wy = canvas_y * self.world_h / self.canvas_h - self.center_y
        return int(math.floor(wx + 0.5)), int(math.floor(wy + 0.5))     # 不用 round()（银行家舍入）

    # -----------------------------------------------------------
    # 小地图卷轴：游戏里只看得到小地图的一部分时，算出看到的那块在完整 canvas 的位置
    # -----------------------------------------------------------
    def is_scrolled(self, visible_w: int, visible_h: int) -> bool:
        return visible_w < self.canvas_w - 5 or visible_h < self.canvas_h - 5

    def _canvas_gray(self):
        if getattr(self, "_cgray", None) is None:
            c = self.canvas
            if c.ndim == 3 and c.shape[2] == 4:               # 透明的地方当黑色（游戏里小地图底色是暗的）
                a = c[:, :, 3:4].astype(np.float32) / 255.0
                c = (c[:, :, :3].astype(np.float32) * a).astype(np.uint8)
            elif c.ndim == 2:
                c = cv2.cvtColor(c, cv2.COLOR_GRAY2BGR)
            self._cgray = cv2.cvtColor(c[:, :, :3], cv2.COLOR_BGR2GRAY)
        return self._cgray

    def minimap_texture_score(self, visible_bgr, offset=(0, 0)):
        """对照有效地形纹理；样本不足时返回未知。"""
        if self.canvas is None:
            return None
        x, y = offset
        h, w = visible_bgr.shape[:2]
        crop = self._canvas_gray()[y:y+h, x:x+w]
        if crop.shape != (h, w) or min(h, w) < 15:
            return None
        core = crop[3:-3, 3:-3]
        observed = cv2.cvtColor(visible_bgr[3:-3, 3:-3], cv2.COLOR_BGR2GRAY)
        if self.canvas.ndim == 3 and self.canvas.shape[2] == 4:
            mask = self.canvas[y+3:y+h-3, x+3:x+w-3, 3] >= 240
        else:
            mask = core > 8
        if np.count_nonzero(mask) < 50:
            return None
        vals, live = core[mask].astype(np.float32), observed[mask].astype(np.float32)
        vals -= vals.mean()
        live -= live.mean()
        if min(vals.std(), live.std()) < 5:
            return None
        return float(np.dot(vals, live) / (np.linalg.norm(vals) * np.linalg.norm(live)))

    def padded_canvas_origin(self, visible_bgr):
        """找出被小地图内框多框进细边时，原生底图在视口里的起点。"""
        vh, vw = visible_bgr.shape[:2]
        cw, ch = self.canvas_w, self.canvas_h
        dw, dh = vw - cw, vh - ch
        if self.canvas is None or not (0 <= dw <= 24 and 0 <= dh <= 24 and (dw or dh)):
            return None
        if dw and dh:
            return None  # 两轴一起变宽可能是整体缩放，继续沿用现有换算。
        cached = getattr(self, "_padding_origin", None)
        if cached is not None and cached[:2] == (vw, vh):
            x, y = cached[2:]
            score = self.minimap_texture_score(visible_bgr[y:y+ch, x:x+cw])
            if score is not None and score >= 0.80:
                return x, y
        scores = []
        for offset in range(max(dw, dh) + 1):
            x, y = (offset, 0) if dw else (0, offset)
            score = self.minimap_texture_score(visible_bgr[y:y+ch, x:x+cw])
            if score is not None:
                scores.append((score, x, y))
        scores.sort(reverse=True)
        if scores and scores[0][0] >= 0.80 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.06):
            _, x, y = scores[0]
            self._padding_origin = (vw, vh, x, y)
            return x, y
        return None

    def scroll_offset(self, visible_bgr, dot=None):
        """
        回传 (offset_x, offset_y, 分数)。用完整小地图比对画面上看到的那一块。
        比对分数太低时，用黄点在视窗中的位置推测（靠左就是贴左边、靠右就是贴右边）。
        """
        vh, vw = visible_bgr.shape[:2]
        if self.canvas is None:                      # 没有小地图原图：只能靠黄点位置推测
            full = None
            ch, cw = self.canvas_h, self.canvas_w
        else:
            full = self._canvas_gray()
            ch, cw = full.shape
        crop = cv2.cvtColor(visible_bgr, cv2.COLOR_BGR2GRAY)
        # 角色黄点、其他玩家红点会干扰比对：把画面上很亮的彩色小点压暗
        hsv = cv2.cvtColor(visible_bgr, cv2.COLOR_BGR2HSV)
        crop = crop.copy()
        hue, saturation, value = cv2.split(hsv)
        marker_hue = (hue <= 38) | (hue >= 170)
        crop[marker_hue & (saturation > 120) & (value > 170)] = 0
        tw, th = min(vw, cw), min(vh, ch)
        crop = crop[:th, :tw]
        # 12/02：(1) 四边各裁 3px（游戏小地图的半透明外框、抗锯齿会污染比对），比对完再把偏移加回来
        B = 3 if tw > 20 and th > 20 else 0
        core = crop[B:th - B, B:tw - B] if B else crop
        score = 0.0
        if full is not None and core.std() > 3 and (cw > tw or ch > th):
            cand = None
            last = getattr(self, "_last_scroll", None)
            # (2) 上一次的偏移附近 ±32px 先找（快、也不容易被远处重复的花纹骗走）；分数不够才整张找
            if last is not None:
                R = 32
                x0, y0 = max(0, last[0] + B - R), max(0, last[1] + B - R)
                x1 = min(cw, last[0] + B + core.shape[1] + R)
                y1 = min(ch, last[1] + B + core.shape[0] + R)
                win = full[y0:y1, x0:x1]
                if win.shape[0] >= core.shape[0] and win.shape[1] >= core.shape[1]:
                    r = cv2.matchTemplate(win, core, cv2.TM_CCOEFF_NORMED)
                    _, sc_, _, loc = cv2.minMaxLoc(r)
                    if sc_ >= 0.70:
                        cand, score = (loc[0] + x0 - B, loc[1] + y0 - B), float(sc_)
            if cand is None:
                r = cv2.matchTemplate(full, core, cv2.TM_CCOEFF_NORMED)
                _, sc_, _, loc = cv2.minMaxLoc(r)
                score = float(sc_)
                if sc_ >= 0.55:
                    cand = (loc[0] - B, loc[1] - B)
            if cand is not None:
                cand = (max(0, min(cw - tw, cand[0])), max(0, min(ch - th, cand[1])))
                # (3) 三帧共识：跟目前锁定的偏移差超过 3px（突然跳）时，要连续 3 次都比到同一个位置（±1px）才换过去，
                # 单一帧被技能特效 / 黄红点 / 黑屏带偏就不理，沿用锁定值
                if last is None:
                    self._last_scroll, self._scroll_votes = cand, []
                elif abs(cand[0] - last[0]) <= 3 and abs(cand[1] - last[1]) <= 3:   # 正常跟着角色慢慢卷（每帧 1～2px）：直接跟
                    self._scroll_votes = []
                    self._last_scroll = cand
                else:
                    v = getattr(self, "_scroll_votes", [])
                    if v and (abs(v[-1][0] - cand[0]) > 1 or abs(v[-1][1] - cand[1]) > 1):
                        v = []
                    v.append(cand)
                    self._scroll_votes = v
                    if len(v) >= 3:
                        self._last_scroll, self._scroll_votes = cand, []
                ox, oy = self._last_scroll
                if not self._scroll_votes:
                    self._scroll_confirmed_at = time.monotonic()
                    self.scroll_source = "底图匹配"
                    self.scroll_trusted = True
                else:
                    self.scroll_source = "暂用旧偏移"
                    self.scroll_trusted = time.monotonic() - getattr(self, "_scroll_confirmed_at", -1e9) <= 0.35
                return ox, oy, score
            self._scroll_votes = []                        # 分数太低（黑屏 / 遮住）：共识计数清掉
        # 比对不到：沿用上一次；再不行就依黄点位置推测
        if getattr(self, "_last_scroll", None) is not None:
            ox, oy = self._last_scroll
            self.scroll_source = "暂用旧偏移"
            self.scroll_trusted = time.monotonic() - getattr(self, "_scroll_confirmed_at", -1e9) <= 0.35
            return ox, oy, float(score)

        def guess(local, vis, full_len):
            if full_len <= vis:
                return 0
            if local <= vis * 0.45:
                return 0
            if local >= vis * 0.55:
                return full_len - vis
            return int((full_len - vis) * (local - vis * 0.45) / (vis * 0.10))
        self.scroll_source = "估算"
        self.scroll_trusted = self.canvas is None
        lx, ly = dot if dot else (vw / 2, vh / 2)
        return guess(lx, vw, cw), guess(ly, vh, ch), float(score)

    def world_to_canvas(self, wx: float, wy: float) -> Tuple[float, float]:
        """反向：世界座标 → canvas 像素（画图用）。"""
        return ((wx + self.center_x) * self.canvas_w / self.world_w,
                (wy + self.center_y) * self.canvas_h / self.world_h)

    @property
    def world_px_per_minimap_px(self) -> Tuple[float, float]:
        """小地图 1 像素 = 多少世界像素（精度上限）。"""
        return self.world_w / self.canvas_w, self.world_h / self.canvas_h

    # -----------------------------------------------------------
    # 平台建模
    # -----------------------------------------------------------
    @staticmethod
    def _build_platforms(footholds: dict) -> List[Platform]:
        segs = list(footholds.values())
        # (1) 去掉垂直墙壁：|x2-x1| < 2 的线段不能站
        floor = {s["id"]: s for s in segs if abs(s["x2"] - s["x1"]) >= 2}

        # (2) 用 next / prev 把首尾相连的线段串成一条（Union-Find）
        parent = {i: i for i in floor}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for s in floor.values():
            for nb in (s["next"], s["prev"]):
                if nb in floor:
                    parent[find(s["id"])] = find(nb)

        groups = {}
        for i in floor:
            groups.setdefault(find(i), []).append(floor[i])

        # (3) 每一串变成一个平台；丢掉太短的（< 20px 的小斜角）
        plats = []
        for lines in groups.values():
            xs = [v for s in lines for v in (s["x1"], s["x2"])]
            ys = [v for s in lines for v in (s["y1"], s["y2"])]
            x_min, x_max = min(xs), max(xs)
            if x_max - x_min < 20:
                continue
            plats.append(Platform(0, x_min, x_max, round(float(np.median(ys))), lines))

        # 由下往上编号：1 = 最底层
        plats.sort(key=lambda p: (-p.y, p.x_min))
        for i, p in enumerate(plats, 1):
            p.id = i
        return plats

    # -----------------------------------------------------------
    # 定位：在哪个平台 / 梯子
    # -----------------------------------------------------------
    def find_platform(self, wx: float, wy: float, max_above: int = 70, max_below: int = 25) -> Optional[Platform]:
        """
        找角色脚下的平台：x 在平台范围内，且角色高度在平台表面上方 max_above
        到下方 max_below 之间（小地图有量化误差，所以要留宽一点）。
        """
        best, best_d = None, None
        for p in self.platforms:
            if not (p.x_min - 12 <= wx <= p.x_max + 12):     # 小地图 1 格≈16px，边缘留半格容差
                continue
            d = p.surface_y_at(wx) - wy          # 正数 = 角色在平台上方
            if -max_below <= d <= max_above:
                if best is None or abs(d) < abs(best_d):
                    best, best_d = p, d
        return best

    def find_ladder(self, wx: float, wy: float, tol_x: int = 20) -> Optional[Ladder]:
        for l in self.ladders:
            if abs(wx - l.x) <= tol_x and l.y1 - 10 <= wy <= l.y2 + 10:
                return l
        return None

    # -----------------------------------------------------------
    # 画拓扑图
    # -----------------------------------------------------------
    def paint_minimap(self, img, offset_x, offset_y, scale):
        """按与世界坐标标注相同的变换，把小地图画在底层。"""
        if self.canvas is None:
            return
        canvas = self.canvas
        if canvas.ndim == 2:
            canvas = cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGRA)
        elif canvas.shape[2] == 3:
            canvas = cv2.cvtColor(canvas, cv2.COLOR_BGR2BGRA)
        matrix = np.array([[scale * self.world_w / self.canvas_w, 0, offset_x - self.center_x * scale],
                           [0, scale * self.world_h / self.canvas_h, offset_y - self.center_y * scale]])
        warped = cv2.warpAffine(canvas, matrix, (img.shape[1], img.shape[0]))
        alpha = warped[:, :, 3:4].astype(np.float32) * (0.65 / 255)
        img[:] = img * (1 - alpha) + warped[:, :, :3] * alpha

    def render_topology(self, scale: float = 0.5, player: Optional[Tuple[int, int]] = None, live_mobs=None, spawns=True,
                        route=None, *, show_boundaries=True, show_minimap=False, return_origin=False,
                        current_platform=None):
        """
        画出平台、梯子、传送门、怪物生成点。scale = 世界 px → 图片 px。
        live_mobs：画面上侦测到、投影到地图的怪 [(x, y, 平台id, 怪物id), ...]，画成红点并标每层数量。
        """
        xs = [p.x_min for p in self.platforms] + [p.x_max for p in self.platforms]
        ys = [p.y for p in self.platforms] + [l.y1 for l in self.ladders]
        pad = 60
        x0, y0 = min(xs) - pad, min(ys) - pad * 2
        x1, y1 = max(xs) + pad, max(ys) + pad
        if show_minimap and self.canvas is not None:
            x0, y0 = min(x0, -self.center_x), min(y0, -self.center_y)
            x1, y1 = max(x1, self.world_w - self.center_x), max(y1, self.world_h - self.center_y)
        origin = (x0, y0, scale)
        if not return_origin:
            self.topo_origin = origin
        W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
        img = np.full((H, W, 3), 30, np.uint8)
        if show_minimap and self.canvas is not None:
            key = (origin, W, H)
            cached = getattr(self, "_topo_minimap_bg", None)
            if cached is not None and cached[0] == key:
                img[:] = cached[1]
            else:
                self.paint_minimap(img, -x0 * scale, -y0 * scale, scale)
                self._topo_minimap_bg = (key, img.copy())

        def P(wx, wy):
            return int((wx - x0) * scale), int((wy - y0) * scale)

        for p in self.platforms:
            for s in p.segments:
                color = (230, 220, 50) if p.id == current_platform else (200, 200, 200)
                cv2.line(img, P(s["x1"], s["y1"]), P(s["x2"], s["y2"]), color,
                         3 if p.id == current_platform else 2)
            cv2.putText(img, f"P{p.id}", P(p.x_min, p.y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
        if show_boundaries:
            for f in (self.raw.get("footholds") or {}).values():          # #49 墙（竖的 foothold）：红色
                if abs(f["x2"] - f["x1"]) < 2 and abs(f["y2"] - f["y1"]) >= 8:
                    cv2.line(img, P(f["x1"], f["y1"]), P(f["x2"], f["y2"]), (60, 60, 230), 2)
        for l in self.ladders:
            col = (0, 165, 255) if getattr(l, "uf", 1) else (0, 90, 255)    # uf=0（顶端出不去）：深橘、标 uf0
            cv2.line(img, P(l.x, l.y1), P(l.x, l.y2), col, 2 if getattr(l, "uf", 1) else 3)
            cv2.putText(img, f"L{l.id}" + ("" if getattr(l, "uf", 1) else " uf0"), P(l.x + 6, l.y1 + 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, col, 1)
        for po in self.portals:
            if po.get("type") == 2:
                cv2.circle(img, P(po["x"], po["y"] - 20), 6, (255, 150, 0), 2)
        for m in (self.mobs if spawns else []):   # 地图资料里的生成点：小、暗（即时侦测到的怪另外画成大红点）
            color = (70, 70, 130) if live_mobs is not None else ((80, 80, 255) if m["id"] == 6230602 else (80, 255, 80))
            cv2.circle(img, P(m["x"], m["y"] - 8), 2 if live_mobs is not None else 3, color, -1)
        if live_mobs is not None:
            counts = {}
            for wx, wy, pid, _ in live_mobs:
                cv2.circle(img, P(wx, wy - 10), 5, (40, 40, 255), -1)
                cv2.circle(img, P(wx, wy - 10), 5, (255, 255, 255), 1)
                if pid:
                    counts[pid] = counts.get(pid, 0) + 1
            for p in self.platforms:
                n = counts.get(p.id, 0)
                if n:
                    cv2.putText(img, f"x{n}", P(p.x_max - 40, p.y - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                                (80, 80, 255), 2)
        if route:                                 # 巡图路线：紫色连线＋站序号
            byid = {p.id: p for p in self.platforms}
            pts = []
            for it in route:
                p = byid.get(it["p"] if isinstance(it, dict) else int(it))
                if p is None:
                    continue
                x = it.get("x") if isinstance(it, dict) else None
                pts.append(P(p.center_x if x is None else x, p.y - 24))
            for a, b in zip(pts, pts[1:]):
                cv2.arrowedLine(img, a, b, (230, 120, 200), 1, cv2.LINE_AA, tipLength=0.08)
            for n, pt in enumerate(pts, 1):
                cv2.circle(img, pt, 8, (150, 60, 140), -1)
                cv2.circle(img, pt, 8, (255, 200, 255), 1)
                t = str(n)
                cv2.putText(img, t, (pt[0] - 4 * len(t), pt[1] + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35,
                            (255, 255, 255), 1, cv2.LINE_AA)
        if player:
            cv2.circle(img, P(*player), 6, (0, 255, 255), -1)
            cv2.putText(img, "YOU", P(player[0] + 8, player[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        return (img, origin) if return_origin else img


if __name__ == "__main__":
    import sys
    md = MapData(sys.argv[1] if len(sys.argv) > 1 else "101030112.json")
    print(f"{md.name} ({md.id})  canvas={md.canvas_w}x{md.canvas_h}  "
          f"1 小地图px ≈ {md.world_px_per_minimap_px[0]:.1f} x {md.world_px_per_minimap_px[1]:.1f} 世界px")
    for p in md.platforms:
        print(f"  P{p.id}: x {p.x_min}~{p.x_max}  y={p.y}")
    for l in md.ladders:
        print(f"  L{l.id}: x={l.x}  y {l.y1}~{l.y2}  ({'梯子' if l.is_ladder else '绳子'})")
    cv2.imencode(".png", md.render_topology())[1].tofile(_layout.locate("平台图.png"))
    print("已输出 平台图.png")
