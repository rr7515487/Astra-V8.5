"""Observation-only transfer timing. All samples use the capture monotonic clock."""
import time
from bisect import bisect_left


class Transfer:
    def __init__(self, runner, origin, target, decision):
        self.runner = runner
        self.target = target
        self.finished = False
        self.number = getattr(runner, "transfer_number", 0) + 1
        self.start = decision
        self.x = origin.x
        self.y = getattr(origin, "y", None)
        self.departed = self.landed = None
        self.last = decision
        runner.transfer_number = self.number
        source = "绳梯" if origin.on_ladder else f"P{origin.pid}"
        self.route = f"{source} → P{target}"
        self.label = f"第{runner.transfer_number}段 {source} → P{target}"
        self.mark("决定换层", decision)

    def mark(self, stage, stamp, extra=""):
        title = f"{self.label} · {stage}{extra}"
        sink = getattr(self.runner, "record_transfer", None)
        journal = getattr(self.runner, "journal", None)
        try:
            if sink:
                sink(stamp, title)
            if journal:
                journal.event("换层时间", 阶段=title, 距决定秒=round(stamp-self.start, 3),
                              行程=self.number, 已确认出发=self.departed is not None)
        except Exception as exc:
            # Diagnostic output must not interrupt navigation or key release.
            if not getattr(self.runner, "_timeline_warned", False):
                self.runner._timeline_warned=True
                self.runner.log(f"换层时间记录异常 {exc}")

    def observe(self, state, stamp):
        if self.finished or stamp is None or not self.last < stamp <= time.monotonic():
            return
        self.last = stamp
        self.landed = None
        if (not state.ok or not getattr(state, "scroll_trusted", True)
                or time.monotonic()-stamp > .55 or state.x is None):
            return
        y = getattr(state, "y", None)
        moved = abs(state.x-self.x) >= 12 or (
            y is not None and self.y is not None and abs(y-self.y) >= 12)
        if moved and self.departed is None:
            self.departed = stamp
            self.mark("实际出发", stamp, f" · 等待 {stamp-self.start:.2f} 秒")
        if not state.on_ladder and state.platform is not None and state.pid == self.target:
            self.landed = stamp

    def finish(self, ok):
        if self.finished:
            return
        self.finished = True
        confirmed = ok and self.landed is not None
        self.outcome=("到达" if confirmed else "中断" if ok is None else
                      "到达未复核" if ok else "未到达")
        save = getattr(getattr(self.runner, "journal", None), "transfer", None)
        if save:
            complete = confirmed and self.departed is not None and self.departed < self.landed
            result = self.outcome
            try:
                save(self.route, result, self.departed-self.start if complete else None,
                     self.landed-self.departed if complete else None,
                     self.landed-self.start if confirmed else None)
            except Exception as exc:
                self.runner.log(f"换层汇总异常 {exc}")
        if not ok or self.landed is None:
            stage = self.outcome
            detail = " · 未确认出发" if ok is False and self.departed is None else ""
            self.mark(stage, time.monotonic(), detail)
            return
        travel = (f"在途 {self.landed-self.departed:.2f} 秒"
                  if self.departed is not None and self.landed>self.departed
                  else "在途采样不足")
        self.mark("到达", self.landed, f" · {travel} · 合计 {self.landed-self.start:.2f} 秒")


def merge(frames, chapters, events):
    if not frames:
        return []
    points=[]
    for stamp, title in events:
        i=min(len(frames)-1,bisect_left(frames,stamp))
        if i and abs(frames[i-1]-stamp) <= abs(frames[i]-stamp):
            i-=1
        points.append((i,title))
    # Keep all three milestones even if a slow recording mapped them to one frame.
    return sorted((points + chapters[:max(0,5000-len(points))])[:5000],key=lambda p:p[0])
