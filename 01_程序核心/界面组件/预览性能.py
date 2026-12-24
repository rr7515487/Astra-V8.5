"""Bounded, thread-safe timings for the current desktop process."""
from collections import deque
from threading import Lock, active_count
from math import ceil
import time
import queue
from 界面组件 import 帧追踪 as r2
import sys
import weakref
import threading
from itertools import count
from contextlib import contextmanager

# Only scalar metadata. No callback, image, text or traceback references.
_events = deque(maxlen=8192)
_slow = deque(maxlen=128)
_guard = Lock()
_serial = count(1)
_local = threading.local()
clock = time.perf_counter


_refs = {}


@contextmanager
def model_frame(tag):
    previous = getattr(_local,'model_tag',0)
    _local.model_tag = tag
    try:
        yield
    finally:
        _local.model_tag = previous


def model_token(obj):
    return getattr(_local,'model_tag',0) or token(obj)


def capture(frame, stamp, epoch, ms):
    tag = token(frame, fresh=True)
    r2.start(tag, stamp, epoch)
    record('采集调用',ms,tag)
    return tag


def token(obj, *, fresh=False):
    # A bounded identity map avoids storing addresses or retaining frames.
    if obj is None:
        return 0
    key = id(obj)
    with _guard:
        old = _refs.get(key)
        if not fresh and old and old[0]() is obj:
            return old[1]
        try:
            ref = weakref.ref(obj)
        except TypeError:
            return 0
        if len(_refs) >= 512:
            _refs.pop(next(iter(_refs)))
        tag = next(_serial)
        _refs[key] = ref,tag
        return tag


def record(stage, ms, link='', site='', failed=False):
    try:
        if not site:
            f = sys._getframe(1)
            site = f.f_globals.get('__name__','')+'.'+f.f_code.co_name
        thread = threading.current_thread()
        row = (clock(), stage, max(0., ms), site, thread.name[:48],
               threading.get_native_id(), link, failed)
        with _guard:
            _events.append(row)
            if failed or ms >= 50:
                _slow.append(row)
        if isinstance(link,int) and link:
            r2.stage(link,stage,row[2],row[5],failed)
    except Exception:
        pass


def events(slow=False):
    with _guard:
        return list(_slow if slow else _events)


@contextmanager
def span(stage, link='', target=None):
    f = sys._getframe(2)
    site = f.f_globals.get('__name__','')+'.'+f.f_code.co_name
    del f
    if target is not None:
        try:
            name = getattr(target,'__qualname__',None)
            site += '→'+(name if isinstance(name,str) else type(target).__name__)[:90]
        except Exception:
            pass
    start = clock()
    failed = True
    try:
        yield
        failed = False
    finally:
        record(stage,(clock()-start)*1000,link,site,failed)


class TimedQueue(queue.Queue):
    def __init__(self, stage):
        super().__init__()
        self.stage = stage

    def _put(self, item):
        super()._put((clock(),next(_serial),item))

    def _get(self):
        start, token, item = super()._get()
        _local.token = token
        record(self.stage+'排队',(clock()-start)*1000,token)
        return item


class LogQueue(TimedQueue):
    """Bound admission, never block a producer holding an application lock."""
    def __init__(self, limit=8192, reserve=512):
        super().__init__('日志')
        self.maxsize = limit
        self.reserve = reserve
        self.rejected = self.critical = self.peak = 0
        self.sealed = False

    def put(self, item, block=True, timeout=None):
        text = str(item)
        important = any(k in text.lower() for k in
                        ('错误','失败','异常','超时','断开','警告','⚠','error','fatal','traceback'))
        with self.not_empty:
            if self.sealed or self._qsize() >= self.maxsize-(0 if important else self.reserve):
                self.rejected += 1
                self.critical += int(important)
                return False
            self._put(text)
            self.unfinished_tasks += 1
            self.peak = max(self.peak,self._qsize())
            self.not_empty.notify()
            return True

    def seal(self):
        with self.mutex:
            self.sealed = True


def ticket(q):
    return getattr(_local,'token',0) if isinstance(q,TimedQueue) else 0


def detail():
    now = clock()
    groups = {}
    rows = events()
    for stamp,stage,ms,*_ in rows:
        if now-stamp <= 60:
            groups.setdefault(stage,[]).append(ms)
    lines = ['近60秒 · 最近8192段 · 毫秒   N / P50 / P95 / P99 / MAX']
    for stage,data in sorted(groups.items()):
        data.sort()
        n=len(data)
        lines.append(f'{stage}   {n} / '+ ' / '.join(
            f'{data[ceil(q*n)-1]:.3f}' for q in (.5,.95,.99,1)))
    lines.append('最近慢段 ≥50ms 或异常（最多128条，跨分钟）及最近采样 · 关联号仅在本进程有效')
    for stamp,stage,ms,site,name,tid,link,bad in reversed(events(True)+rows[-12:]):
        lines.append(f'{now-stamp:.2f}s前 {stage} {ms:.3f}ms {site} {name}#{tid} 关联={link} '+('异常' if bad else ''))
    return '\n'.join(lines)



