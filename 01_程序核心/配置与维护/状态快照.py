"""Read-only desktop telemetry. No Tk objects, commands or frame buffers in samples."""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, replace
import threading
from 界面组件 import 预览性能 as perf
import time

TTL = 2.0
PERIOD = .12


@dataclass(frozen=True, slots=True)
class Status:
    seq: int
    stamp: float
    epoch: int
    mode: str = "定点"
    paused: bool = False
    manual: bool = False
    route: str = ""
    counts: str = ""
    next_action: str = ""
    buff: str = "增益：—"
    frame: float = 0.
    engine: bool = False
    render: bool = False
    queue: int = 0
    paint_ms: float = 0.
    pose_tag: int = 0

    def fresh(self, now):
        return 0 <= now-self.stamp <= TTL


def collect(ui, cfg, seq, stamp, epoch, runner):
    from 战斗与巡逻.增益状态 import summary
    wall = time.time()
    motion = runner.motion
    counters = dict(getattr(runner,"stats",{}))
    rounds = counters.get("rounds",0)
    recover = counters.get("recover",0)
    kind = cfg.MODE
    mode = {"fixed":"定点","grab":"抢怪","platform":"平台巡逻"}.get(kind,str(kind))
    if kind=="grab" and not getattr(cfg,"GRAB_ON",True):
        mode = "抢怪（抢放暂停）"
    if kind=="platform" and cfg.PATROL_STYLE=="full":
        mode = "全图巡逻"
        route = tuple(getattr(runner,"_full_patrol_route",()) or ())
        idx = getattr(runner,"_full_patrol_index",0)
        station = (f"P{route[idx]} ({idx+1}/{len(route)})"
                   if isinstance(idx,int) and 0<=idx<len(route) else "等待定位")
        counts = f"全图巡逻 {station}　{rounds} 圈　{{drops}}"
        action = "全图巡逻中"
    elif kind=="platform":
        counts = f"平台巡逻 P{cfg.PLAT_PLATFORM}　打了 {rounds} 轮　{{drops}}　回平台 {recover} 次"
        action = "平台巡逻中"
    else:
        counts = f"{{drops}}　归位 {counters.get('home',0)} 次　回平台 {recover} 次"
        if cfg.LOOT_ENABLED:
            left = max(0,int(runner.next_loot-wall))
            action = f"下次补漏巡图：{left//60} 分 {left%60} 秒后（已绕 {counters.get('loot',0)} 次）"
        else:
            action = "补漏巡图：关闭（只捡看到的掉落物）" if cfg.LOOT_ON_DROP else "捡东西：都关闭"
    arrive = getattr(ui,"_observed_arrival",None)
    engine = getattr(ui,"engine",None)
    frame = arrive[1] if arrive and arrive[0] is engine and engine is not None else 0.
    render = getattr(ui,"_render_th",None)
    queue = getattr(ui,"log_q",None)
    sample = getattr(motion,'_direct_player_frame',None)
    tag = 0
    if isinstance(sample,tuple) and len(sample)==3 and isinstance(sample[0],(float,int)) and 0 <= stamp-sample[0] < .35:
        tag = perf.r2.exact(perf.token(sample[1]),sample[0])
    return Status(seq,stamp,epoch,mode,bool(motion.paused),
        bool(getattr(motion,"manual_takeover",False)),
        str(getattr(motion,"nav_stats","")) if getattr(motion,"nav_preview",()) else "",
        counts,action,summary(runner,cfg.BUFFS,cfg.FLOWER_DURATION,wall=wall,mono=stamp),
        frame,bool(engine and engine.is_alive()),bool(render and render.is_alive()),
        queue.qsize() if queue is not None else 0,float(getattr(ui,"_t_paint",0.)),tag)


