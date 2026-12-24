"""Read-only, bounded runtime observations. All timestamps are monotonic."""
from collections import Counter, deque

class Pulse:
    def __init__(self):
        self.events=deque(maxlen=32)
        self.switch=deque(maxlen=1024)
        self.count=Counter()
        self.state=self.prev=self.side=self.last=''
        self.start=self.last_move=self.born=None
        self.frames=self.bad=0
        self.walk_start=self.last_walk=None
        self.origin=None
        self.live={}
        self.speeds=deque(maxlen=40)

    def speed(self,v):
        self.speeds.append(v)
        if len(self.speeds)>=8:
            from statistics import median
            center=median(self.speeds)
            mad=median(abs(v-center) for v in self.speeds)
            self.count['实测移速中位数']=round(center,1)
            self.count['移速中位绝对偏差']=round(mad,1)

    def sample(self,t,state,keys,stamp,pid,x):
        if self.born is None:self.born=t
        side=next((k for k in ('left','right') if k in keys),'')
        fresh=isinstance(stamp,(float,int)) and 0<=t-stamp<.35
        if stamp!=self.last and fresh:self.frames+=1
        self.last=stamp
        self.bad+=int(not fresh)
        self.count['采样']+=1
        while self.switch and t-self.switch[0]>=60:self.switch.popleft()
        if state!=self.state:
            if self.state:
                self.switch.append(t)
                self.count['切换']+=1
                if self.state=='暂停或中断':self.count['退出中断']+=1
            self.prev,self.state,self.start=self.state,state,t
            self.events.append([round(t-self.born,2),self.prev,state,str(pid),sorted(keys)])
            if state=='暂停或中断':self.side=''
        if state=='暂停或中断':
            self.walk_start=self.last_walk=None
        if side and self.side and side!=self.side:self.count['方向反转含转身']+=1
        if not side or not fresh or state!='移动' or pid is None:
            self.walk_start=None
        else:
            if not self.walk_start or self.walk_start[:2]!=(side,pid):
                self.walk_start=(side,pid,t)
            if t-self.walk_start[2]>=.14:
                if self.last_walk and self.last_walk[0]!=side and self.last_walk[1]==pid and t-self.last_walk[2]<=.7:
                    self.count['同台快速折返']+=1
                self.last_walk=(side,pid,t)
        if side:self.side=side
        if not fresh or not side or x is None or pid is None or state!='移动':
            self.origin=None
        elif not self.origin or pid!=self.origin[0] or abs(x-self.origin[1])>=8:
            self.origin=(pid,x,t)
        still=round(t-self.origin[2],2) if self.origin else 0
        self.count['最长移动无位移秒']=max(still,self.count['最长移动无位移秒'])
        self.live={'当前':state,'上一状态':self.prev,'持续秒':round(t-self.start,2),
                   '按键':' '.join(sorted(keys)) or '—','近60秒切换':len(self.switch),
                   '采集帧龄ms':round((t-stamp)*1000) if isinstance(stamp,(float,int)) else '—',
                   '移动无位移秒':still,'平台':str(pid)}
    def result(self):
        return dict(live=self.live.copy(),counts=dict(self.count),timeline=list(self.events),
                    stale=self.bad,frames=self.frames)

def lines(data):
    if not data:return ['等待运行采样']
    rows=[f'{k}  {v}' for k,v in data['live'].items()]
    rows.extend(f'{k}  {v}' for k,v in data['counts'].items())
    rows.append(f"过期或缺失采样  {data['stale']}    有效帧  {data['frames']}")
    rows.append('最近状态变化 · 秒 / 前后状态 / 平台 / 按键')
    rows.extend(f"{t:7.2f}  {old} → {new}   {p}   {' '.join(keys)}" for t,old,new,p,keys in reversed(data['timeline']))
    return rows

def panel(app):
    import tkinter as tk
    old=getattr(app,'_debug85',None)
    if old and old.winfo_exists():
        old.destroy()
        return
    w=app._debug85=tk.Toplevel(app.root)
    w.title('运行监控 · 状态时间线（只读）')
    box=tk.Text(w,width=62,height=31,bg='#101b21',fg='#b7eee4',padx=12,pady=10)
    box.pack(fill='both',expand=True)
    timer=None
    def cancel(event):
        if event.widget is w and timer is not None:w.after_cancel(timer)
    w.bind('<Destroy>',cancel,add='+')
    try:
        import psutil
        process=psutil.Process()
        process.cpu_percent(None)
    except Exception:
        process=None
    def refresh():
        nonlocal timer,process
        timer=w.after(400,refresh)
        j=getattr(getattr(app,'bot_obj',None),'journal',None)
        data=None
        if j and hasattr(j,'pulse85'):
            if not j.lock.acquire(False):
                return
            try:data=j.pulse85.result()
            finally:j.lock.release()
        if data and process is not None:
            try:
                data['live']['进程CPU / 内存 / 线程']=f'{process.cpu_percent(None):.1f}% / {process.memory_info().rss/1048576:.0f} MB / {process.num_threads()}'
            except Exception:
                process=None
        pos=box.yview()[0]
        box.config(state='normal')
        box.delete('1.0','end')
        box.insert('end','\n'.join(lines(data)))
        box.yview_moveto(pos)
        box.config(state='disabled')
    refresh()
