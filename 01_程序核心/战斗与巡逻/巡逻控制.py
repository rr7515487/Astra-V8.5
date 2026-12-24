def thresholds(raw):
    result={}
    if isinstance(raw,dict):
        for mid,values in raw.items():
            if not str(mid).isdigit() or not isinstance(values,dict):continue
            result[str(mid)]={str(p):n for p,n in values.items()
                              if str(p).isdigit() and type(n) is int and 1<=n<=8}
    return result



class TargetMemory:
    def __init__(self):
        self.last = None
        self.streak = 0

    def bridge(self, key, stamp, targets, minimum, now, empty):
        if targets and len(targets) >= minimum:
            ids = {t[0] for t in targets if t[0] is not None}
            if self.last and self.last[0] == key and stamp == self.last[1]:
                return False
            linked = (self.last and self.last[0] == key and
                      0 < stamp-self.last[1] <= .23 and ids & self.last[2])
            self.streak = self.streak+1 if linked else 1
            self.last = key, stamp, ids
        elif not empty:
            self.last = None
        return bool(empty and self.last and self.last[0] == key and
                    self.streak >= 2 and 0 <= now-self.last[1] < .60)


def facing(samples, turn, pid, command, age):
    """Prefer fresh visual evidence. Motion can support a key, never reverse it."""
    rows = [s for s in samples if s[0] > turn and s[1] == pid]
    if not rows:
        return None, None
    seen = rows[-1][3]
    if seen in ('left','right'):
        if seen == command or (len(rows)>1 and rows[-2][3] == seen):
            return seen, '视觉确认'
        return None, None
    if len(rows)>1 and 0 < rows[-1][0]-rows[-2][0] <= .2 and 0 <= age <= .45 and command in ('left','right'):
        dx = rows[-1][2]-rows[-2][2]
        if 2 <= dx*(1 if command=='right' else -1) <= 40:
            return command, '按键与位移一致'
    return None, None


def station_limit(budget, last_pack):
    # Width-based budget gives time to review unseen edges. A fresh pack
    # renews the lease, with a hard escape for repeated false positives.
    base = budget + 3
    return max(base, min(base+30, last_pack+6)) if last_pack is not None else base


def holds_gap(memory, pid, held, started, now):
    return bool(held and memory.last and memory.streak >= 2 and
                memory.last[0] == (pid, held, started) and 0 <= now-memory.last[1] < .60)


def drop_band(lo, hi, bad, history, safe):
    """Select one contiguous safe band, favouring verified landings."""
    if hi-lo < 2 or not (bad or history):
        return lo,hi
    spans = [(lo,hi)]
    for x in bad:
        spans = [(a,b) for l,r in spans for a,b in
                 ((l,min(r,x-25)),(max(l,x+25),r)) if b-a >= 4]
    for x,ok,seconds in sorted(history,key=lambda row:row[2]):
        if ok and any(a<=x<=b for a,b in spans) and safe(x):
            a,b = next((a,b) for a,b in spans if a<=x<=b)
            return max(a,x-10),min(b,x+10)
    for a,b in sorted(spans,key=lambda s:s[1]-s[0],reverse=True):
        if safe((a+b)/2):
            return a,b
    return lo,hi


def efficiency(times, counts, recent):
    total = sum(v for k,v in times.items() if k not in ('暂停或中断','只看不按'))
    n = counts.get('无目标停手',0)
    exp = '—' if recent is None else f'{recent/10000:.1f}万/h'
    if total <= 0:
        return '收集运行数据中'
    attack = times.get('攻击',0)/total
    travel = (times.get('移动',0)+times.get('寻路',0))/total
    wait = times.get('观察',0)/total
    if total < 20:
        hint = '采样中'
    elif n*60/total >= 5 and attack < .5:
        hint = '频繁丢目标'
    elif travel >= .4:
        hint = '赶路偏多'
    elif wait >= .15:
        hint = '观察偏多'
    elif attack < .5:
        hint = '攻击偏少'
    else:
        hint = '节奏正常'
    return (f'攻击 {attack:.0%}   赶路 {travel:.0%}   观察 {wait:.0%}'
            f'\n无目标停手 {n} 次   ·   {hint}\n近5分 {exp}')
