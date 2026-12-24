"""R2. Bounded diagnostics only. Never retain frames or input data."""
from collections import Counter, deque
from threading import Lock, get_native_id
from itertools import count
from time import monotonic, perf_counter

_guard = Lock()
_frames = {}
_ids = count(1)
enabled = True


def start(tag, stamp, epoch=0):
    if not tag or not enabled:
        return
    with _guard:
        if len(_frames) >= 512:
            _frames.pop(next(iter(_frames)))
        _frames[tag] = dict(tag=tag, stamp=stamp, linked_at=perf_counter(), epoch=epoch if type(epoch) is int else 0,
                            stages={}, owner=0)


def stage(tag, name, ms, thread=None, failed=False):
    if not tag or not enabled:
        return
    with _guard:
        row = _frames.get(tag)
        if row is None:
            return
        stages = row['stages']
        if name not in stages and len(stages) < 48:
            stages[name] = (round(ms,3), round((perf_counter()-row['linked_at'])*1000,3),
                            thread or get_native_id(), bool(failed))


def exact(tag, stamp):
    with _guard:
        row = _frames.get(tag)
        return tag if row and row['stamp'] == stamp else 0


class Trace:
    def __init__(self):
        self.owner = next(_ids)
        self.recent = deque(maxlen=32)
        self.alerts = deque(maxlen=12)
        self.counts = Counter()
        self.run = self.longest = 0
        self.gap = self.max_gap = 0.
        self.reasons = Counter()
        self.worst = {}

    def scan(self, tag, stamp, reason, end):
        if not enabled:
            return
        with _guard:
            row = _frames.get(tag)
            if not row or row['stamp'] != stamp or row['owner'] not in (0,self.owner):
                self.counts['unlinked'] += 1
                return
            if row['owner']:
                return
            row.update(owner=self.owner, result=reason, age_ms=round((end-stamp)*1000,3))
            self.recent.append(row)
            self.counts[reason] += 1
            late = reason in ('expired','late_input')
            self.run = self.run+1 if late else 0
            self.longest = max(self.longest,self.run)
            if late or reason in ('budget','error','no_pose'):
                self.alerts.append(row)

    def poll(self, fresh, direct, pose, dt):
        if not enabled:
            return
        with _guard:
            if direct:
                self.gap = 0.
                self.reasons.clear()
                return
            reason = ('missing' if not isinstance(pose,dict) else 'stale' if not fresh
                      else 'indirect' if pose.get('found') else 'not_found')
            self.gap += dt
            self.reasons[reason] += dt
            if self.gap > self.max_gap:
                self.max_gap = self.gap
                self.worst = {k:round(v,3) for k,v in self.reasons.items()}

    def snapshot(self):
        with _guard:
            rows = {r['tag']:dict(r, stages=r['stages'].copy())
                    for r in (*self.alerts,*self.recent)}
            return dict(counts=dict(self.counts), longest_late=self.longest,
                        max_gap_s=round(self.max_gap,3), gap_sources=self.worst.copy(),
                        frames=list(rows.values()))
