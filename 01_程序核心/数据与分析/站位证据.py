"""Read-only presentation snapshots. No input, networking, extra capture or automatic writes."""
from 配置与维护 import 目录布局 as _layout
from collections import deque
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import io,json,math,os,sqlite3,stat,time,zipfile
import tkinter as tk
from tkinter import ttk,messagebox,filedialog


def clock(ts):
    if ts is None or not math.isfinite(ts):return "未知"
    return time.strftime("%H:%M:%S",time.localtime(ts))


def stamp(now):
    return clock(time.time()-(time.monotonic()-now)) if now is not None else "未知"


def same_frame(per,frame):
    if per is None or frame is None:return False
    if getattr(per,"frame",None) is frame:return True
    snapshot=getattr(per,"_snap",None)
    return isinstance(snapshot,tuple) and len(snapshot)>=2 and snapshot[1] is frame


def binding(app):
    """Require a UI-picked handle, exact current pin, a window-only source and same engine."""
    import sys
    pin=getattr(app,"_evidence_pin",None)
    if not pin or app.mode not in ("preview","bot"):return None
    if getattr(sys.modules.get("视觉识别.小地图识别"),"PINNED_HWND",None)!=pin[0]:return None
    per=getattr(app,"_preview_per",None) if app.mode=="preview" else getattr(app.bot_obj,"per",None)
    grabber=getattr(per,"grabber",None)
    if grabber is None or getattr(grabber,"hwnd",None)!=pin[0]:return None
    method=getattr(grabber,"method",None)
    if getattr(grabber,"used",None)=="视窗撷取" and method in ("window","auto"):
        label="已选窗口"
    elif method=="wgc" and getattr(grabber,"used",None)=="WGC视窗撷取" and getattr(grabber,"_wgc_hwnd",None)==pin[0]:
        label="已选窗口 · WGC"
    else:return None
    return (pin,app.engine,per,app.mode,app.md,label)


def tag_frame(app,frame):
    """Metadata only. Never hold the frame or turn on an input source."""
    try:
        source=binding(app)
        if source is not None and same_frame(source[2],frame):
            return (source[0],id(source[1]),id(source[2]),source[3],id(source[4]),source[5]),id(frame)
    except (AttributeError,RuntimeError,TypeError):
        return None
    return None


def equal_source(a,b):
    return bool(a and b and a[0] is b[0] and a[1] is b[1] and a[2] is b[2] and
                a[3]==b[3] and a[4] is b[4] and a[5]==b[5])


def thumbnail(frame):
    import cv2
    h,w=frame.shape[:2]
    if min(w,h)<16 or w*h>16000000:return None
    factor=min(1,560/w,340/h)
    preview=cv2.resize(frame,(max(1,round(w*factor)),max(1,round(h*factor))),interpolation=cv2.INTER_AREA)
    ok,buf=cv2.imencode(".jpg",preview,[cv2.IMWRITE_JPEG_QUALITY,75])
    if not ok or buf.nbytes>196608:return None
    return buf.tobytes()


