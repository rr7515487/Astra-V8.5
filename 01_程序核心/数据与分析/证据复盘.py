"""P0-A/B. Session-local, bounded diagnostics. No input, model calls or disk I/O."""
from collections import Counter, deque
from math import ceil, isfinite

INACTIVE = ('暂停或中断', '只看不按')


def record(journal, event, **fields):
    """Optional telemetry must not interrupt the action being observed."""
    if journal is None:
        return
    try:
        journal.event(event, **fields)
    except Exception:
        if isinstance(getattr(journal, 'quality', None), dict):
            journal.quality['复盘写入异常'] = True


class Windows:
    """Five active seconds per bin. One vote per bin, strictly newer stamps only."""
    def __init__(self):
        self.active = self.omitted = 0.
        self.last = None
        self.last_bin = -1
        self.gap = self.covered = self.samples = self.rejected = 0

    def sample(self, dt, state, stamp, good):
        if not isfinite(dt) or dt <= 0:
            return
        if dt > 2:
            self.omitted += dt
            return
        if state in INACTIVE:
            return
        self.active += dt
        if not good or stamp is None or not isfinite(stamp):
            return
        if self.last is not None and stamp <= self.last:
            self.rejected += 1
            return
        self.last = stamp
        self.samples += 1
        index = max(0, ceil(round(self.active, 8)/5)-1)
        if index != self.last_bin:
            self.gap = max(self.gap, index-self.last_bin-1)
            self.last_bin = index
            self.covered += 1

    def result(self):
        n = ceil(round(self.active, 8)/5)
        gap = max(self.gap, n-self.last_bin-1)
        return dict(active_s=round(self.active, 4), unknown_s=round(self.omitted, 3),
                    windows=n, covered=self.covered, longest_gap=gap, samples=self.samples,
                    repeated_or_old=self.rejected, coverage=self.covered/n if n else None,
                    sufficient=n >= 6 and self.samples >= 30 and self.covered >= .9*n
                    and gap <= 2 and not self.omitted)


class Review:
    def __init__(self, sid):
        self.sid = sid
        self.windows = Windows()
        self.rows = deque(maxlen=256)
        self.totals, self.reasons = Counter(), Counter()
        self.visits, self.exits = Counter(), Counter()
        self.opened = {}
        self.last = {}
        self.serial = self.dropped = self.errors = 0
        self.prev_seq = 0
        self.clock = 0.
        self.station = None
        self.epoch = 0
        self.unpaired = 0
        self.ended = False

    def _row(self, e, kind, reason, group=None, verified=False):
        t = e['t']
        if group is not None and group in self.opened:
            entry = self.opened[group]
            if not verified:
                entry['attempts'] += 1
                entry['last_s'] = t
                entry['last_reason'] = reason
                return
            self.opened.pop(group)
            entry.update(status='已复核', end_s=t, duration_s=round(t-entry['start_s'], 3))
            self.totals['已复核/'+kind] += 1
            self.last[group] = (t, entry['id'])
            if len(self.last) > 128:
                self.last.pop(next(iter(self.last)))
            return
        if verified:
            return
        self.serial += 1
        self.totals[kind] += 1
        row = dict(id=f'{self.sid}/{self.serial}', start_s=t, seq=e.get('seq'),
                   platform=e.get('station', e.get('p')), kind=kind, reason=reason, attempts=1,
                   status='待复核' if group else '记录')
        for key in ('edge','actual','target','elapsed','extra','age_ms','dwell_s','reasons'):
            if key in e:
                row[key] = e[key]
        if group:
            if group in self.last and 0 <= t-self.last[group][0] <= 10:
                row['recurrence_of'] = self.last[group][1]
                self.totals['十秒内复发'] += 1
            if len(self.opened) >= 128:
                self.opened.pop(next(iter(self.opened)))['status'] = '容量截断'
                self.errors += 1
            self.opened[group] = row
        if len(self.rows) == self.rows.maxlen:
            self.dropped += 1
        self.rows.append(row)

    def cut(self, why):
        self.epoch += 1
        if why != "暂停或接管":
            self.station = None
        for x in self.opened.values():
            x['status'] = why
        self.opened.clear()
        self.last.clear()

    def event(self, e):
        try:
            if self.ended or e.get('sid', self.sid) != self.sid:
                return
            seq = e.get('seq', self.prev_seq+1)
            t = e['t']
            if seq <= self.prev_seq or not isfinite(t) or t < self.clock:
                self.errors += 1
                return
            if seq != self.prev_seq+1:
                self.errors += 1
                self.cut('事件缺失')
            self.prev_seq, self.clock = seq, t
            name = e['event']
            if name == '状态':
                state = e['state']
                if state in INACTIVE:
                    self.cut('暂停或接管')
                elif state == '定位异常':
                    reason = e.get('cause85') or '原因未记录'
                    self.reasons['定位/'+reason] += 1
                    self._row(e, '定位异常', reason, 'loc')
                else:
                    self._row(e, '定位异常', '', 'loc', True)
            elif name == '边缘出手':
                self.totals['出手采样/'+e['band']]+=1
                if e.get('tracked'):self.totals['血条窗口/'+e['band']]+=1
                if e.get('review_reason'):self.reasons['血条/'+e['review_reason']]+=1
            elif name == '延迟血条':
                self.totals['血条窗口/'+e['band']]+=1
                self.totals['延迟开窗/'+e['band']]+=1
            elif name == '血条中断':
                self.reasons['中断/'+e['reason']]+=1
            elif name == '补扫冷却交回':
                self.totals[name]+=1
            elif name == '边缘反馈':
                self.totals[e['verdict']+'/'+e['band']]+=1
            elif name == '边缘缺证':
                self.totals['出手无目标']+=1
            elif name == '站点进入':
                self.station = str(e['station'])
                self.visits[self.station] += 1
            elif name == '保护离站':
                pid = str(e.get('station', e.get('p')))
                if self.station == pid and pid != 'None':
                    self.exits[pid] += 1
                else:
                    self.unpaired += 1
                self.station = None
                self._row(e, name, e.get('reason','未判清场'))
            elif name == '跨中断间隔':
                self._row(e,name,'跨暂停、接管或证据断档')
            elif name == '攻击长间隔':
                self._row(e, name, '、'.join(e['reasons']))
                for why in set(e['reasons']):
                    self.reasons['间隔/'+why] += 1
            elif name == '重规划':
                self.reasons['重规划/'+e['reason']] += 1
                self._row(e, name, e['reason'])
            elif name in ('未到达','到达') and e.get('edge'):
                key = ('edge',e['edge'])
                if name == '未到达':
                    self.reasons['导航/'+(e.get('reason') or '未知')] += 1
                    if key in self.opened:
                        self.totals['同边再失败'] += 1
                self._row(e,'导航失败',e.get('reason') or '未知',key,name=='到达')
            elif name in ('切图','地图切换','结束'):
                self.cut('结束未复核' if name=='结束' else '地图切换')
                self.ended = name=='结束'
        except Exception:
            self.errors += 1
            self.cut('记录异常')

    def snapshot(self, done=False, legacy=False):
        result=self.freeze85(done,legacy)
        result['timeline']=[dict(row) for row in result['timeline']]
        return result

    def freeze85(self, done=False, legacy=False):
        # Only entries still in opened can be mutated by subsequent events.
        active={id(x) for x in self.opened.values()}
        rows=[row.copy() if id(row) in active or row['status']=='待复核' else row for row in self.rows]
        if done:
            for row in rows:
                if row['status']=='待复核':
                    row['status']='结束未复核'
        return dict(version=2, unpaired=self.unpaired, evidence=None if legacy else self.windows.result(),
                    timeline=rows, counts=dict(self.totals), reasons=dict(self.reasons),
                    visits=dict(self.visits), exits=dict(self.exits),
                    truncated=self.dropped, errors=self.errors)


