# -*- coding: utf-8 -*-
"""
经验值读取与统计（只读画面，不碰游戏）。

读法：
  1. 在画面最下面一条找 HP(红) → MP(蓝) → EXP(黄/灰) 三条横条，定出 EXP 条的位置。
  2. EXP 条上方一行是「EXP. 5867645[52.09%]」，用游戏内建的 5x7 点阵字型逐字比对读出数字。
  3. 读不到数字时，退而量黄色条的长度（精度大约 0.5%）。
  4. 数字跟条长差太多、或数字乱跳，就当成这一次没读到（记成「漏段」），不硬算。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import re
import time
import collections

import cv2
import numpy as np

# 游戏状态列的 5x7 点阵数字（1366x768 截图取出；12/01 用官方怀旧服截图验证过读得对）
_FONT_ROWS = {
    "0": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "1": [".#", "##", ".#", ".#", ".#", ".#", ".#"],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": [".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "#....", ".###.", "....#", "#...#", ".###."],
    "6": [".###.", "#...#", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "....#", "....#", "...#.", "..#..", "..#.."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "#...#", ".###."],
}
FONT = {k: np.array([[c == "#" for c in r] for r in v], dtype=bool) for k, v in _FONT_ROWS.items()}

TEXT_ABOVE_BAR = 10      # 数字顶端在 EXP 条白框上方几格
TEXT_H = 7
_EXP_RE = re.compile(r"(\d{1,13})[|?](\d{1,3})\.(\d{2})%")   # 中括号压缩后可能认成 ?


class ExpReading:
    __slots__ = ("t", "exp", "pct", "bar_pct", "src")

    def __init__(self, t, exp=None, pct=None, bar_pct=None, src=""):
        self.t, self.exp, self.pct, self.bar_pct, self.src = t, exp, pct, bar_pct, src

    @property
    def ok(self):
        return self.pct is not None

    def __repr__(self):
        return f"Exp({self.exp}, {self.pct}%, bar={self.bar_pct}, {self.src})"


class ExpReader:
    def __init__(self):
        self.bar = None          # (x0, x1, top, row) — 快取，画面大小变了才重找
        self._shape = None
        self.last_text = ""
        self.text_ok = False     # 这个画面配置下数字读成功过，条长退路才可信

    # ---------- 找 EXP 条 ----------
    @staticmethod
    def _runs(mask_row):
        """一行布林值 → [(起, 迄)] 连续为真的区段。"""
        d = np.diff(np.concatenate(([0], mask_row.astype(np.int8), [0])))
        return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))

    def locate(self, frame):
        """
        找 HP / MP / EXP 三条横条。每一条＝有颜色的部分＋右边灰色空槽，连在一起算一段；
        三段由暗色间隔分开，依序是 红开头 → 蓝开头 → 黄或灰开头（灰＝经验 0%）。
        （旧版把 MP 没满时蓝条右边的灰色空槽当成 EXP 条。）
        """
        h, w = frame.shape[:2]
        y0 = max(0, h - 110)
        hsv = cv2.cvtColor(frame[y0:], cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        red = ((H < 8) | (H > 170)) & (S > 150) & (V > 90)
        blue = (H > 95) & (H < 125) & (S > 120) & (V > 90)
        yel = (H >= 18) & (H <= 45) & (S > 140) & (V > 90)
        gray = (S < 35) & (V > 100) & (V < 235)
        barm = red | blue | yel | gray
        hits = []
        for r in range(hsv.shape[0]):
            merged = []
            for s in self._runs(barm[r]):              # 压缩画面在「有色/空槽」交界会断 1~3 格，接回去
                if merged and s[0] - merged[-1][1] <= 8 and V[r, merged[-1][1] + 1:s[0]].min() > 70:
                    merged[-1] = (merged[-1][0], s[1])
                else:
                    merged.append(s)
            segs = [s for s in merged if s[1] - s[0] >= 50]
            for i in range(len(segs) - 2):
                a, b, c = segs[i], segs[i + 1], segs[i + 2]
                if not (4 < b[0] - a[1] < 40 and 4 < c[0] - b[1] < 40):
                    continue
                if not (red[r, a[0]:a[0] + 4].any() and blue[r, b[0]:b[0] + 4].any()):
                    continue
                if not (yel[r, c[0]:c[0] + 4].any() or gray[r, c[0]:c[0] + 4].all()):
                    continue
                if not (0.6 < (c[1] - c[0]) / max(1, b[1] - b[0]) < 1.6):
                    continue
                hits.append((r, c[0], c[1]))
                break
        if not hits:
            return None
        # 取命中最多的那组 x（同一条 EXP 条），列取中间那列（避开上下框线）
        xs = collections.Counter((round(h0 / 3), round(h1 / 3)) for _, h0, h1 in hits)
        kx = xs.most_common(1)[0][0]
        grp = [h for h in hits if (round(h[1] / 3), round(h[2] / 3)) == kx]
        x0 = int(np.median([g[1] for g in grp]))
        x1 = int(np.median([g[2] for g in grp]))
        rows = sorted(g[0] for g in grp)
        r = rows[len(rows) // 2]
        # 条子顶端：从中间那列往上，整排大多是条子颜色就继续；第一排不是的就是白色外框
        frac = barm[:, x0 + 4:x1 - 3].mean(axis=1)
        r = max(rows, key=lambda yy: (frac[yy], -abs(yy - r)))
        top = r
        while top > 0 and (frac[top - 1] > 0.8 or (top > 1 and frac[top - 1] > 0.3 and frac[top - 2] > 0.8)):
            top -= 1                                    # 允许中间夾一排刻度线
        top -= 1
        return (int(x0), int(x1), int(top + y0), int(r + y0))

    # ---------- 读字 ----------
    def _text(self, frame, x0, x1, top):
        ty = top - TEXT_ABOVE_BAR
        if ty - 2 < 0:
            return ""
        band = frame[ty - 2: ty + TEXT_H + 2, max(0, x0 - 4): min(frame.shape[1], x1 + 24)]
        hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
        white = (hsv[..., 2] > 140) & (hsv[..., 1] < 90)
        green = (hsv[..., 0] >= 25) & (hsv[..., 0] <= 50) & (hsv[..., 1] > 90) & (hsv[..., 2] > 110)
        anyc = white | green
        cols = anyc.any(axis=0)
        out = []
        for a, b in self._runs(cols):
            g_white = white[:, a:b + 1]
            g_green = green[:, a:b + 1]
            if g_green.sum() > g_white.sum():
                out.append("|")                   # 绿色中括号
                continue
            rows = np.where(g_white.any(axis=1))[0]
            if len(rows) == 0:
                continue
            g = g_white[rows[0]:rows[-1] + 1]
            gh, gw = g.shape
            n = int(g.sum())
            if gh <= 2 and gw <= 2:
                out.append(".")
                continue
            if gh == TEXT_H and gw == 7:
                out.append("%" if n >= 11 else "/")
                continue
            best, bd = "?", 99
            for ch, tpl in FONT.items():
                if tpl.shape != g.shape:
                    continue
                d = int((tpl ^ g).sum())
                if d < bd:
                    best, bd = ch, d
            out.append(best if bd <= 3 else "?")
        return "".join(out)

    def _bar_pct(self, frame, x0, x1, row):
        hsv = cv2.cvtColor(frame[row:row + 1, x0:x1 + 1], cv2.COLOR_BGR2HSV)[0]
        yel = (hsv[:, 0] >= 18) & (hsv[:, 0] <= 45) & (hsv[:, 1] > 140) & (hsv[:, 2] > 90)
        if not yel.any():
            return 0.0
        last = int(np.where(yel)[0][-1])
        return round(100.0 * (last + 1) / (x1 - x0 + 1), 2)

    def read(self, frame, t=None):
        t = time.time() if t is None else t
        if frame is None or frame.size == 0:
            return ExpReading(t, src="no-frame")
        if self.bar is None or self._shape != frame.shape[:2]:
            self.bar = self.locate(frame)
            self._shape = frame.shape[:2]
            self.text_ok = False
            if self.bar is None:
                return ExpReading(t, src="no-bar")
        x0, x1, top, row = self.bar
        bar_pct = self._bar_pct(frame, x0, x1, row)
        txt = self._text(frame, x0, x1, top)
        m = _EXP_RE.search(txt)
        if not m and not self.text_ok:
            # 还没读成功过：条子顶端可能差一两排，上下试一下，试中了就记住
            for dt in (-1, 1, -2, 2):
                t2 = self._text(frame, x0, x1, top + dt)
                m = _EXP_RE.search(t2)
                if m:
                    txt, top = t2, top + dt
                    self.bar = (x0, x1, top, row)
                    break
        self.last_text = txt
        if m:
            exp = int(m.group(1))
            pct = float(f"{m.group(2)}.{m.group(3)}")
            if pct <= 100 and abs(pct - bar_pct) <= 3.0:
                self.text_ok = True
                return ExpReading(t, exp, pct, bar_pct, "text")
        # 条子还在但字读不到：用条长（不准，只给百分比）
        if self.text_ok and 0 <= bar_pct <= 100:
            return ExpReading(t, None, bar_pct, bar_pct, "bar")
        self.bar = None              # 可能位置变了，下次重找
        return ExpReading(t, src="lost")


class ExpStats:
    """
    把一连串读数变成：本次获得、每小时均速、近 1/5 分钟速度、升级预估、漏段。
    - 升级：百分比从高掉到很低（例如 97% → 2%）。
    - 死亡掉经验：小幅倒退，不算进获得，另外记次数。
    - 两次有效读数相隔太久（> GAP_SEC）就记一个漏段，那段时间的获得照前后差值补上，但标记为未确认。
    """
    GAP_SEC = 20.0

    def __init__(self):
        self.reset()

    def reset(self):
        self.start = None
        self.last = None              # 上一笔有效读数
        self.gained = 0               # 已确认的经验（只算数字读到的）
        self.gained_pct = 0.0         # 用百分比算的获得（数字读不到时也能累积）
        self.unconfirmed = 0          # 漏段补上的经验
        self.gaps = 0
        self.levelups = 0
        self.deaths = 0
        self.hist = collections.deque(maxlen=4000)   # (t, 累积经验或累积百分比)
        self.curve = collections.deque(maxlen=360)   # 每 10 秒一点：近 1 分钟的每小时速度（最多 1 小时）
        self.curve_pts = collections.deque(maxlen=1080)  # (时间, 每小时速度, 前面有没有漏段)；最多 3 小时
        self._gap_pending = False
        self.peak = None                                  # (时间, 速度)
        self._curve_t = None
        self.cur = None

    def _need(self, r):
        """这一级升级需要的总经验（由数字与百分比反推）。"""
        if r.exp and r.pct and r.pct > 0.5:
            return r.exp * 100.0 / r.pct
        return None

    def feed(self, r):
        if not r.ok:
            return
        self.cur = r
        if r.exp is None:            # 只有条长（不准）：拿来显示，不进统计
            return
        if self.start is None:
            self.start = r.t
            self.last = r
            self.hist.append((r.t, 0, 0.0))
            self._curve_t = r.t
            return
        p = self.last
        dt = r.t - p.t
        dpct = r.pct - p.pct
        dexp = None
        if r.exp is not None and p.exp is not None:
            dexp = r.exp - p.exp
        if dpct < -40:                          # 升级
            self.levelups += 1
            need = self._need(p)
            add_pct = (100.0 - p.pct) + r.pct
            if need and r.exp is not None and p.exp is not None:
                dexp = int(need - p.exp) + r.exp
            elif dexp is not None:
                dexp = None
            dpct = add_pct
        elif dpct < -0.005 or (dexp is not None and dexp < 0):   # 倒退：死亡或读错
            if dpct < -0.3:
                self.deaths += 1
            self.last = r
            return
        if dexp is not None and dexp > 0 and self._need(p):
            # 数字跟百分比要对得上，不然当读错
            exp_from_pct = dpct * self._need(p) / 100.0
            if abs(dexp - exp_from_pct) > max(0.02 * self._need(p), 50):
                self.last = r
                return
        if dt > self.GAP_SEC:
            self.gaps += 1
            self._gap_pending = True
            if dexp:
                self.unconfirmed += dexp
        elif dexp:
            self.gained += dexp
        self.gained_pct += max(0.0, dpct)
        self.last = r
        self.hist.append((r.t, self.gained + self.unconfirmed, self.gained_pct))
        if r.t - self._curve_t >= 10:
            self._curve_t = r.t
            v = self.rate_window(60) or 0
            self.curve.append(v)
            self.curve_pts.append((r.t, v, self._gap_pending))
            self._gap_pending = False
            if len(self.curve_pts) >= 3 and (self.peak is None or v > self.peak[1]):
                self.peak = (r.t, v)

    # ---------- 查询 ----------
    def elapsed(self, now=None):
        if self.start is None:
            return 0.0
        return (now or time.time()) - self.start

    def total(self):
        return self.gained + self.unconfirmed

    def rate_hour(self):
        """整段平均：每小时经验（数字）。"""
        el = self.elapsed()
        if el < 30:
            return None
        return self.total() * 3600.0 / el

    def pct_rate_hour(self):
        el = self.elapsed()
        if el < 30:
            return None
        return self.gained_pct * 3600.0 / el

    def rate_window(self, sec, pct=False):
        if len(self.hist) < 2:
            return None
        t1 = self.hist[-1][0]
        idx = 2 if pct else 1
        v1 = self.hist[-1][idx]
        for t, *vals in reversed(self.hist):
            if t1 - t >= sec:
                return (v1 - vals[idx - 1]) * 3600.0 / (t1 - t)
        t0 = self.hist[0][0]
        if t1 - t0 < min(sec, 20):
            return None
        return (v1 - self.hist[0][idx]) * 3600.0 / (t1 - t0)

    def eta_sec(self):
        """预计升级还要几秒（用近 5 分钟的百分比速度，没有就用整段平均）。"""
        if self.cur is None:
            return None
        pr = self.rate_window(300, pct=True) or self.pct_rate_hour()
        if not pr or pr <= 0:
            return None
        return (100.0 - self.cur.pct) / pr * 3600.0


def fmt_num(n):
    """中文万/亿。"""
    if n is None:
        return "—"
    n = float(n)
    if abs(n) >= 1e8:
        return f"{n / 1e8:.2f}亿"
    if abs(n) >= 1e4:
        return f"{n / 1e4:.1f}万"
    return f"{n:.0f}"


if __name__ == "__main__":
    import sys
    img = cv2.imread(sys.argv[1])
    rd = ExpReader()
    r = rd.read(img)
    print(rd.bar, repr(rd.last_text), r)