class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.rows = {}

    def add(self, key, ms):
        f = sys._getframe(1)
        record(key,ms,site=f.f_globals.get('__name__','')+'.'+f.f_code.co_name)
        del f
        with self.lock:
            if key not in self.rows:
                self.rows[key] = deque(maxlen=600)
            self.rows[key].append((time.monotonic(), max(0, ms)))

    def report(self):
        cutoff = time.monotonic() - 60
        with self.lock:
            data = [(k, list(v)) for k,v in self.rows.items()]
        lines = [f"近 60 秒 · 每项最多 600 次 · Python 线程 {active_count()}",
                 "项目    样本数    平均 / P95 / 峰值（毫秒）"]
        for name, row in data:
            values = sorted(ms for t,ms in row if t >= cutoff)
            n = len(values)
            if n:
                lines.append(f"{name}    {n}    {sum(values)/n:.1f} / {values[ceil(.95*n)-1]:.1f} / {values[-1]:.1f}")
        return "\n".join(lines)


metrics = Metrics()


def pressure64(old,age):
    # Smooth bursts, avoid oscillating the display cap.
    return old*.8+min(.5,max(0.,age))*.2

def render64(opt,pressure,draw_ms):
    fps=cadence(opt,opt.get("eco62",True))
    if not opt.get("eco62",True) or opt.get("crop"):return fps
    if pressure>.2:return min(10,fps)
    if pressure>.14:return min(15,fps)
    if draw_ms>0:return min(fps,max(10,int(750/draw_ms)))
    return fps

def cadence(opt, eco):
    if not opt.get("visible", True):
        return 2
    fps = max(1, opt.get("fps", 15))
    if opt.get("mini_topo"):
        return min(5, fps)
    if eco and opt.get("target") != "home":
        return min(10, fps)
    return fps


def open_panel(a):
    import tkinter as tk
    from tkinter import ttk
    win = getattr(a, "_perf62", None)
    if win is not None and win.winfo_exists():
        win.lift()
        return
    win = a._perf62 = tk.Toplevel(a.root)
    win.title("运行性能与启动偏好")
    for key, title, default in [
        ("eco62", "降低侧栏和迷你预览帧率（立即生效）", True),
        ("mini62", "手动启动挂机后打开迷你面板", False)]:
        var = tk.BooleanVar(win, value=a.prefs.get(key, default))
        ttk.Checkbutton(win,text=title,variable=var,
                        command=lambda k=key,v=var:a.save_ui(k,v.get())).pack(anchor="w",padx=16,pady=5)
    def inspect_segments():
        box = tk.Toplevel(win)
        box.title('分段诊断 · 快照')
        view = tk.Text(box,width=110,height=32,wrap='char')
        def update():
            view.configure(state='normal')
            view.delete('1.0','end')
            summary = getattr(a,'_log_status85',lambda:'')()
            channel = vars(a).get('_status85')
            if channel is not None:
                row = channel.read(a)
                summary += f"\n快照采样异常 {channel.errors} · "
                summary += (f"序号 {row.seq} · 年龄 {(time.monotonic()-row.stamp)*1000:.1f} ms · 引擎 {row.engine} · 绘制 {row.render}"
                            if row else "无有效快照")
            view.insert('end',summary+'\n'+detail())
            view.configure(state='disabled')
        ttk.Button(box,text='刷新快照',command=update).pack()
        scroll = ttk.Scrollbar(box,command=view.yview)
        scroll.pack(side='right',fill='y')
        view.configure(yscrollcommand=scroll.set)
        view.pack(fill='both',expand=True)
        update()
    ttk.Button(win,text='分段诊断（函数与线程）',command=inspect_segments).pack()
    from 配置与维护.状态快照 import demo, replay
    def review():
        channel = vars(a).get('_status85')
        replay(win,channel.history() if channel is not None else (),"最近会话")
    ttk.Button(win,text="最近会话回放",command=review).pack()
    ttk.Button(win,text="离线模拟回放",command=lambda:replay(win,demo(),"模拟样例")).pack()
    label = ttk.Label(win, justify="left", padding=16)
    label.pack(anchor="w")
    def refresh():
        label.configure(text=metrics.report())
        win.after(1000, refresh)
    refresh()

def preview_image(frame, size):
    """Return a PIL image retaining its own RGBA buffer, never the capture frame."""
    import cv2
    from PIL import Image
    h,w = frame.shape[:2]
    if size != (w,h):
        interp = cv2.INTER_AREA if size[0] < w or size[1] < h else cv2.INTER_LINEAR
        frame = cv2.resize(frame,size,interpolation=interp)
    return Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGBA))


def run_preview_worker(jobs, closing):
    """Only one detector job can be outstanding. Release its frame when idle."""
    from queue import Empty
    while not closing():
        try:
            job = jobs.get(timeout=.25)
        except Empty:
            continue
        try:
            if not closing():
                job()
        finally:
            jobs.task_done()
            del job
