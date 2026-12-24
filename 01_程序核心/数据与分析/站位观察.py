"""首页只读观察。没有采集、输入、文件、网络和控制入口。"""
import math
import re
import time
import tkinter as tk
from collections import deque
from dataclasses import dataclass

UNKNOWN="未知"
_CV=re.compile(r" (模板\+YOLO候选|模板独立)(?:·局部)? P([0-9]{1,7}) \(-?\d+,-?\d+\) 相似度(0\.\d{3}|1\.000) 连续([1-9]\d{0,6})帧$")


def duration(value):
    whole=max(0,int(value))
    return f"{whole//3600:02}:{whole//60%60:02}:{whole%60:02}"


def recognition(mode,arrival,now,alive):
    if mode=="idle":return "空闲"
    if mode not in ("bot","preview") or not alive or arrival is None:return UNKNOWN
    age=now-arrival
    if not math.isfinite(age) or age<0:return UNKNOWN
    return "有新帧" if age<=2 else "中断"


def execution(mode,kind,alive,motion,stopping,ended):
    if kind=="bot" and alive:
        if stopping:return UNKNOWN,"已请求停止"
        if mode!="bot" or motion is None:return UNKNOWN,"等待执行状态"
        flags=[]
        if getattr(motion,"lie_active",None) is True:flags.append("提示待人工处理")
        if getattr(motion,"map_lost",None) is True:flags.append("小地图不可用")
        paused=getattr(motion,"paused",None)
        if paused is True:
            return "手动暂停"," / ".join(["手动操作",*flags])
        if flags:return "其他暂停"," / ".join(flags)
        if paused is not False:return UNKNOWN,""
        if getattr(getattr(motion,"per",None),"slow",None) is True:return UNKNOWN,"低速状态，原因未知"
        return "运行","执行线程"
    if mode=="bot" or motion is not None:return UNKNOWN,""
    if mode in ("idle","preview"):return ("停止" if ended else "空闲"),""
    return UNKNOWN,""


@dataclass(frozen=True)
class Event:
    number:int
    observed:str
    title:str
    seen_at:float
    model:str=UNKNOWN
    cv:str=UNKNOWN
    platform:str=UNKNOWN
    action:str=UNKNOWN


class Observations:
    """One event per direct source. Clock, class name or position never join events."""
    def __init__(self):
        self.events=deque(maxlen=6)
        self.count=0
        self.previous=None
        self.pause=None
        self.ended=False
        self._source=None
        self._seen=None
        self._rows=None
        self._last={}

    def emit(self,title,**stages):
        self.count+=1
        self.events.appendleft(Event(self.count,time.strftime("%H:%M:%S"),title,time.monotonic(),**stages))

    def cv_message(self,line):
        # Existing scanner message has one confirmed template and platform region.
        # The nearby model signal is not an independently identified target.
        if " 相似度" not in line or len(line)>512:return
        match=_CV.search(line)
        if match:
            src,pid,score,n=match.groups()
            self.emit("模板报告",model="邻近候选，关联未知" if "+" in src else UNKNOWN,
                      cv=f"已确认 {score} · {n} 帧",platform=f"P{pid} 区域，贴合未知")

    def change(self,source,state,reason,now):
        key=(state,reason)
        if self._source is not source:
            self._source=source
            self._seen=self._rows=self.pause=None
            self._last.clear()
        if key!=self.previous:
            self.pause=None
            if state in ("手动暂停","其他暂停","停止") or (state=="运行" and self.previous is not None):
                self.emit("执行变化",action=state+(" · "+reason if reason and state!="运行" else ""))
            self.previous=key
        if state in ("手动暂停","其他暂停"):
            if self.pause is None:self.pause=now
            return f"{state} · {reason} · 已观察 ≥ {duration(now-self.pause)}"
        return state+(" · "+reason if reason else "")

    def candidates(self,det,motion,now):
        # Retain only the current identity of the existing result lists. Never keep frames.
        seen=getattr(motion,"drops_seen",None)
        if seen is not self._seen:
            self._seen=seen
            if isinstance(seen,tuple) and len(seen)==2 and isinstance(seen[1],(list,tuple)):
                for row in seen[1][:64]:
                    if isinstance(row,(list,tuple)) and len(row)>=8 and row[7]=="不在地上":
                        if now-self._last.get("ground",-100)>=4:
                            self._last["ground"]=now
                            self.emit("平台筛选",model="有候选",platform="未贴合（程序判定）")
                        break
        rows=getattr(det,"last_drops",None)
        if rows is self._rows:return
        self._rows=rows
        if not isinstance(rows,(list,tuple)) or not rows or now-self._last.get("model",-100)<4:return
        row=rows[0]
        if not isinstance(row,(tuple,list)) or len(row)<6:return
        try:score=float(row[4])
        except (ValueError,TypeError,OverflowError):return
        if not 0<=score<=1:return
        self._last["model"]=now
        self.emit("模型快照",model=f"{len(rows)} 个 · 首项 {score:.3f}")


