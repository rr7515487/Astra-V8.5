"""短距离选位和局内刷新记录。只返回目标，移动仍走原有安全检查。"""
from collections import deque


def coverage(x, xs, front, rear, directional):
    return max(sum(-rear <= (v-x)*side <= front for v in xs)
               for side in ((1,-1) if directional else (1,)))


def step(x, bounds, group, speed):
    front, rear, directional, need, xs = group
    rear = rear if directional else front
    current = coverage(x, xs, front, rear, directional)
    if current not in (1,2) or need != 1 or len(xs) < current+2:
        return None
    # 必须保留原目标，且留出怪物移动和刹车的余量。
    best = None
    limit = min(40, int(speed*.24))
    for delta in range(16, limit+1, 4):
        for target in (x-delta, x+delta):
            if not bounds[0]+8 <= target <= bounds[1]-8:
                continue
            for side in (1,-1):
                if not directional and side < 0:
                    continue
                hits = [v for v in xs if -rear+8 <= (v-target)*side <= front-8]
                if len(hits)<current+2 or sum(-rear <= (v-x)*side <= front for v in hits)<current:
                    continue
                score = (len(hits), -delta, target)
                if best is None or score > best:
                    best = score
    return (best[2],best[0]) if best else None


class Respawn:
    def __init__(self):
        self.packs = deque(maxlen=10)
        self.empty = None
        self.last = -100

    def observe(self, stamp, xs):
        if not xs:
            self.empty = stamp
        elif self.empty is not None:
            if 0 < stamp-self.empty <= 3:
                self.packs.append((stamp, tuple(sorted(set(xs)))[:24]))
            self.empty = None

    def spot(self, now, x, bounds, spawns, reach, directional):
        if now-self.last < 6 or reach < 48:
            return None
        recent = [xs for t,xs in self.packs if 0 <= now-t < 90]
        if len(recent)<2:
            return None
        data = list(spawns) + [v for xs in recent for v in xs]
        radius = reach-12
        def score(point):
            return coverage(point,data,radius,0 if directional else radius,directional)
        candidates = [(score(x+d),-abs(d),x+d) for d in range(-96,97,8)
                      if bounds[0]+40 <= x+d <= bounds[1]-40]
        if not candidates:
            return None
        count,neg,target=max(candidates)
        if count < score(x)+2 or neg > -24:
            return None
        self.last=now
        return target