def catalog(base,mid):
    """One local, read-only snapshot; never open the preference or icon table."""
    p=_layout.locate(Path(base).resolve()/"astra_drops.sqlite")
    if p.is_symlink() or not p.is_file() or p.resolve()!=p or getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("资料库不可用")
    if not str(mid).isascii() or not str(mid).isdigit() or len(str(mid))>12:raise ValueError("无地图编号")
    if any(p.with_name(p.name+s).exists() for s in ("-wal","-journal")):raise ValueError("资料库更新中")
    with closing(sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True,timeout=.2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        rows=db.execute("SELECT DISTINCT kind,substr(name,1,80) FROM drops WHERE mid=? "
                        "AND kind IN ('卷轴','装备') ORDER BY kind,name LIMIT 301",(int(mid),)).fetchall()
    return rows,time.strftime("%Y-%m-%d %H:%M",time.localtime(p.stat().st_mtime))


def info(app):
    md=getattr(app,"md",None)
    mid=str(getattr(md,"id","") or "")
    name=str(getattr(md,"name","") or "").strip().replace("\n"," ")[:40]
    return mid if mid.isascii() and mid.isdigit() else "",name


class ShortBuffer:
    def __init__(self):
        self.frames=deque(maxlen=12)
        self.clear()

    def clear(self):
        self.source=None
        self.frames.clear()
        self.deadline=0
        self.start=0
        self.draft=None

    def begin(self,source,now):
        self.clear()
        if source is not None:
            self.source=source
            self.start=now
            self.deadline=now+120
        return bool(source)

    def valid(self,current,now):
        if self.source is None:return False
        if now>=self.deadline or not equal_source(current,self.source):
            self.clear()
            return False
        if self.draft is None:
            while self.frames and now-self.frames[0][0]>6:self.frames.popleft()
        return True

    def push(self,now,arrival,tag,frame):
        if self.draft is not None or self.source is None or not tag or tag[1]!=id(frame):return
        pin,engine,per,mode,md,label=self.source
        if tag[0]!=(pin,id(engine),id(per),mode,id(md),label) or arrival is None or arrival<self.start or not 0<=now-arrival<=1:return
        if self.frames and arrival-self.frames[-1][0]<.5:return
        jpeg=thumbnail(frame)
        if jpeg:self.frames.append((arrival,clock(time.time()-(now-arrival)),jpeg))

    def freeze(self,now,mid,events,visual,action):
        if not self.source or self.draft or not self.frames or now-self.frames[-1][0]>2:return False
        packets=[]
        for record in events:
            if self.start<=record.seen_at and 0<=now-record.seen_at<=6:
                values=asdict(record)
                seen=values.pop("seen_at")
                values["age_ms"]=round((now-seen)*1000)
                values["event_id"]="E%03d"%values.pop("number")
                values["target_id"]=None
                packets.append(values)
        frames=[dict(file=f"frames/F{n:02}.jpg",observed=t,age_ms=round((now-ts)*1000))
                for n,(ts,t,_) in enumerate(self.frames,1)]
        self.draft=dict(schema="astra-evidence-v1",created=time.strftime("%Y-%m-%d %H:%M:%S"),
                        source=self.source[5],map_id=mid or None,recognition=visual,execution=action,
                        frames=frames,observations=packets,
                        note="时间为显示侧收到的时间。事件各自独立；未知目标 ID 不与其他事件或画面合并。")
        self.deadline=now+90
        return True

    def package(self):
        if not self.draft:raise ValueError("无草稿")
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",zipfile.ZIP_STORED) as z:
            z.writestr("summary.json",json.dumps(self.draft,ensure_ascii=False,indent=2))
            for frame,(_,_,jpg) in zip(self.draft["frames"],self.frames):
                z.writestr(frame["file"],jpg)
        return out.getvalue()


class EvidenceBar:
    def __init__(self,parent,observer,app,base,colors,stopping):
        self.owner=observer
        self.app=app
        self.base=base
        self.stopping=stopping
        self.buf=ShortBuffer()
        self.current_map=None
        self.loaded=None
        self.event_floor=0
        self.window=None
        self.visual=self.action="未知"
        self.action_time=None
        self.last_code=None
        self.notice="未缓存"
        self.dates=tk.Label(parent,anchor="w",justify="left",bg=colors["side"],fg=colors["muted"],font=("Microsoft YaHei UI",9))
        self.dates.grid(row=2,column=0,columnspan=2,sticky="ew",padx=10,pady=(0,3))
        bar=tk.Frame(parent,bg=colors["side"])
        bar.grid(row=3,column=0,columnspan=2,sticky="ew",padx=6,pady=(0,4))
        self.map_btn=ttk.Button(bar,text="地图资料",command=self.open_card)
        self.arm_btn=ttk.Button(bar,text="开启缓存",command=self.toggle)
        self.mark_btn=ttk.Button(bar,text="留证",command=self.mark,state="disabled",width=6)
        self.save_btn=ttk.Button(bar,text="保存草稿",command=self.save,state="disabled")
        for item in (self.map_btn,self.arm_btn,self.mark_btn,self.save_btn):item.pack(side="left",padx=2)
        self.hint=tk.Label(bar,text=self.notice,bg=colors["side"],fg=colors["cyan"],anchor="w")
        self.hint.pack(side="left",padx=5,fill="x",expand=True)
        self._last=None
        self.current_engine=None

    def current(self):
        app=self.app
        if self.stopping() or not app.engine or not app.engine.is_alive():return None
        return binding(app)

    def cancel(self,message):
        self.buf.clear()
        self.app._evidence_frame=None
        self.notice=message
        self.render(time.monotonic())

    def toggle(self):
        now=time.monotonic()
        if self.buf.source is not None:return self.cancel("已清空")
        source=self.current()
        if not source:
            self.cancel("未锁定，未缓存")
            return messagebox.showinfo("无法缓存","请先在下拉框手动锁定单个目标窗口并确认已有新画面。拒绝屏幕模式、未绑定或不可确认来源。",parent=self.app.root)
        if not messagebox.askyesno("开启短时缓存","仅使用当前选中窗口的已有预览。最多缓存最近 6 秒的 12 张缩略图（可能含隐私），仅存内存，2 分钟后自动结束。切换来源、停止或关闭会清空。",parent=self.app.root,default="no"):return
        if not equal_source(source,self.current()):return self.cancel("来源已变化")
        self.buf.begin(source,time.monotonic())
        self.render(now)

    def render(self,now):
        buf=self.buf
        armed=bool(buf.source)
        draft=bool(buf.draft)
        can_mark=bool(armed and not draft and buf.frames and now-buf.frames[-1][0]<=2)
        label=(f"草稿 · {len(buf.frames)} 张" if draft else f"内存 · {len(buf.frames)} 张") + f" · {max(0,int(buf.deadline-now))}s" if armed else self.notice
        key=(armed,draft,can_mark,label)
        if key==self._last:return
        self._last=key
        self.hint.config(text=label)
        self.arm_btn.config(text="清空缓存" if armed else "开启缓存")
        self.mark_btn.config(state="normal" if can_mark else "disabled")
        self.save_btn.config(state="normal" if draft else "disabled")

    def mark(self):
        now=time.monotonic()
        if not self.buf.valid(self.current(),now):return self.cancel("缓存已过期")
        if self.buf.freeze(now,info(self.app)[0],self.owner.data.events,self.visual,self.action):
            self.render(now)

    def save(self):
        snapshot=self.buf.draft
        if not snapshot:return
        fn=filedialog.asksaveasfilename(parent=self.app.root,defaultextension=".zip",filetypes=[("本机证据包","*.zip")],
             initialfile=time.strftime("仅本地证据_%Y%m%d_%H%M%S.zip"),title="保存至本机：含窗口缩略图及诊断，请勿外发")
        if not fn:return
        if self.buf.draft is not snapshot or not self.buf.valid(self.current(),time.monotonic()):
            return self.cancel("草稿已失效")
        try:
            dest=Path(fn)
            if dest.suffix.lower()!=".zip" or str(dest).startswith("\\\\"):raise ValueError("仅支持新的本地 ZIP 文件")
            if os.name=="nt":
                import ctypes
                if ctypes.windll.kernel32.GetDriveTypeW(str(dest.parent.resolve().anchor))!=3:
                    raise ValueError("只允许本地固定磁盘，请选择非同步目录")
            data=self.buf.package()
            with dest.open("xb") as f:f.write(data)
        except (OSError,ValueError) as e:
            return messagebox.showerror("未保存","请选择本地新文件名，不覆盖已有文件。错误类型："+type(e).__name__,parent=self.app.root)
        self.cancel("已保存、缓存已清空")

    def tick(self,now,arrival,visual,action,state,reason):
        app=self.app
        if self.current_map is not app.md or self.current_engine is not app.engine:
            self.last_code=None
            changed=self.current_map is not app.md
            self.current_map=app.md
            self.current_engine=app.engine
            if changed:self.loaded=clock(time.time()) if app.md else "未知"
            self.event_floor=self.owner.data.count
            if self.window is not None and self.window.winfo_exists():self.window.destroy()
        code=(state,reason)
        if self.last_code!=code:
            self.last_code=code
            self.action_time=clock(time.time()) if state!="未知" else "未知"
        self.visual,self.action=visual,action
        self.dates.config(text=f"识别 · 帧到达 {stamp(arrival) if visual not in ('空闲','未知') else '未知'}     执行 · 线程状态变更观测 {self.action_time}")
        if self.buf.source:
            if not self.buf.valid(self.current(),now) or visual!="有新帧":
                return self.cancel("过期或来源变化，已清空")
            if self.buf.draft is None:
                with app.latest_lock:
                    tag=getattr(app,"_evidence_frame",None)
                    frame=app.latest[0] if app.latest else None
                    when=getattr(app,"_observed_arrival",(None,None))[1]
                self.buf.push(now,when,tag,frame)
        self.render(now)

    def open_card(self):
        app=self.app
        mid,name=info(app)
        if self.window is not None and self.window.winfo_exists():self.window.destroy()
        win=self.window=tk.Toplevel(app.root)
        win.title("地图资料 · 只读快照")
        win.transient(app.root)
        box=ttk.Frame(win,padding=12);box.pack(fill="both",expand=True)
        ttk.Label(box,text=(name or "地图名未知")+"   /   "+(mid or "ID 未知"),font=("Microsoft YaHei UI",13,"bold")).pack(anchor="w")
        md=app.md
        label=f"本机已加载地图 · 首次观察 {self.loaded or '未知'}，不是画面识图结果。"
        if md is not None:label+=f" 平台 {len(md.platforms)} · 梯绳 {len(md.ladders)}"
        ttk.Label(box,text=label,wraplength=530).pack(anchor="w",pady=5)
        manual=getattr(app,"_manual_map_label",None)
        if manual and str(manual[0])==mid:
            ttk.Label(box,text=f"本次手填 {manual[2]} · {manual[1] or '已清除'}").pack(anchor="w")
        ttk.Label(box,text="当前观测 · 仅列本地图打开后的近 6 秒，不与图鉴推断关联").pack(anchor="w",pady=(12,4))
        now=time.monotonic()
        records=[x for x in self.owner.data.events if x.number>self.event_floor and 0<=now-x.seen_at<=6 and x.title!="执行变化"]
        rows=[f"E{x.number:03} · {x.observed}  {x.title}   模型 {x.model} / CV {x.cv} / 平台 {x.platform}" for x in records]
        ttk.Label(box,text="\n".join(rows) or "未知 · 暂无可核对的近期观测",wraplength=530,justify="left").pack(anchor="w")
        ttk.Label(box,text="资料库可能掉落 · 卷轴 / 装备（不代表现场掉落）").pack(anchor="w",pady=(15,5))
        try:
            entries,modified=catalog(self.base,mid)
            note=f"本地数据库文件修改于 {modified} · 查询于 {clock(time.time())}，资料版本时效未知。"
            if len(entries)>300:note+="仅显示前 300 项。"
        except (ValueError,sqlite3.Error,OSError):
            entries=[];note="资料库不可用、正在更新或地图未知。请核实本地资料再刷新。"
        ttk.Label(box,text=note,wraplength=530).pack(anchor="w")
        listing=tk.Listbox(box,width=68,height=9,exportselection=False)
        listing.pack(fill="both",expand=True,pady=7)
        for kind,item in entries[:300]:listing.insert("end",f"{kind}    {item or '未命名'}")
        if not entries:listing.insert("end","无可显示记录，不代表不会掉落。")
        ttk.Button(box,text="刷新本机快照",command=self.open_card).pack(side="right")
