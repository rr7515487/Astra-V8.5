"""平台巡逻的地面选位。只输出候选站位，不发送按键。"""
from collections import defaultdict


def choose(x, bounds, groups, previous=None, heading=0):
    """groups: (射程, 背后, 有方向, 最少目标, 同层怪物世界横坐标)。
    每只怪对应一段能命中的站位区间。扫描端点，比较重叠数与步行成本。
    """
    lo, hi = bounds
    best = None
    for reach, back, face, need, xs in groups:
        if reach <= 0 or len(xs) < need:
            continue
        margin = min(12, reach * .1)
        for direction in ((1, -1) if face else (1,)):
            front = reach - margin
            rear = max(0, back - margin) if face else front
            left, right = (front, rear) if direction == 1 else (rear, front)
            events = defaultdict(int)
            for mx in xs:
                a, b = max(lo, mx-left), min(hi, mx+right)
                if a <= b:
                    events[a] += 1
                    events[b] -= 1
            count = 0
            keys = sorted(events)
            for a, b in zip(keys, keys[1:]):
                count += events[a]
                if count < need:
                    continue
                # 往有效区间里多留一点刹车余量，避免边界抖动。
                # Tight overlap is fragile when mobs keep walking.
                pad = min(26 if count>=2 else 20, (b-a)/2)
                target = min(b-pad, max(a+pad, x))
                distance = abs(target-x)
                if distance < 1:
                    continue
                sticky = previous is not None and a <= previous <= b
                if sticky and abs(previous-target) <= 24:
                    target = previous
                distance=abs(target-x)
                reverse = previous is not None and (previous-x)*(target-x)<0
                score = count + .4*min(3,count-1) - abs(target-x)/max(80, reach) + .45*sticky
                if count>=2:
                    score+=.35*min(1,(b-a)/40)+.2*min(2,count-2)
                    if reverse:score-=.2
                if reverse and count==1:score-=.35
                # Preserve an established sweep on marginal ties. Do not remove
                # any candidate or override an in-range attack or danger priority.
                if heading and count==1 and (target-x)*heading < -24:
                    score-=.55
                candidate = (score, -distance, target, count)
                if best is None or candidate > best:
                    best = candidate
    return best[2:] if best else None


def unseen(ends, visited, empty):
    """只补看尚未查清的半边。三帧可见且无怪才算查清。"""
    lo, hi = ends
    mid = (lo+hi)/2
    return [end for end, span in ((lo,(lo,mid)), (hi,(mid,hi)))
            if end not in visited and not empty(span)]
