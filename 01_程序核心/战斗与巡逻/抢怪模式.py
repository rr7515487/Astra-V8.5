# -*- coding: utf-8 -*-
"""
抢怪模式（#42）：怪物整批刷新是固定节拍（北斗实测约 7.0 秒），
在『预计刷新前 提前量 秒』先放大范围技能（龙咆哮按下 1.0 秒才出伤害），伤害刚好落在怪冒出来的那一刻。

只负责『什么时候放』：站位、回定点、捡东西照定点挂机。
纯逻辑，不碰按键 / 画面，方便测试：
  observe(now, new_feet, alive_feet, player_xy)  每一轮喂：这一轮新冒出来的怪（地图座标脚底）、目前活着的怪
  want_cast(now)                               该不该现在放（True / False）
  hold_normal(now)                             该不该先别放平常的技能（留着冷却给抢放）
"""
import statistics


class GrabTimer:
    PERIOD_MIN, PERIOD_MAX = 4.5, 12.0       # 合理的刷新周期范围（秒）
    NEAR_SPAWN_X, NEAR_SPAWN_Y = 70, 60      # 新冒出来的怪离出生点多近才算『刚刷出来』
    WAVE_GAP = 0.8                           # 同一波：这么短时间内冒出来的算一起
    WAVE_MIN_NEW = 2                         # 一波至少几只新怪（避免走进画面的零星怪被当成刷新）

    def __init__(self, spawns, cfg):
        """spawns：[(x, y), ...] 地图资料的出生点（世界座标，y＝脚底）。cfg：dict（见 Bot 的 GRAB_* 设定）。"""
        self.spawns = list(dict.fromkeys(tuple(p) for p in spawns))
        self.cfg = cfg
        self.reset()

    # ---------------- 状态 ----------------
    def reset(self):
        self.waves = []            # 最近几波的时间
        self.period = None
        self.anchor = None         # 已知某一波的时间（用来推算下一波）
        self.synced = False
        self.cast_for = None       # 已经为哪一波（预计时间）放过
        self.pending = None        # (预计时间, 有没有放) 等验证
        self.miss_streak = 0
        self.hits = 0
        self.misses = 0
        self._wave_t = None
        self._wave_sites = set()
        self._last_alive = None
        self.expected = 0
        self.points = 0
        self.last_msg = ""

    def next_wave(self, now):
        if not self.synced or self.period is None or self.anchor is None:
            return None
        import math
        k = max(1, math.ceil((now - 0.3 - self.anchor) / self.period))   # 锚点之后、还没过（容许晚 0.3 秒）的第一波
        return self.anchor + k * self.period

    # ---------------- 观察 ----------------
    def _near_spawn(self, x, y):
        nx, ny = self.NEAR_SPAWN_X, self.NEAR_SPAWN_Y
        return any(abs(x - sx) <= nx and abs(y - sy) <= ny for sx, sy in self.spawns)

    def _in_box(self, sx, sy, px, py):
        c = self.cfg
        dx, dy = sx - px, sy - py
        return abs(dx) <= c["rx"] and -c["up"] <= dy <= c["down"]

    def observe(self, now, new_feet, alive_feet, player_xy):
        """new_feet：这一轮新出现的追踪目标脚底（地图座标）；alive_feet：目前所有新鲜目标脚底。"""
        msgs = []
        if self.synced and self.anchor is not None and self.period and now-self.anchor>3*self.period+1.2:
            self._resync()
            msgs.append("⚔ 连续三周期没有确认刷新，恢复看怪出招")
        alive_feet = list(alive_feet)
        px, py = player_xy
        # 范围内的出生点 / 这一波预计刷几只（被活着的怪占着的出生点不会补）
        inbox = [(sx, sy) for sx, sy in self.spawns if self._in_box(sx, sy, px, py)]
        occ = sum(1 for sx, sy in inbox
                  if any(abs(ax - sx) <= self.NEAR_SPAWN_X and abs(ay - sy) <= self.NEAR_SPAWN_Y for ax, ay in alive_feet))
        self.points = len(inbox)
        self.expected = min(max(0, len(inbox) - occ), int(self.cfg.get("cap", 99)))

        # Do not treat newly assigned ids at an already occupied location
        # as respawns. Require different spawn points and skip the initial scan.
        sites = set()
        previous = self._last_alive
        self._last_alive = alive_feet
        if previous is not None:
            for x, y in new_feet:
                nearest = min(((abs(x - sx) + abs(y - sy), sx, sy)
                               for sx, sy in self.spawns
                               if abs(x - sx) <= 48 and abs(y - sy) <= 32
                               and self._in_box(sx, sy, px, py)), default=None)
                if nearest is not None:
                    _, sx, sy = nearest
                    if not any(abs(ax - sx) <= 48 and abs(ay - sy) <= 32 for ax, ay in previous):
                        sites.add((sx, sy))
        if sites:
            if self._wave_t is None or now - self._wave_t > self.WAVE_GAP:
                self._wave_t = now
                self._wave_sites.clear()
            self._wave_sites.update(sites)
            if len(self._wave_sites) >= self.WAVE_MIN_NEW and (
                    not self.waves or self._wave_t - self.waves[-1] > self.WAVE_GAP * 2):
                t = self._wave_t
                self._wave_t = None
                self._wave_sites.clear()
                msgs += self._on_wave(t)
        # 验证：预计那一波过了 1.2 秒还没看到刷新
        if self.pending is not None and now > self.pending[0] + 1.2:
            t, did = self.pending
            self.pending = None
            self.miss_streak += 1
            if did:
                self.misses += 1
            msgs.append("⚔ 预计的那一波没看到刷新" + ("（放空一次）" if did else ""))
            if self.miss_streak >= 2:
                msgs.append("⚔ 连续 2 次对不上 → 退回『看到才放』，重新对时")
                self._resync()
        return msgs

    def _resync(self):
        keep_h, keep_m = self.hits, self.misses
        self.reset()
        self.hits, self.misses = keep_h, keep_m

    def _on_wave(self, t):
        msgs = []
        if self.synced and self.anchor is not None and self.period:
            elapsed = t - self.anchor
            steps = round(elapsed / self.period)
            if steps < 1 or abs(elapsed - steps * self.period) > 1.0:
                return msgs  # 实际新轨迹不等于刷新波；相位不符时不移动已确认的锚点
        self.waves = (self.waves + [t])[-8:]
        if self.pending is not None and abs(t - self.pending[0]) <= 1.2:
            did = self.pending[1]
            self.pending = None
            self.miss_streak = 0
            if did:
                self.hits += 1
        if self.synced:
            # 用实际时间校准：周期慢慢修正，锚点直接换成这一波
            k = round((t - self.anchor) / self.period) if self.period else 0
            if k >= 1:
                per = (t - self.anchor) / k
                if self.PERIOD_MIN <= per <= self.PERIOD_MAX and abs(per - self.period) < 0.6:
                    self.period = 0.7 * self.period + 0.3 * per
            self.anchor = t
            return msgs
        # 还没对时：看最近几波的间隔（可能夹着没刷的那一轮，用最小的稳定间隔当周期）
        diffs = [b - a for a, b in zip(self.waves, self.waves[1:])]
        # Require three repeatable recent intervals; an unrelated sighting
        # must not anchor a clock just because two older intervals matched.
        if len(diffs) >= 3:
            # Require recent phase agreement; allow one spurious middle wave.
            candidates = [self.waves[-4:]]
            if len(self.waves)>=5:
                seq=self.waves[-5:]
                candidates.extend(seq[:i]+seq[i+1:] for i in (1,2,3))
            for seq in candidates:
                recent=[b-a for a,b in zip(seq,seq[1:])]
                if min(recent)<=0:continue
                base=min(recent)
                steps=[round(d/base) for d in recent]
                if not all(1<=k<=3 for k in steps) or steps.count(1)<2:continue
                fitted=sum(recent)/sum(steps)
                if not self.PERIOD_MIN<=fitted<=self.PERIOD_MAX:continue
                if any(abs(d-k*fitted)>.55 for d,k in zip(recent,steps)):continue
                self.period=fitted
                self.anchor = t
                self.synced = True
                self.miss_streak = 0
                msgs.append(f"⚔ 已对时：刷新周期 {self.period:.1f} 秒")
                break
        return msgs

    # ---------------- 决策 ----------------
    def cast_time(self, now):
        nw = self.next_wave(now)
        return None if nw is None else nw - self.cfg["lead"]

    def hold_normal(self, now):
        """抢放前这一段（冷却 / 动作时间内）先别放平常技能，免得要抢的时候技能还在冷却、人还在出招。"""
        ct = self.cast_time(now)
        if ct is None or self.cast_for == self.next_wave(now):
            return False
        guard = max(self.cfg["cd"], self.cfg["anim"]) + 0.1
        return ct - guard <= now < ct + 0.4 and self.expected >= self.cfg["min"]

    def want_cast(self, now, last_cast):
        nw = self.next_wave(now)
        if nw is None or self.cast_for == nw:
            return False
        ct = nw - self.cfg["lead"]
        if not (ct - 0.05 <= now <= ct + 0.4):
            if now > ct + 0.4 and self.pending is None:
                self.cast_for = nw                 # 时间过了没放（例如在走路）：这一波算了
                self.pending = (nw, False)
            return False
        if self.expected < self.cfg["min"]:
            self.cast_for = nw
            self.pending = (nw, False)
            self.last_msg = f"⚔ 这一波范围内预计只刷 {self.expected} 只（< {self.cfg['min']}），不抢"
            return False
        if now - last_cast < self.cfg["cd"]:
            return False
        self.cast_for = nw
        self.pending = (nw, True)
        return True

    def status(self, now):
        nw = self.next_wave(now)
        return {"synced": self.synced, "period": self.period, "next_in": (nw - now) if nw else None,
                "points": self.points, "expected": self.expected, "hits": self.hits, "misses": self.misses,
                "waves": len(self.waves)}
