"""
多梯子地图的寻路（导航图 + Dijkstra）
====================================
节点：平台 ("P", id) 和 梯子/绳子 ("L", id)
边（动作）：
  walk_step      相邻平台（中间有矮墙/台阶）：走过去，往上的台阶要跳
  walk_off       走出平台边缘，掉到下面的平台
  down_jump      在 x 处 ↓+跳，掉到正下方的平台
  jump_up        在 x 处原地往上跳，穿过上方平台落在上面
  jump_across    助跑跳到旁边的平台（同高或稍高/稍低）
  grab           站在梯子正下方（或正上方）按上/下抓梯子（梯子底端比头高时会跳起来抓）
  jump_to_ladder 从平台边缘跳到旁边的梯子
  climb_exit     在梯子上爬到某高度离开：爬到顶/底直接上平台，或往左右跳到旁边的平台

只用地图 JSON 的 footholds / ladderRopes 算，和游戏画面无关，可以离线测试：
  python 地图与寻路/寻路层.py 105090312.json
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))


import heapq
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class Edge:
    kind: str
    frm: Tuple[str, int]
    to: Tuple[str, int]
    cost: float
    x: Optional[float] = None          # 动作位置（平台上要走到的 x）
    dir: Optional[str] = None          # left / right / up / down
    y: Optional[float] = None          # climb_exit：目标平台在梯子旁的表面高度
    extra: dict = field(default_factory=dict)

    def __str__(self):
        a = f"{self.frm[0]}{self.frm[1]}→{self.to[0]}{self.to[1]}"
        bits = [self.kind]
        if self.x is not None:
            bits.append(f"x={int(self.x)}")
        if self.dir:
            bits.append(self.dir)
        return f"{a} [{' '.join(bits)}]"


KIND_ZH = {"walk_step": "走过台阶", "walk_off": "走下边缘", "down_jump": "下跳", "jump_up": "往上跳",
           "jump_across": "跳到旁边", "grab": "抓梯子", "jump_to_ladder": "跳上梯子", "climb_exit": "爬梯子",
           "portal": "图内传送门", "teleport": "瞬移", "rope_transfer": "横跳换绳"}


def describe(e: Edge) -> str:
    a = f"{'P' if e.frm[0] == 'P' else 'L'}{e.frm[1]}"
    b = f"{'P' if e.to[0] == 'P' else 'L'}{e.to[1]}"
    s = f"{a}→{b} {KIND_ZH.get(e.kind, e.kind)}"
    if e.x is not None and e.kind not in ("climb_exit",):
        s += f"@x={int(e.x)}"
    if e.kind == "climb_exit" and e.dir in ("left", "right"):
        s += f"（往{'左' if e.dir == 'left' else '右'}跳）"
    return s


import 地图与寻路.绳梯物理 as rope85
from 地图与寻路.绳梯物理 import vertical,landing_time, on_level as rope_takeoff


def _connected_riser(left, right, x, y_left, y_right, footholds):
    """只接受两端属于实际平台、双向索引一致且单调连续的分段台阶。"""
    for start in left.segments:
        if (start["x2"], start["y2"]) != (x, y_left):
            continue
        current = start
        y = y_left
        count = 0
        while y != y_right:
            nxt = footholds.get(str(current.get("next")))
            if not nxt or nxt.get("prev") != current.get("id"):
                break
            if (nxt["x1"], nxt["x2"], nxt["y1"]) != (x, x, y):
                break
            if not 0 < (nxt["y2"] - y) / (y_right - y) <= 1:
                break
            current, y = nxt, nxt["y2"]
            count += 1
        if count >= 2 and y == y_right and any(
            end.get("id") == current.get("next") and end.get("prev") == current.get("id")
            and (end["x1"], end["y1"]) == (x, y) for end in right.segments
        ):
            return True
    return False


class NavGraph:
    LAYER_KINDS = ("grab", "climb_exit", "jump_to_ladder", "down_jump", "walk_off", "jump_up", "jump_across",
                   "portal", "teleport")

    def __init__(self, md, phys: dict, exit_above: float = 48, layer_cost: float = 0.7, tele=None):
        self.md = md
        self.ph = phys
        self.exit_above = exit_above
        self.layer_cost = layer_cost               # 换层（爬梯 / 跳 / 下跳…）额外成本：两条路差不多时优先走平地（#25）
        self.risk: Dict[str, float] = {}           # 学到的危险度（#25）：常失败的边加成本，存档、会慢慢消退
        self.tele = tele                           # 瞬移（#34）：{"key":…, "dist":…}；None＝不用
        self.plat = {p.id: p for p in md.platforms}
        self.lad = {l.id: l for l in md.ladders}
        self.edges: Dict[Tuple[str, int], List[Edge]] = {}
        self.penalty: Dict[str, float] = {}        # 执行失败的边暂时加成本
        self.samples = {}
        self._build()

    # ------------------------------------------------------------------
    def s(self, p, x):
        return p.surface_y_at(x)

    def can_drop_at(self, edge, x):
        """确认垂直下跳的首个落点仍是目标平台。"""
        source, target = self.plat[edge.frm[1]], self.plat[edge.to[1]]
        if not (source.x_min + 8 <= x <= source.x_max - 8
                and target.x_min + 8 <= x <= target.x_max - 8):
            return False
        top, bottom = self.s(source, x), self.s(target, x)
        return (self._first_below(x, top, exclude=source) is target
                and not any(abs(rope.x - x) < 35 and rope.y1 < bottom and rope.y2 > top
                            for rope in self.md.ladders))

    def _first_below(self, x, y, exclude=None):
        """x 处、y 下方第一个平台（掉下去会落在哪）。"""
        best, by = None, None
        for p in self.md.platforms:
            if p is exclude or not (p.x_min <= x <= p.x_max):
                continue
            sy = self.s(p, x)
            if sy > y + 4 and (by is None or sy < by):
                best, by = p, sy
        return best

    def _first_above(self, x, y, exclude=None):
        best, by = None, None
        for p in self.md.platforms:
            if p is exclude or not (p.x_min + 8 <= x <= p.x_max - 8):
                continue
            sy = self.s(p, x)
            if sy < y - 4 and (by is None or sy > by):
                best, by = p, sy
        return best

    def _can_jump(self, dist, rise):
        """助跑跳：水平 dist、往上 rise（负＝往下）做得到吗？用抛物线算落到该高度时已经飞了多远。"""
        t_land=landing_time(self.ph,rise)
        return t_land is not None and self.ph["walk"] * t_land * 0.85 >= dist

    def _jump_landing_margin(self, source, target, edge_x, side):
        """抽样下降轨迹，给跨台路线一个落点余量估计。"""
        velocity = abs(self.ph["v0"])
        gravity = self.ph.get("gravity",2000.0)
        sign = 1 if side == "right" else -1
        walk = self.ph["walk"] * 0.85
        margin = None
        for inset in (8, 16, 24):
            x0 = edge_x - sign * inset
            if not source.x_min <= x0 <= source.x_max:
                continue
            y0 = self.s(source, x0)
            previous_y = y0 - velocity ** 2 / (2 * gravity)
            t = velocity / gravity
            while t < 2.0:
                t += 0.02
                x = x0 + sign * walk * t
                y = y0 + vertical(self.ph,t,gravity)
                crossed = [(self.s(p, x), p.id) for p in self.md.platforms if p is not source
                           and p.x_min <= x <= p.x_max and previous_y <= self.s(p, x) <= y]
                if crossed:
                    if min(crossed)[1] == target.id:
                        room = min(x - target.x_min, target.x_max - x)
                        margin = room if margin is None else max(room, margin)
                    break
                previous_y = y
        return margin

    def _add(self, e: Edge):
        lst = self.edges.setdefault(e.frm, [])
        for i, o in enumerate(lst):              # 同一对节点同一种动作只留最便宜的
            if o.to == e.to and o.kind == e.kind:
                if e.cost < o.cost:
                    lst[i] = e
                return
        lst.append(e)

    def _wall_between(self, x0, x1, y_top, y_bot):
        """#44：x0～x1 之间（不含两端 3px）有没有垂直墙，挡住 y_top～y_bot 这段高度（人飞过去 / 走过去的脚底高度）。"""
        lo, hi = min(x0, x1) + 3, max(x0, x1) - 3
        for wx, wy0, wy1 in getattr(self, "_walls", ()):
            if lo < wx < hi and wy0 < y_bot - 4 and wy1 > y_top + 4:
                return True
        return False

    def _build(self):
        H, R, W = self.ph["height"], self.ph["reach"], self.ph["walk"]
        plats = self.md.platforms
        walls = [f for f in self.md.raw.get("footholds", {}).values() if abs(f["x2"] - f["x1"]) < 2]
        self._walls = rope85.walls_of(self.md)

        # (a) 首尾相接的平台（中间是墙/台阶）
        adj_ends = set()
        for A in plats:
            for B in plats:
                if A is B or abs(A.x_max - B.x_min) > 3:
                    continue
                xa, xb = A.x_max, B.x_min
                ya, yb = self.s(A, xa), self.s(B, xb)
                dy = ya - yb                          # >0：B 比较高
                wall = any(abs(w["x1"] - xa) <= 3 and min(w["y1"], w["y2"]) <= min(ya, yb) + 12
                           and max(w["y1"], w["y2"]) >= max(ya, yb) - 12 for w in walls)
                if (not wall and xa == xb and 15 < abs(dy) <= 120
                        and str(self.md.id) in {"200010300", "211042200"}
                        and _connected_riser(A, B, xa, ya, yb, self.md.raw["footholds"])):
                    # 已核验的分段立面只补下行，保留原本的上行跳跃、下跳与落点判定。
                    self._has_split_steps = True
                    src, dst, direction = (A, B, "right") if dy < 0 else (B, A, "left")
                    self._add(Edge("walk_step", ("P", src.id), ("P", dst.id), 0.6,
                                   x=xa, dir=direction, extra={"up": False, "split_step": True}))
                if not wall and abs(dy) > 15:
                    continue                          # 只是 x 刚好一样，其实上下差很多
                adj_ends.add((A.id, "R"))
                adj_ends.add((B.id, "L"))
                # A → B（往右）
                if dy <= H * 0.85:
                    self._add(Edge("walk_step", ("P", A.id), ("P", B.id), 0.6 + (0.6 if dy > 3 else 0),
                                   x=xa, dir="right", extra={"up": dy > 3}))
                # B → A（往左）
                if -dy <= H * 0.85:
                    self._add(Edge("walk_step", ("P", B.id), ("P", A.id), 0.6 + (0.6 if dy < -3 else 0),
                                   x=xb, dir="left", extra={"up": dy < -3}))

        for A in plats:
            # (b) 走出边缘掉下去
            for side, xe, d in (("L", A.x_min, "left"), ("R", A.x_max, "right")):
                if (A.id, side) in adj_ends:
                    continue
                xo = xe - 20 if d == "left" else xe + 20
                B = self._first_below(xo, self.s(A, xe), exclude=A)
                if B is not None and self._wall_between(xe - (6 if d == "right" else -6), xo + (6 if d == "right" else -6),
                                                        self.s(A, xe) - 40, self.s(A, xe) + 30):
                    B = None                              # 边缘外面是墙：走不下去（#44）
                if B is not None:
                    self._add(Edge("walk_off", ("P", A.id), ("P", B.id), 0.8 + (self.s(B, xo) - self.s(A, xe)) / 600,
                                   x=xe, dir=d))
            # (c) 下跳 / (d) 往上跳：沿平台取样
            best_down, best_up = {}, {}
            spans = {}                                   # 下跳区间：落到同一个平台的连续 x
            x = A.x_min + 16
            while x <= A.x_max - 16:
                ya = self.s(A, x)
                B = self._first_below(x, ya, exclude=A)
                if B is not None and B.x_min + 14 <= x <= B.x_max - 14:
                    yb = self.s(B, x)
                    # 下跳路线上有绳子/梯子（左右 35px 内）→ 掉下去会被接住，这个点不用
                    near_rope = any(abs(L.x - x) < 35 and L.y1 < yb and L.y2 > ya for L in self.md.ladders)
                    if not near_rope:
                        margin = min(x - B.x_min, B.x_max - x, x - A.x_min, A.x_max - x)
                        if B.id not in best_down or margin > best_down[B.id][1]:
                            best_down[B.id] = (x, margin, yb - ya)
                        lo_hi = spans.setdefault(B.id, [])
                        if lo_hi and x - lo_hi[-1][1] <= 8:
                            lo_hi[-1][1] = x
                        else:
                            lo_hi.append([x, x])
                C = self._first_above(x, ya, exclude=A)
                if C is not None:
                    dh = ya - self.s(C, x)
                    margin = min(x - C.x_min, C.x_max - x)
                    if dh <= H * 0.80 and margin >= 10:
                        key = (dh > H * .75, round(dh / 12), -margin)
                        if C.id not in best_up or key < best_up[C.id][1]:
                            best_up[C.id] = (x, key, "right" if C.center_x > x else "left")
                x += 8
            for bid, (bx, _, fall) in best_down.items():
                seg = next((sp for sp in spans.get(bid, []) if sp[0] <= bx <= sp[1]), [bx, bx])
                lo, hi = seg[0] + 20, seg[1] - 20                 # 区间两端各留 20px
                if lo > hi:
                    lo = hi = bx
                self._add(Edge("down_jump", ("P", A.id), ("P", bid), 1.0 + fall / 600, x=bx,
                               extra={"lo": lo, "hi": hi, "bands85": ((lo,hi),)+tuple(
                                   (a+20,b-20) for a,b in spans[bid] if [a,b]!=seg and b-a>=48)}))
            for cid, (cx, rank, toward) in best_up.items():
                # 保留至少 20% 高度余量。边界高度只允许对齐后原地起跳。
                extra={"vertical_only":True} if rank[0] else {"toward":toward}
                self._add(Edge("jump_up", ("P", A.id), ("P", cid), 1.8 if rank[0] else 1.3, x=cx, extra=extra))

            # (e) 跳到旁边（不相接、或只重叠一点点的平台；可以往上斜跳）
            for B in plats:
                if B is A:
                    continue
                if B.x_max > A.x_max and B.x_min > A.x_max - 40:
                    gap, xa, xb, d = B.x_min - A.x_max, A.x_max, max(B.x_min, A.x_max), "right"
                elif B.x_min < A.x_min and B.x_max < A.x_min + 40:
                    gap, xa, xb, d = A.x_min - B.x_max, A.x_min, min(B.x_max, A.x_min), "left"
                else:
                    continue
                if (A.id, "R" if d == "right" else "L") in adj_ends and abs(gap) <= 3:
                    continue                              # 首尾相接的已经是 walk_step
                rise = self.s(A, xa) - self.s(B, xb)      # >0：B 比较高
                if rise > H * 0.85 or rise < -H * 3:
                    continue
                if gap <= 0 and rise < 15:
                    continue                              # 重叠又不比较高：用走的/下跳就好
                ya_, yb_ = self.s(A, xa), self.s(B, xb)
                if gap > 6 and self._wall_between(xa, xb, min(ya_, yb_) - H * 0.6, max(ya_, yb_) - 8):
                    continue                              # 中间有墙挡着（#44）
                if self._can_jump(max(gap, 0) + 12, rise):
                    margin = self._jump_landing_margin(A, B, xa, d)
                    self._add(Edge("jump_across", ("P", A.id), ("P", B.id), 1.6 + max(gap, 0) / W + max(rise, 0) / 200,
                                   x=xa, dir=d, extra={"landing_margin": margin}))

        # (g) 图内传送门（#33）：目标地图就是本图（或 999999999）、目标门在这张图里
        try:
            mid = int(str(self.md.id))
        except Exception:
            mid = None
        ports = list(getattr(self.md, "portals", []) or [])
        byname = {}
        for po in ports:
            byname.setdefault(str(po.get("portalName") or po.get("pn") or ""), []).append(po)
        for po in ports:
            tn = str(po.get("toName") or po.get("tn") or "")
            tm = po.get("toMap", po.get("tm"))
            if not tn or int(po.get("type", po.get("pt", 0)) or 0) == 0:
                continue
            if tm not in (mid, 999999999, str(mid)):
                continue
            dsts = [d for d in byname.get(tn, []) if d is not po]
            if not dsts:
                continue
            d = dsts[0]
            A = self.md.find_platform(po["x"], po["y"] - 2, 60, 60)
            B = self.md.find_platform(d["x"], d["y"] - 2, 60, 60)
            if A is None or B is None or A.id == B.id:
                continue
            self._add(Edge("portal", ("P", A.id), ("P", B.id), 1.2, x=po["x"], extra={"to_x": d["x"]}))

        # (h) 瞬移（#34，法师）：同高左右平台的空隙、正上 / 正下方距离内的平台
        tl = self.tele
        if tl and tl.get("dist"):
            D = float(tl["dist"])
            for A in plats:
                for B in plats:
                    if B is A:
                        continue
                    if B.x_min > A.x_max:                  # B 在右边
                        gap, xa, xb, d = B.x_min - A.x_max, A.x_max, B.x_min, "right"
                    elif B.x_max < A.x_min:
                        gap, xa, xb, d = A.x_min - B.x_max, A.x_min, B.x_max, "left"
                    else:
                        gap = None
                    if gap is not None and self._wall_between(xa, xb, self.s(A, xa) - 60, self.s(A, xa) - 4):
                        gap = None                         # 中间有墙，瞬移过不去（#44）
                    if gap is not None:
                        rise = self.s(A, xa) - self.s(B, xb)
                        if gap + 30 <= D and abs(rise) <= 30 and (B.x_max - B.x_min) >= 40:
                            self._add(Edge("teleport", ("P", A.id), ("P", B.id), 0.8 + gap / 600,
                                           x=xa - 10 if d == "right" else xa + 10, dir=d))
                        continue
                    # 上下重叠：往上 / 往下瞬移
                    lo, hi = max(A.x_min, B.x_min) + 20, min(A.x_max, B.x_max) - 20
                    if lo > hi:
                        continue
                    xm = (lo + hi) / 2
                    dy = self.s(A, xm) - self.s(B, xm)       # >0：B 在上面
                    if 40 <= abs(dy) <= D * 0.8:
                        mid_p = self._first_above(xm, self.s(A, xm), exclude=A) if dy > 0 else \
                            self._first_below(xm, self.s(A, xm), exclude=A)
                        if mid_p is B:                       # 中间没有别的平台挡着
                            self._add(Edge("teleport", ("P", A.id), ("P", B.id), 0.9, x=xm,
                                           dir="up" if dy > 0 else "down"))

        # (f) 梯子
        def approaches(p,ladder):
            return rope85.approaches(self.ph,p,ladder,walls=self._walls,platforms=plats,
                                     preferred=self.ph.get("rope_preferred",70))
        for L in self.md.ladders:
            lnode = ("L", L.id)
            climb_v = max(60.0, W * 0.7)
            under = []
            for P in plats:
                if P.x_min - 4 <= L.x <= P.x_max + 4:
                    sy = self.s(P, min(max(L.x, P.x_min), P.x_max))
                    if abs(sy - L.y1) <= 25:                         # 梯子顶端 = 平台
                        self._add(Edge("grab", ("P", P.id), lnode, 2.0, x=L.x, dir="down"))
                        self._add(Edge("climb_exit", lnode, ("P", P.id), 0.5 + (L.y2 - L.y1) / climb_v / 2,
                                       y=sy, dir=None, extra={"end": "top"}))
                    elif L.y1 + 25 < sy <= L.y2 + 6:                 # 梯子穿过/落在平台上
                        self._add(Edge("grab", ("P", P.id), lnode, 2.0, x=L.x, dir="up"))
                        self._add(Edge("climb_exit", lnode, ("P", P.id), 0.5 + (L.y2 - L.y1) / climb_v / 2,
                                       y=sy, dir=None, extra={"end": "bottom"}))
                    elif L.y2 + 6 < sy:
                        under.append((sy, P))
            if under:                                                # 梯子底端在空中：最近的下方平台
                sy, P = min(under, key=lambda t: t[0])
                vertical_ok = rope85.upright(self.ph,sy,L)
                choices = approaches(P,L) if sy-L.y2>20 else ()
                if vertical_ok or choices:
                    self._add(Edge("grab", ("P", P.id), lnode, 2.8, x=L.x, dir="up",
                                   extra=dict(jump=True,launches85=choices,upright85=vertical_ok)))
                self._add(Edge("climb_exit", lnode, ("P", P.id), 1.0 + (L.y2 - L.y1) / climb_v / 2,
                               y=sy, dir=None, extra={"end": "drop"}))
            # 旁边的平台：跳上 / 跳下梯子
            for Q in plats:
                if Q.x_min - 4 <= L.x <= Q.x_max + 4:
                    continue
                if Q.x_max < L.x:
                    e, d_in, d_out = Q.x_max, "right", "left"
                else:
                    e, d_in, d_out = Q.x_min, "left", "right"
                gap = abs(L.x - e)
                # Limit route generation to nearby ropes. Distant free falls are not running jumps.
                if gap > R:
                    continue
                sq = self.s(Q, e)
                if L.y1 <= sq - 30:
                    choices = approaches(Q,L)
                    if choices:
                        self._add(Edge("jump_to_ladder", ("P", Q.id), lnode, 3.0 + gap / W,
                                       x=e,dir=d_in,extra=dict(launches85=choices)))
                if gap > R*.75:
                    continue
                if L.y1 - 10 <= sq - self.exit_above <= L.y2 + 10:
                    self._add(Edge("climb_exit", lnode, ("P", Q.id), 1.5, y=sq, dir=d_out,
                                   extra={"end": "side"}))

        # 向更高的绳子接力，按当前角色物理计算抓绳时的高度。
        jump_v0 = -abs(self.ph["v0"])
        gravity = jump_v0 ** 2 / (2 * H)
        for source in self.md.ladders:
            for dest in self.md.ladders:
                gap = abs(dest.x - source.x)
                # Similar-height suspended ropes can form a detour when a floor jump is too low.
                lateral = abs(dest.y1-source.y1)<=4
                if (not lateral and dest.y1 >= source.y1 - 25) or not 28 <= gap <= R * 0.8:
                    continue
                travel = gap / W
                dy = rope85.vertical(self.ph,travel,gravity)
                lo = max(source.y1 + 26, dest.y1 + 30 - dy)
                hi = min(source.y2 - 26, dest.y2 - 30 - dy)
                if hi - lo < 16:
                    continue
                launch = (lo + hi) / 2
                apex_t = min(travel, -jump_v0 / gravity)
                top = launch + rope85.vertical(self.ph,apex_t,gravity)
                if lateral:
                    left,right=sorted((source.x,dest.x))
                    if (hi-lo<40 or any(left<l.x<right for l in self.md.ladders)
                            or any(p.x_min<right and p.x_max>left and top-45<=p.y<=launch+40 for p in plats)):
                        continue
                if self._wall_between(source.x, dest.x, top - 35, launch):
                    continue
                side = "right" if dest.x > source.x else "left"
                cost = 0.9 + travel + (source.y2 - launch) / max(60.0, W * 0.7)
                self._add(Edge("rope_transfer", ("L", source.id), ("L", dest.id),
                               cost, dir=side, y=launch,extra={'relay85':lateral}))

    # ------------------------------------------------------------------
    def transfer_risk85(self, edge):
        """Seconds of recovery risk for an optional precision jump, never block connectivity."""
        if edge.kind != "jump_across" or not getattr(self,"plat",None):return 0.
        if edge.x is None or edge.frm[1] not in self.plat or edge.to[1] not in self.plat:return 0.
        a,b=self.plat[edge.frm[1]],self.plat[edge.to[1]]
        margin=edge.extra.get("landing_margin")
        rise=a.surface_y_at(edge.x)-b.surface_y_at(max(b.x_min,min(edge.x,b.x_max)))
        narrow=b.x_max-b.x_min < max(145,self.ph.get("reach",0)*1.25)
        if narrow and rise>max(20,.4*self.ph.get("height",80)):
            return 16. if margin is None or margin<20 else 14.
        return 3. if margin is None or margin<12 else 0.

    def path(self, start, goal_pid: int, start_x: Optional[float] = None, *,
             blocked_edges=(), prefer_safe_transfers=False, dynamic85=None) -> Optional[List[Edge]]:
        # 先完全沿用原图；仅原图断路时再考虑分段台阶，仍执行禁入与封边规则。
        args = (start, goal_pid, start_x, blocked_edges, prefer_safe_transfers, dynamic85)
        result = self._search_path(*args, allow_split=False)
        if result is None and getattr(self, "_has_split_steps", False):
            return self._search_path(*args, allow_split=True)
        return result

    def _search_path(self, start, goal_pid, start_x, blocked_edges,
                     prefer_safe_transfers, dynamic85, *, allow_split):
        """Dijkstra。start = ("P", id) 或 ("L", id)。"""
        avoid=getattr(self.md,"avoid50",())
        goal = ("P", goal_pid)
        if start == goal:
            return []
        W = self.ph["walk"]
        # 同一平台不同落点的下一段步行时间可能完全不同。
        import 地图与寻路.地图导航规则 as atlas85
        rules = getattr(self.md, 'atlas85', None)
        preferences = atlas85.preferences(rules, goal, getattr(self.md,'recover85',False)) if rules else {}
        # A failed preferred edge must yield to the existing retry penalties.
        if preferences and self.penalty:
            for node, edges in self.edges.items():
                if any(atlas85.match(edge,preferences) and self.penalty.get(str(edge),0)>0 for edge in edges):
                    preferences.pop(atlas85.name(node),None)
        origin = (start, start_x)
        dist = {origin: (0, 0., 0, 0)}
        prev = {}
        pq = [(dist[origin], 0, origin)]
        n = 0
        while pq:
            metric, _, state = heapq.heappop(pq)
            if metric != dist.get(state):
                continue
            overrides, d, ropes, hops = metric
            u, entry = state
            if u == goal:
                out = []
                while state != origin:
                    state, action = prev[state]
                    out.append(action)
                return out[::-1]
            for e in self.edges.get(u, []):
                if not allow_split and e.extra.get("split_step"):
                    continue
                if rules and not atlas85.allowed(e, rules, getattr(self.md,'flower85',False)):
                    continue
                if e.extra.get("vertical_only") and not prefer_safe_transfers:
                    continue
                if e.to[0]=="P" and e.to[1] in avoid:continue
                if blocked_edges and str(e) in blocked_edges:
                    continue
                c = e.cost + self.penalty.get(str(e), 0.0) + self.risk.get(str(e), 0.0)
                if prefer_safe_transfers:
                    c += self.extra_seconds(e) + self.transfer_risk85(e)
                    if e.kind=='down_jump' and getattr(self.md,'roles63',{}).get(goal_pid,('',))[0]=='主平台' and e.to==goal:
                        c=max(.1,c-.4)
                    if getattr(self,'route_learner',None):
                        from 战斗与巡逻.决策层 import route_bias
                        c+=route_bias(self.route_learner,e)
                    if e.kind in ("down_jump","jump_across") and e.x is not None:
                        # A raised ledge over the launch area can change support before takeoff.
                        src = self.plat[e.frm[1]]
                        lo,hi = (e.extra.get("lo",e.x),e.extra.get("hi",e.x)) if e.kind=="down_jump" else (e.x-10,e.x+10)
                        for ledge in self.plat.values():
                            if ledge.id in (src.id,e.to[1]) or not 0 < src.y-ledge.y <= 72:
                                continue
                            overlap = min(hi,ledge.x_max)-max(lo,ledge.x_min)
                            if hi-lo >= 16 and overlap >= .25*(hi-lo):
                                c += 8.0
                                break
                if prefer_safe_transfers and e.kind == "walk_off":
                    # A narrow gap may carry the avatar onto the opposite lip.
                    if e.x is not None and any(0 < (p.x_min-e.x if e.dir=="right" else e.x-p.x_max) < 48
                            and abs(p.y-self.plat[e.frm[1]].y)<20 for p in self.plat.values()):
                        c += 4.0
                    if any(other.kind == "down_jump" and other.to == e.to and str(other) not in blocked_edges
                           for other in self.edges[u]):
                        c += 2.5
                if prefer_safe_transfers and e.kind == "jump_across" and e.to != goal:
                    source, landing = self.plat[e.frm[1]], self.plat[e.to[1]]
                    margin = e.extra.get("landing_margin")
                    if landing.x_max - landing.x_min < 120 and landing.y - source.y > 80:
                        c += 6.0
                    elif margin is None or margin < 16:
                        c += 2.0  # 跨大落差踩窄台只作备选，优先走有绳或宽落点的路线。
                if e.kind in self.LAYER_KINDS:
                    c += self.layer_cost
                landing = self._land_x(e) if e.to[0] == "P" else None
                if u[0] == "P" and e.x is not None:      # 在平台上要先走到动作位置
                    px = entry
                    if px is None:
                        px = self.plat[u[1]].center_x
                    jump = rope85.select(e.extra.get("launches85",()),px)
                    if dynamic85 is not None and state==origin and entry is not None and not preferences:
                        from 地图与寻路.平台转移 import first
                        chosen=first(self,e,px,jump,dynamic85)
                        if chosen is None:continue
                        e,approach,landing=chosen
                        c+=approach/W
                    else:
                        c += abs(px - (jump.x if jump else e.x)) / W
                dest = (e.to, landing)
                deviation = bool(preferences and atlas85.name(u) in preferences and not atlas85.match(e, preferences))
                # Only use a same-height relay as a fallback. Honor explicit preferred edges.
                detour=bool(e.extra.get("relay85")) and not atlas85.match(e,preferences)
                nd = (overrides + int(deviation) + int(detour), d + max(0., c), ropes + int(e.to[0] == "L"), hops + 1)
                if dest not in dist or nd < dist[dest]:
                    dist[dest] = nd
                    prev[dest] = (state, e)
                    n += 1
                    heapq.heappush(pq, (nd, n, dest))
        return None

    def record(self, edge, elapsed, success, start_x):
        from collections import deque
        self.cost_generation=getattr(self,"cost_generation",0)+1
        import time
        if not hasattr(self,"recorded72"):self.recorded72={}
        self.recorded72[str(edge)]=time.monotonic()
        history = self.samples.setdefault(str(edge), deque(maxlen=20))
        approach = abs(edge.x - start_x) / self.ph["walk"] if edge.x is not None and start_x is not None and edge.frm[0] == "P" else 0
        history.append((success, elapsed, max(0, elapsed - approach)))
        wins = sum(row[0] for row in history)
        avg = sum(duration for ok,duration,_ in history if ok)/wins if wins else None
        return f"成功{wins}/{len(history)}" + (f" 成功平均{avg:.2f}s" if avg is not None else "")

    def extra_seconds(self, edge):
        import time
        value=NavGraph._raw_extra_seconds(self,edge)
        stamp=getattr(self,"recorded72",{}).get(str(edge))
        if stamp is None or self.samples[str(edge)][-1][0]:return value
        age=time.monotonic()-stamp
        return value*max(0.,min(1.,(90-age)/75))

    def _raw_extra_seconds(self, edge):
        history = self.samples.get(str(edge), ())
        # Two observed failed transfers are stronger evidence than the geometric
        # estimate. Keep a route available if it is the only one, but let a
        # viable alternative win even after the short retry block expires.
        if edge.kind in ("jump_across", "down_jump","jump_up","grab","jump_to_ladder","rope_transfer") and len(history) >= 2 and all(
                not ok for ok, _, _ in list(history)[-2:]):
            recent=list(history)[-6:]
            return 12.0 + 4*max(0,sum(not r[0] for r in recent)-2)
        if edge.kind in ("grab","jump_to_ladder","rope_transfer","down_jump","jump_across","jump_up") and history:
            recent=list(history)[-6:]
            misses=sum(not r[0] for r in recent)
            if misses and not recent[-1][0]:
                return min(10., 2.0+misses*1.5+sum(r[2] for r in recent if not r[0])/len(recent))
        if len(history) < 4:
            return 0
        wins = [duration for ok, _, duration in history if ok]
        slow = max(0, sum(wins) / len(wins) - edge.cost) if wins else 0
        retry = sum(duration for ok, _, duration in history if not ok) / len(history)
        return min(2.0, slow + (0 if self.risk.get(str(edge)) else retry))

    def preview(self, path, x, y):
        points = [(x, y)]
        for edge in path:
            if edge.kind=="rope_transfer":
                x,y=self.lad[edge.frm[1]].x,edge.y
                points.append((x,y))
                points.extend(rope85.arc_points(self.ph,x,y,self.lad[edge.to[1]].x))
                x,y=points[-1]
                continue
            launch=rope85.select(edge.extra.get("launches85",()),x)
            if launch:
                points.append((launch.x,launch.ground))
                points.extend(rope85.points(self.ph,launch,self.lad[edge.to[1]].x))
                x,y=points[-1]
                continue
            if edge.frm[0] == "P" and edge.x is not None:
                x = edge.x
                y = self.plat[edge.frm[1]].surface_y_at(x)
                points.append((x, y))
            if edge.to[0] == "L":
                rope = self.lad[edge.to[1]]
                x, y = rope.x, max(rope.y1, min(rope.y2, y))
            else:
                platform = self.plat[edge.to[1]]
                landing = self._land_x(edge)
                if edge.kind == "jump_across":
                    sign = 1 if edge.dir == "right" else -1
                    t_land=landing_time(self.ph,y-platform.y)
                    if t_land is not None:
                        landing=x+sign*self.ph["walk"]*t_land
                x = min(platform.x_max, max(platform.x_min, landing if landing is not None else x))
                y = platform.surface_y_at(x)
            points.append((x, y))
        return tuple(points)

    def _land_x(self, e: Edge):
        if e.frm[0] == "L":
            return self.lad[e.frm[1]].x
        if e.to[0] == "L":
            return self.lad[e.to[1]].x
        if e.kind in ("walk_step", "walk_off", "jump_across") and e.x is not None:
            return e.x + (30 if e.dir == "right" else -30)
        return e.x

    def path_cost(self, a_pid, b_pid, ax=None):
        p = self.path(("P", a_pid), b_pid, ax)
        if p is None:
            return None
        return sum(e.cost for e in p) + len(p) * 0.3

    def auto_patrol(self, cover_x=450, start_pid=None, cover_y=250):
        """
        依地图的怪物出生点自动排巡逻路线：
          1. 出生点分到各平台（依脚下的 foothold）
          2. 同平台上距离近的出生点并成一站（一站打得到 cover_x 范围）
          3. 用寻路成本排出一圈最短的顺序（最近邻 + 2-opt）
        回传 [{"p": 平台, "x": 站位, "dwell": None, "mobs": 数量}, ...]
        """
        seg2plat = {}
        for p in self.md.platforms:
            for sg in p.segments:
                seg2plat[sg["id"]] = p
        per = {}
        narrow = {p.id for p in self.md.platforms if p.x_max - p.x_min < 50}   # 极窄平台（小地图 2～3 格）不排站
        for m in self.md.mobs:
            p = seg2plat.get(m.get("footholdId")) or self.md.find_platform(m["x"], m["y"] - 2, 40, 40)
            if p is not None and p.id not in narrow and p.id not in getattr(self.md,"avoid50",()):
                per.setdefault(p.id, []).append(m["x"])
        # 每层扫一遍（#26）：有怪的平台排『进来那头、出去那头』两站，中间走过去一路打；平台短就一站
        layers = []
        for pid, xs in per.items():
            p = self.plat[pid]
            m = min(70, (p.x_max - p.x_min) / 2)
            a, b = int(p.x_min + m), int(p.x_max - m)
            ends = [a, b] if b - a >= cover_x * 1.0 else [int((a + b) / 2)]
            layers.append({"p": pid, "x": int((a + b) / 2), "ends": ends, "mobs": len(xs), "dwell": None})
        if not layers:
            return []
        order = self.order_stations([dict(l_) for l_ in layers], start_pid)    # 层的顺序：走一圈最省时间
        by_p = {l_["p"]: l_ for l_ in layers}
        out, prev_x = [], None
        for o in order:
            l_ = by_p[o["p"]]
            ends = list(l_["ends"])
            if len(ends) == 2 and prev_x is not None and abs(ends[1] - prev_x) < abs(ends[0] - prev_x):
                ends.reverse()                             # 从离上一层出口近的那头进来
            for i, ex in enumerate(ends):
                out.append({"p": l_["p"], "x": ex, "dwell": None, "mobs": l_["mobs"] if i == 0 else 0})
            prev_x = ends[-1]
        return out

    def order_stations(self, stations, start_pid=None, fixed_last=False):
        """用寻路成本排出一圈最短的顺序（最近邻 + 2-opt）。fixed_last=True：最后一站固定不动（定点平台）。"""
        stations = list(stations)
        last = stations.pop() if fixed_last and stations else None
        if len(stations) <= 1:
            return stations + ([last] if last else [])
        n = len(stations)
        INF = 1e6
        cost = [[0.0] * n for _ in range(n)]
        for i, a in enumerate(stations):
            for j, b in enumerate(stations):
                if i == j:
                    continue
                if a["p"] == b["p"]:
                    c = abs(a["x"] - b["x"]) / self.ph["walk"]
                else:
                    c = self.path_cost(a["p"], b["p"], a["x"])
                cost[i][j] = INF if c is None else c
        start = 0
        if start_pid is not None:
            cands = [i for i, s in enumerate(stations) if s["p"] == start_pid]
            start = cands[0] if cands else 0
        order, left = [start], set(range(n)) - {start}
        while left:
            cur = order[-1]
            nxt = min(left, key=lambda j: cost[cur][j])
            order.append(nxt)
            left.remove(nxt)

        def tour_len(o):
            return sum(cost[o[i]][o[(i + 1) % n]] for i in range(n))
        best = tour_len(order)
        improved = True
        while improved:
            improved = False
            for i in range(1, n - 1):
                for j in range(i + 1, n):
                    cand = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
                    L = tour_len(cand)
                    if L < best - 1e-6:
                        order, best, improved = cand, L, True
        out = [stations[i] for i in order]
        return out + ([last] if last else [])

    def reachable(self, start_pid):
        import 地图与寻路.地图导航规则 as atlas85
        rules=getattr(self.md,'atlas85',None)
        avoid=getattr(self.md,'avoid50',())
        seen, st = {("P", start_pid)}, [("P", start_pid)]
        while st:
            u = st.pop()
            for e in self.edges.get(u, []):
                if e.to[0]=='P' and e.to[1] in avoid:
                    continue
                if rules and not atlas85.allowed(e,rules,getattr(self.md,'flower85',False)):
                    continue
                if e.to not in seen:
                    seen.add(e.to)
                    st.append(e.to)
        return {v[1] for v in seen if v[0] == "P"}


if __name__ == "__main__":
    import sys
    from 地图与寻路.地图数据 import MapData
    import 战斗与巡逻.核心运行 as bot
    md = MapData(sys.argv[1] if len(sys.argv) > 1 else "101030112.json")
    g = NavGraph(md, bot.physics(), bot.EXIT_ABOVE)
    for k in sorted(g.edges):
        for e in g.edges[k]:
            print(" ", describe(e), f"cost={e.cost:.1f}")
    ids = [p.id for p in md.platforms]
    bad = []
    for a in ids:
        for b in ids:
            if a != b and g.path(("P", a), b) is None:
                bad.append((a, b))
    print("无法到达：", bad or "无")
