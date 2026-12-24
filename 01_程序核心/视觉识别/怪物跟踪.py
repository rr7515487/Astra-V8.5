"""
怪物时序追踪（MOT）：让怪物框稳定、不闪、不跳
=============================================
每次侦测到的框，和上一次的追踪目标配对（预测距离、重叠和运动方向）：
  - 配到：位置 / 大小做平滑（EMA），并估计移动速度
  - 没配到：用速度推算位置撑一下（被打到闪白、被伤害数字盖住时框不会消失）
  - 太久没配到：移除
攻击只看「新鲜」的目标（最近 FRESH_SEC 秒内真的侦测到），推算出来的框只拿来显示，
所以不会对着已经死掉的怪一直放技能。

座标系由呼叫的人决定：挂机时用地图座标（镜头移动不影响），介面显示时用画面座标。
侦测来源可以是模板比对，也可以是之后接上的 YOLO，只要给 (x, y, w, h, 分数, 种类)。
"""
import math
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

ASSOC_DIST = 90          # 配对距离上限（px）
KEEP_SEC = 0.6           # 没侦测到还保留多久（我们一秒大约侦测 3~6 次）
FRESH_SEC = 0.5          # 攻击只看这么久以内真的侦测到的
MAX_MISSES = 3           # 经过最短保留时间后，连续漏检次数上限
MIN_OCCLUSION_SEC = 0.18 # 高频推理时，几帧漏检也留一点时间给原编号接回
LOCK_SEC = 0.15          # 锁定目标后保持多久（避免两只怪之间来回换）


@dataclass
class Track:
    tid: int
    kind: str
    cx: float
    cy: float
    w: float
    h: float
    score: float
    vx: float = 0.0            # px/秒
    vy: float = 0.0
    hits: int = 1
    misses: int = 0
    last_update: float = field(default_factory=time.time)    # 最后一次真的侦测到
    last_predict: float = field(default_factory=time.time)
    measured_center: Optional[Tuple[float, float]] = None

    def __post_init__(self):
        self.measured_center = (self.cx, self.cy)

    def association_cost(self, cx, cy, w, h, kind):
        dx, dy = cx - self.cx, cy - self.cy
        dist = math.hypot(dx, dy)
        distance_cost = dist * (1 if kind == self.kind else 2)
        if distance_cost > ASSOC_DIST:
            return None
        half_w, half_h = (self.w + w) / 2, (self.h + h) / 2
        overlap = max(0, min(w, self.w, half_w - abs(dx))) * max(0, min(h, self.h, half_h - abs(dy)))
        union = max(1, self.w * self.h + w * h - overlap)
        cost = distance_cost + 12 * (1 - overlap / union)
        # Prefer a consistent class and scale where two detections overlap.
        cost += (0 if kind == self.kind else 12)
        cost += 8 * (2 - min(w,self.w)/max(w,self.w) - min(h,self.h)/max(h,self.h))
        px, py = self.measured_center
        mx, my = cx - px, cy - py
        speed, displacement = math.hypot(self.vx, self.vy), math.hypot(mx, my)
        if self.hits >= 3 and speed >= 35 and displacement >= 5:
            alignment = (mx * self.vx + my * self.vy) / (speed * displacement)
            cost += 10 * max(0, -alignment)
        return cost

    @property
    def bbox(self) -> Tuple[int, int, int, int]:
        return int(self.cx - self.w / 2), int(self.cy - self.h / 2), int(self.w), int(self.h)

    @property
    def feet(self) -> Tuple[int, int]:
        return int(self.cx), int(self.cy + self.h / 2)

    def fresh(self, now=None) -> bool:
        age = (time.time() if now is None else now) - self.last_update
        return 0 <= age <= FRESH_SEC and (self.misses < MAX_MISSES or age < MIN_OCCLUSION_SEC)

    def predict(self, now):
        dt = max(0.0, min(0.5, now - self.last_predict))
        if now - self.last_update > 0.3:               # 太久没真的看到：停在原地，不要一直往外推（框会飘离怪物）
            self.last_predict = now
            return
        decay = max(0.2, 1.0 - dt * 3.0)               # 速度随时间衰减，不会一路飘走
        self.cx += self.vx * dt * decay
        self.cy += self.vy * dt * decay
        self.last_predict = now

    def update(self, x, y, w, h, score, now):
        ncx, ncy = x + w / 2.0, y + h / 2.0
        dt = max(0.03, now - self.last_update)
        pcx, pcy = self.measured_center
        ivx, ivy = (ncx - pcx) / dt, (ncy - pcy) / dt
        self.measured_center = (ncx, ncy)
        self.vx = 0.35 * self.vx + 0.65 * max(-400.0, min(400.0, ivx))
        self.vy = 0.35 * self.vy + 0.65 * max(-400.0, min(400.0, ivy))
        self.cx = 0.75 * ncx + 0.25 * self.cx
        self.cy = 0.75 * ncy + 0.25 * self.cy
        self.w = 0.7 * w + 0.3 * self.w
        self.h = 0.7 * h + 0.3 * self.h
        self.score = score
        self.hits += 1
        self.misses = 0
        self.last_update = self.last_predict = now