class HomeObserver:
    def __init__(self,home,rail,colors):
        self.data=Observations()
        self.index=0
        self.cursor=None
        self.fold=None
        self._layout=None
        self._last_render=None
        self._last_status=None
        self._wide=None
        self.bar=tk.Frame(home,bg=colors["side"])
        self.bar.pack(side="top",fill="x",padx=6,pady=(4,0))
        self.bar.columnconfigure(1,weight=1)
        def status(text,fg):
            return tk.Label(self.bar,text=text,anchor="w",bg=colors["side"],fg=fg,
                            font=("Microsoft YaHei UI",10,"bold"),padx=10,pady=4)
        self.visual=status("识别  未知",colors["cyan"])
        self.action=status("执行  未知",colors["fg"])
        self.visual.grid(row=0,column=0,sticky="ew")
        self.action.grid(row=0,column=1,sticky="ew")
        self.bar.bind("<Configure>",self._fit_status,add="+")
        self.panel=tk.Frame(rail,bg=colors["card"])
        self.panel.pack(side="top",fill="x",padx=9,pady=(6,1))
        head=tk.Frame(self.panel,bg=colors["card"])
        head.pack(fill="x")
        def button(label,callback):
            w=tk.Button(head,command=callback,text=label,relief="flat",bd=0,padx=5,pady=3,
                        font=("Microsoft YaHei UI",9,"bold"),bg=colors["side"],fg=colors["fg"],
                        cursor="hand2",activebackground=colors["plot"],activeforeground=colors["cyan"])
            return w
        self.toggle=button("诊断事件",self._toggle)
        self.toggle.pack(side="left")
        self.older=button("旧 ›",lambda:self._move(1))
        self.older.pack(side="right")
        self.newer=button("‹ 新",lambda:self._move(-1))
        self.newer.pack(side="right",padx=2)
        self.body=tk.Frame(self.panel,bg=colors["side"])
        self.lines=[]
        for i in range(5):
            row=tk.Label(self.body,bg=colors["side"],fg=colors["cyan"] if not i else colors["fg"],
                         font=("Microsoft YaHei UI",9,"bold" if not i else "normal"),anchor="w",justify="left")
            row.pack(fill="x",padx=7,pady=(3 if not i else 0,2))
            self.lines.append(row)
        rail.bind("<Configure>",self._fit,add="+")
        self.rail=rail
        self._render()

    def _fit_status(self,e):
        wide=e.width>=590
        self.action.configure(wraplength=max(130,e.width-(180 if wide else 35)))
        if self._wide==wide:return
        self._wide=wide
        self.action.grid_configure(row=0 if wide else 1,column=1 if wide else 0,columnspan=1 if wide else 2)

    def _fit(self,e):
        layout=e.height>=525 and e.width>=243
        for line in self.lines:line.config(wraplength=max(140,e.width-36))
        if self._layout!=layout:
            self._layout=layout
            self._render()

    def _toggle(self):
        self.fold=not self._open()
        self._render()

    def _open(self):
        return bool(self._layout) if self.fold is None else self.fold

    def _move(self,delta):
        events=self.data.events
        self.index=max(0,min(len(events)-1,self.index+delta))
        self.cursor=events[self.index].number if self.index else None
        self._render()

    def _render(self):
        events=self.data.events
        opened=self._open()
        if self.cursor is not None:
            self.index=next((i for i,item in enumerate(events) if item.number==self.cursor),0)
            if not self.index:self.cursor=None
        key=(self.data.count,opened,self.index)
        if self._last_render==key:return
        self._last_render=key
        self.toggle.config(text=("▾ " if opened else "▸ ")+f"诊断事件 {self.index+1 if events else 0}/{len(events)}")
        self.newer.config(state="normal" if self.index else "disabled")
        self.older.config(state="normal" if self.index+1<len(events) else "disabled")
        if not opened:
            self.body.pack_forget()
            return
        self.body.pack(fill="x",pady=(4,0))
        if events:
            t=events[self.index]
            lines=(f"E{t.number:03}   {t.observed}   {t.title}",f"模型   {t.model}",f"CV      {t.cv}",
                   f"平台   {t.platform}",f"执行   {t.action}")
        else:
            lines=("尚无诊断事件","只显示直接可核实的阶段","独立观测不会按时间合并","编号只在本次打开期间有效","只读 · 最近 6 条")
        for widget,text in zip(self.lines,lines):widget.config(text=text)

    def tick(self,app,stopping):
        engine=getattr(app,"engine",None)
        kind=getattr(app,"_engine_kind",None)
        mode=app.mode
        alive=bool(engine and engine.is_alive())
        motion=getattr(app.bot_obj,"motion",None)
        source,arrival=getattr(app,"_observed_arrival",(None,None))
        now=time.monotonic()
        visual=recognition(mode,arrival if source is engine else None,now,alive)
        state,reason=execution(mode,kind,alive,motion,stopping,self.data.ended)
        if mode=="bot" and alive and motion is not None:self.data.ended=False
        if self.data._source is not engine and kind=="preview":
            # A pre-existing detector result cannot be presented as a new observation.
            self.data.change(engine,state,reason,now)
            self.data._rows=getattr(getattr(app,"mob_det",None),"last_drops",None)
        label=self.data.change(engine,state,reason,now)
        self._status(visual,label)
        if alive and visual=="有新帧":
            det=getattr(motion,"_mobdet",None) if kind=="bot" else getattr(app,"mob_det",None)
            self.data.candidates(det,motion,now)
        self._render()
        if hasattr(self,"evidence"):
            try:
                self.evidence.tick(now,arrival if source is engine else None,visual,label,state,reason)
            except Exception:
                self.evidence.cancel("缓存不可用，已清空")

    def _status(self,visual,label):
        if self._last_status!=(visual,label):
            self.visual.config(text="识别  "+visual)
            self.action.config(text="执行  "+label)
            self._last_status=visual,label

    def observe(self,app,stopping):
        try:
            self.tick(app,stopping)
        except (AttributeError,IndexError,TypeError,ValueError,RuntimeError,tk.TclError):
            self._status(UNKNOWN,UNKNOWN)