def lines(data):
    r = data.get('review85') or {}
    w = r.get('evidence')
    result = ['','运行证据与恢复复盘']
    quality = data.get('quality') or {}
    reliable = not ((w and w.get('unknown_s')) or r.get('errors') or r.get('unpaired') or quality.get('事件未入队') or quality.get('复盘写入异常'))
    if not reliable:
        result.append(f"证据不完整 · 未配对离站 {r.get('unpaired',0)} · 未入队 {quality.get('事件未入队',0)} · 不计算频率")
    if w:
        result.append(f"有效活动 {w['active_s']:.2f}s · 定位覆盖 {w['covered']}/{w['windows']} 窗（5s/窗） · 最长缺 {w['longest_gap']} 窗 · "+('样本足够' if w['sufficient'] and reliable else '证据不足'))
        result.append(f"有效独立采样 {w['samples']} · 重复或旧帧 {w['repeated_or_old']} · 未知时长 {w['unknown_s']:.2f}s")
    else:
        result.append('旧档无分窗证据，覆盖率不可回算')
    xp = data.get('xp85') or {}
    amount = xp.get('confirmed')
    active = w['active_s'] if w else sum(v for k,v in data.get('times',{}).items() if k not in INACTIVE)
    if active and w and w["sufficient"] and reliable and r.get('version',1)>=2:
        result.append(f"每活动分钟长间隔 {60*r.get('counts',{}).get('攻击长间隔',0)/active:.2f}")
    elif not w:
        result.append('旧档未结构化记录攻击间隔')
    if isinstance(amount,(int,float)) and amount>=0 and not xp.get('reset'):
        for title,seconds in [('总时长',data.get('seconds')),('活动时间',active)]:
            if seconds and seconds>0:
                result.append(f"按{title}折算 {3600*amount/seconds:,.0f} 经验/小时")
    c=r.get('counts',{})
    if any(k.startswith('出手采样/') for k in c):
        result.append('魔法双击 · 按出手时距离分组；血条反馈按独立窗口计，不能推算逐发命中率')
        for band in ('内圈','边缘','范围外'):
            n=c.get('出手采样/'+band,0)
            windows=c.get('血条窗口/'+band,0)
            hit=c.get('命中线索/'+band,0)
            miss=c.get('疑似空挥/'+band,0)
            result.append(f'{band} · 出手样本 {n} · 血条窗口 {windows} · 命中线索 {hit} · 疑似空挥 {miss} · 窗口未决 {max(0,windows-hit-miss)}')
    for pid in sorted(set(r.get('visits',{})) | set(r.get('exits',{}))):
        n = r['visits'].get(pid,0)
        exits = r['exits'].get(pid,0)
        rate = f'{100*exits/n:.1f}' if n and exits<=n and reliable and r.get("version",1)>=2 else '不可计算'
        result.append(f'P{pid} 站点访问 {n if n else "未知"} · 保护离站 {exits} · 每百次 {rate}')
    result.extend([f"{k} {v}" for k,v in r.get('counts',{}).items()])
    result.extend([f"{k} {v}" for k,v in r.get('reasons',{}).items()])
    result.append(f"时间线仅保留最近256起 · 已滚出 {r.get('truncated',0)} · 记录异常 {r.get('errors',0)}")
    for item in r.get('timeline',[])[-30:]:
        result.append(f"{item['id']} {item['start_s']}s {item['kind']} {item['reason']} ×{item['attempts']} {item['status']} {item.get('duration_s','—')}s")
    return result