class MobTracker:
    def __init__(self):
        self.tracks: List[Track] = []
        self._next = 1
        self._lock_id: Optional[int] = None
        self._lock_until = 0.0
        self.new_min = 0.0         # 双门槛：新出现的怪至少要这个分数；已在追踪的怪分数低一点也继续收

    def reset(self):
        self._stamp = None
        self.tracks.clear()
        self._lock_id = None

    def update(self, dets, now=None):
        """dets：[(x, y, w, h, 分数, 种类), ...]（同一个座标系）。回传目前所有追踪目标。"""
        now = time.time() if now is None else now
        # Ignore out-of-order results without regressing track timestamps.
        if getattr(self, "_stamp", None) is not None and now < self._stamp:
            if self._stamp - now <= KEEP_SEC:
                return self.tracks
            self.reset()
        self._stamp = now
        dets = [(x,y,w,h,sc,k) for x,y,w,h,sc,k in dets
                if w > 0 and h > 0 and all(map(math.isfinite,(x,y,w,h,sc)))]
        self.tracks = [t for t in self.tracks if now - t.last_update <= KEEP_SEC]
        for t in self.tracks:
            t.predict(now)
        # 先配代价最低的组合，保留原距离门槛。
        pairs = []
        for di, (x, y, w, h, sc, kind) in enumerate(dets):
            cx, cy = x + w / 2.0, y + h / 2.0
            for ti, t in enumerate(self.tracks):
                if t.misses>=MAX_MISSES and now-t.last_update>=MIN_OCCLUSION_SEC:
                    if kind!=t.kind or abs(t.cy-cy)>min(24,t.h*.4) or abs(t.cx-cx)>min(48,t.w*.8):
                        continue
                cost = t.association_cost(cx, cy, w, h, kind)
                if cost is not None:
                    pairs.append((cost, di, ti))
        pairs.sort()
        used_d, used_t = set(), set()
        for d, di, ti in pairs:
            if di in used_d or ti in used_t:
                continue
            x, y, w, h, sc, kind = dets[di]
            self.tracks[ti].update(x, y, w, h, sc, now)
            used_d.add(di)
            used_t.add(ti)
        for ti, t in enumerate(self.tracks):
            if ti not in used_t:
                t.misses += 1
        for di, (x, y, w, h, sc, kind) in enumerate(dets):
            if di not in used_d and sc >= self.new_min:
                self.tracks.append(Track(self._next, kind, x + w / 2.0, y + h / 2.0, w, h, sc,
                                         last_update=now, last_predict=now))
                self._next += 1
        # Mature tracks can recover their ID after an occlusion, but fresh() still
        # excludes unobserved positions using the original attack deadline.
        self.tracks = [t for t in self.tracks
                       if t.misses < MAX_MISSES or now-t.last_update <
                       (.32 if t.hits>=2 else MIN_OCCLUSION_SEC)]
        return self.tracks

    def fresh(self, now=None):
        now = time.time() if now is None else now
        return [t for t in self.tracks if t.fresh(now)]

    def pick_target(self, ref_xy, in_range, facing=None, now=None):
        """
        在范围内选一个目标：先保持上一个锁定的（LOCK_SEC 内），
        否则『和面向同一边』优先，再来距离最近。in_range(track) -> bool。
        """
        now = time.time() if now is None else now
        cands = [t for t in self.fresh(now) if in_range(t)]
        if not cands:
            self._lock_id = None
            return None
        if self._lock_id is not None and now < self._lock_until:
            for t in cands:
                if t.tid == self._lock_id:
                    return t
        rx, ry = ref_xy

        def key(t):
            same_side = facing is None or (("right" if t.cx >= rx else "left") == facing)
            return (0 if same_side else 1, (t.cx - rx) ** 2 + (t.cy - ry) ** 2)
        best = min(cands, key=key)
        self._lock_id, self._lock_until = best.tid, now + LOCK_SEC
        return best
