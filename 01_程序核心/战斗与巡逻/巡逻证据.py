import time


def role(last, st, stamp, found, moving=False):
    if not st.ok:
        return 'lost', None
    if found:
        return 'confirmed', (stamp, st.pid, st.x, st.y)
    if not last or st.pid is None or st.pid != last[1] or st.on_ladder:
        return 'lost', None
    age = stamp - last[0]
    if 0 <= age <= .2:
        return 'held', last
    if .2 < age <= .55 and not moving and abs(st.x-last[2]) <= 4 and abs(st.y-last[3]) <= 4:
        return 'stationary', last
    return 'lost', None



class WallReacquire:
    """Only a bounded inward step after a fresh, stable minimap confirms a wall."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.station = self.first = None
        self.last_attempt = float("-inf")
        self.attempts = 0

    def direction(self, st, platform, wall_sides, captured, now, lost):
        if not lost:
            self.reset()
            return None
        if (platform is None or not st.ok or st.on_ladder or st.pid != platform.id
                or not getattr(st, "scroll_trusted",True) or captured is None
                or not 0 <= now-captured <= .35
                or st.x is None or st.y is None or platform.x_max-platform.x_min < 120):
            self.first=None
            return None
        lo,hi=platform.x_min,platform.x_max
        wall = "left" if "left" in wall_sides and lo-8<=st.x<=lo+38 else (
               "right" if "right" in wall_sides and hi-38<=st.x<=hi+8 else None)
        if wall is None:
            self.first=None
            return None
        station=(platform.id,wall)
        if self.station != station:
            self.reset()
            self.station=station
        if (self.first is None or captured<self.first[0]
                or abs(st.x-self.first[1])>20 or abs(st.y-self.first[2])>18):
            self.first=(captured,st.x,st.y)
            return None
        if captured-self.first[0]<.6 or self.attempts>=2 or now-self.last_attempt<1.3:
            return None
        self.attempts+=1
        self.last_attempt=now
        self.first=None
        return "right" if wall=="left" else "left"


def wall_reacquire_band(platform, inward):
    width=platform.x_max-platform.x_min
    offset=min(80,width*.4)
    center=platform.x_min+offset if inward=="right" else platform.x_max-offset
    return center, (center-15,center+15)

def live(hits):
    return [h for h in hits if str(h.mob_id).lower() not in
            ('dead', 'mob_dead', 'dead_mob', '怪物死亡', '死亡动画', 'skill_effect', '技能特效', 'damage_number', '伤害数字')]


class EmptyWindow:
    first = None
    def update(self, stamp, valid, occupied):
        if occupied or not valid:
            self.first = None
        elif self.first is None or stamp < self.first or stamp-self.first > .5:
            self.first = stamp
        return self.first is not None and stamp-self.first >= .10


def coast_stop85(owner, walking, tracks, skills, stamp, now):
    """Cooldown-only stop. Never authorize an attack from a predicted position."""
    if (not tracks or stamp is None or not 0 <= now-stamp < .35
            or not getattr(walking, 'scroll_trusted', False)):
        return False
    return owner._patrol_attack_ready(
        (sk for sk in skills if sk.get('key') and sk.get('enabled', True)
         and sk.get('type') in ('single','aoe')), tracks)


def boundary_poll85(delay, distance, reach, age, trusted):
    if trusted and 0 <= age < .20 and reach > 0 and .90*reach <= distance <= 1.10*reach:
        return min(delay, .03)
    return delay


def claw_recheck85(skill, full, trusted, age, default):
    from 数据与分析.技能范围 import claw240
    if full and trusted and 0 <= age < .20 and claw240(skill):
        return min(default,.04)
    return default


class Gaps:
    epoch85 = None
    def bind85(self,journal):
        if journal is not getattr(self,'journal85',None):
            self.end = self.key = self.epoch85 = None
            self.notes.clear()
        self.journal85=journal

    def current85(self):
        return getattr(getattr(getattr(self,'journal85',None),'review85',None),'epoch',0)

    end = key = None
    def __init__(self):
        self.notes = set()
        self.expected_wait = 0.0

    def note(self, reason):
        if self.end is not None and reason and len(self.notes) < 5:
            self.notes.add(reason)

    def release(self):
        if self.key and self.end is None:
            self.end = time.monotonic()
            if self.epoch85 is None:self.epoch85 = self.current85()

    def submit(self, key, held, log, expected_wait=0.0):
        now = time.monotonic()
        if self.end is not None:
            elapsed = now-self.end
            extra = elapsed-self.expected_wait
            if self.epoch85 is not None and self.epoch85 != self.current85():
                from 数据与分析.证据复盘 import record
                record(getattr(self,'journal85',None),'跨中断间隔',elapsed=round(elapsed,3))
            elif extra > 1.2:
                why = '、'.join(sorted(self.notes)) or '未分类'
                from 数据与分析.证据复盘 import record
                record(getattr(self,'journal85',None),'攻击长间隔',elapsed=round(elapsed,3),
                       extra=round(extra,3),reasons=sorted(self.notes) or ['未分类'])
                log(f'巡逻长间隔 {self.key}→{key} 间隔 {elapsed:.2f}s（超出技能等待 {extra:.2f}s）；{why}')
        self.epoch85 = self.current85()
        self.key, self.end = key, None if held else now
        self.expected_wait = 0.0 if held else max(0.0,float(expected_wait or 0))
        self.notes.clear()