class Channel:
    """Per-run ownership. Reserve the sequence before collecting outside the lock."""
    def __init__(self, token, epoch):
        self.token = token
        self.epoch = epoch
        self.lock = threading.Lock()
        self.rows = deque(maxlen=120)
        self.seq = self.errors = 0
        self.closed = False

    def current(self, ui):
        return (not self.closed and not getattr(ui,'_closing',False)
                and vars(ui).get('_active_run80') is self.token
                and vars(ui).get('_status85') is self
                and getattr(ui,'_source_epoch',0)==self.epoch)

    def close(self):
        with self.lock:
            self.closed = True

    def sample(self, ui, cfg, *, force=False):
        with self.lock:
            if not self.current(ui):
                return False
            now = time.monotonic()
            if not force and self.rows and now-self.rows[-1].stamp<PERIOD:
                return False
            self.seq += 1
            seq = self.seq
            runner = ui.bot_obj
        if runner is None:
            return False
        begin = perf.clock()
        try:
            row = collect(ui,cfg,seq,now,self.epoch,runner)
        except Exception:
            with self.lock:
                self.errors += 1
            return False
        with self.lock:
            if (not self.current(ui) or runner is not ui.bot_obj or
                    not row.fresh(time.monotonic()) or
                    (self.rows and (row.seq<=self.rows[-1].seq or row.stamp<self.rows[-1].stamp))):
                return False
            self.rows.append(row)
            if row.pose_tag:
                self.published_at = perf.clock()
                perf.record('状态发布',(self.published_at-begin)*1000,row.pose_tag)
            return True

    def read(self, ui):
        with self.lock:
            if self.rows and self.current(ui):
                row = self.rows[-1]
                if row.fresh(time.monotonic()):
                    if row.pose_tag:
                        perf.record('状态读取',(perf.clock()-self.published_at)*1000,row.pose_tag)
                    return row
        return None

    def history(self):
        with self.lock:
            return tuple(self.rows)


@contextmanager
def sampling(ui, cfg, token):
    channel = vars(ui).get('_status85')
    if channel is None or channel.token is not token:
        raise RuntimeError("快照会话失效")
    stop = threading.Event()
    def run():
        while channel.current(ui):
            channel.sample(ui,cfg,force=True)
            if stop.wait(PERIOD):
                return
    th = threading.Thread(target=run,name="Astra状态快照",daemon=True)
    try:
        th.start()
    except RuntimeError:
        # Telemetry unavailability must not abort the engine.
        with channel.lock:
            channel.errors += 1
        channel.close()
        yield
        return
    try:
        yield
    finally:
        channel.close()
        stop.set()
        th.join()


def present(row, drops, now):
    """Same immutable input for live labels and isolated playback."""
    if row is None or not row.fresh(now):
        return ("状态待更新","—","—","增益：—","","暂停状态待确认")
    mode = ("手动接管" if row.manual else "已暂停") if row.paused else "挂机中"
    title = row.mode + (mode if not row.paused else "·"+mode)
    if not row.frame or not 0<=now-row.frame<=TTL:
        title += " · 画面过期或未到达"
    route = "青线 路线   橙点 动作   绿圈 终点   "+row.route if row.route else ""
    button = "保持暂停" if row.manual else ("▶ 继续" if row.paused else "⏸ 暂停")
    return title,row.counts.replace("{drops}",drops),row.next_action,row.buff,route,button


def demo():
    base = Status(1,10.,1,"定点",counts="{drops}　归位 1 次",frame=10.,engine=True,render=True)
    return (base, replace(base,seq=2,stamp=11.,paused=True),
            replace(base,seq=3,stamp=13.,paused=True,manual=True),
            replace(base,seq=4,stamp=14.,frame=14.,route="路线已恢复"))


def replay(parent, rows, title):
    import tkinter as tk
    from tkinter import ttk
    rows = tuple(rows)
    win = tk.Toplevel(parent)
    win.title("离线状态回放 · "+title)
    label = ttk.Label(win,padding=16,justify="left",wraplength=580)
    label.pack(fill="both",expand=True)
    if not rows:
        label.config(text="暂无会话记录，可使用模拟回放。")
        return win
    pos = tk.IntVar(win,value=0)
    job = None
    def show(*_):
        r = rows[pos.get()]
        text = present(r,"掉落统计未录制",r.stamp)
        label.config(text=f"只读回放 {pos.get()+1}/{len(rows)} · 来源 {r.epoch} · 序号 {r.seq}\n"+
                     "\n".join(text)+f"\n引擎 {r.engine} · 绘制 {r.render} · 日志队列 {r.queue} · 贴图 {r.paint_ms:.1f} ms")
    def advance():
        nonlocal job
        job = None
        i = pos.get()
        if i+1<len(rows):
            pos.set(i+1)
            if i+2<len(rows):
                job = win.after(max(1,int((rows[i+2].stamp-rows[i+1].stamp)*1000)),advance)
    def play():
        nonlocal job
        if job is not None:
            win.after_cancel(job)
            job = None
        elif len(rows)>1:
            if pos.get()==len(rows)-1:
                pos.set(0)
            i = pos.get()
            job = win.after(max(1,int((rows[i+1].stamp-rows[i].stamp)*1000)),advance)
    def cancel(event):
        nonlocal job
        if event.widget is win and job is not None:
            win.after_cancel(job)
            job = None
    win.bind("<Destroy>",cancel,add="+")
    pos.trace_add("write",show)
    tk.Scale(win,from_=0,to=len(rows)-1,variable=pos,orient="horizontal",length=480).pack()
    ttk.Button(win,text="播放 / 暂停",command=play).pack()
    show()
    return win

