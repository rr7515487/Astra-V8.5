"""本地录像与静帧复核。独立 CPU 推理，仅读文件，无游戏输入。"""
from 配置与维护 import 目录布局 as _layout
import statistics
import json
import os
import queue
import threading
import time
import uuid
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import cv2
import numpy as np
from PIL import Image, ImageTk


def inspect_frame(det, frame):
    hits = det.detect(frame)
    if getattr(det,"_fails",0):
        raise RuntimeError("模型推理失败")
    shown = frame.copy()
    boxes = []
    def box(kind, rect, color):
        x,y,w,h,score,name = rect
        x,y,w,h = map(int,(x,y,w,h))
        boxes.append([kind,str(name),x,y,w,h,round(float(score),3)])
        cv2.rectangle(shown,(x,y),(x+w,y+h),color,2)
        cv2.putText(shown,f"{kind}{len(boxes)} {score:.2f}",(x,max(15,y-4)),0,.5,color,1,cv2.LINE_AA)
    for m in hits:
        box("M",(m.x,m.y,m.w,m.h,m.score,m.mob_id),(90,100,255))
    for d in det.last_drops:
        box("D",d,(0,220,255))
    if det.last_player:
        box("P",det.last_player,(165,255,90))
    return shown,boxes


def annotate(folder, result, verdict, note, *, original=False):
    source,model,conf,idx,fps,frame,_,boxes = result
    folder.mkdir(parents=True,exist_ok=True)
    stem = folder / (time.strftime("%Y%m%d_%H%M%S_")+uuid.uuid4().hex[:8])
    data = dict(confidence=conf,frame=idx,
                seconds=idx/fps,verdict=verdict,note=note,boxes=boxes,
                fields=["类型","类别或朝向","x","y","宽","高","分数"])
    from 配置与维护.配置存储 import atomic
    if original:
        data.update(source=str(source),model=str(model))
        ok,raw=cv2.imencode(".png",frame)
        if not ok:
            raise ValueError("原始帧保存失败")
        atomic(stem.with_suffix(".png"),raw.tobytes())
    atomic(stem.with_suffix(".json"),json.dumps(data,ensure_ascii=False,indent=2).encode())
    return stem.name


def worker(requests,results,stop):
    from 视觉识别.模型检测 import YoloDetector
    cap = det = source = config = None
    try:
        while not stop.is_set():
            job = requests.get()
            if job is None:
                break
            seq,path,model,conf,idx = job
            try:
                if config != (model,conf):
                    det = YoloDetector(str(model),conf=conf,device="cpu")
                    config = (model,conf)
                if path != source:
                    if cap is not None:
                        cap.release()
                    source = cap = None
                    if path.suffix.lower() in (".jpg",".jpeg",".png",".bmp"):
                        still = cv2.imdecode(np.fromfile(str(path),np.uint8),1)
                        if still is None:
                            raise ValueError("图片读取失败")
                        fps,n = 1,1
                    else:
                        cap = cv2.VideoCapture(str(path))
                        fps,n = cap.get(cv2.CAP_PROP_FPS),int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                        if not cap.isOpened() or not 0 < fps < 1000 or n<1:
                            raise ValueError("无法读取视频，请检查编码、帧率与时长")
                    source = path
                idx = min(n-1,max(0,idx))
                if cap is None:
                    frame = still
                else:
                    if round(cap.get(cv2.CAP_PROP_POS_FRAMES))!=idx:
                        cap.set(cv2.CAP_PROP_POS_FRAMES,idx)
                    ok,frame = cap.read()
                    if not ok:
                        raise ValueError("无法读取该帧")
                    idx = max(0,round(cap.get(cv2.CAP_PROP_POS_FRAMES))-1)
                shown,boxes = inspect_frame(det,frame)
                results.put((seq,n,(source,model,conf,idx,fps,frame,shown,boxes)))
            except Exception as exc:
                results.put((seq,0,str(exc)))
    finally:
        if cap is not None:
            cap.release()


class Replay:
    def __init__(self,app,parent,base):
        self.base = base
        self.path = self.result = None
        self.seq = self.idx = 0
        self.fps = self.n = 1
        self.playing = False
        self.requests,self.results,self.stop = queue.Queue(),queue.Queue(),threading.Event()
        self.model = tk.StringVar(value=app.vars["YOLO_MODEL"][0].get())
        try:
            self.conf = float(app.vars["YOLO_CONF"][0].get())
        except (KeyError,ValueError,tk.TclError):
            self.conf = .30
        self.status = tk.StringVar(value="选择本地视频或截图。仅检测原始画面，不发送按键。")
        self.details = tk.StringVar()
        self.preview = tk.StringVar()
        top = ttk.Frame(parent)
        top.pack(fill="x")
        ttk.Button(top,text="打开录像或截图",command=self.open).pack(side="left")
        ttk.Button(top,text="切换模型",command=self.choose).pack(side="left",padx=6)
        ttk.Label(top,textvariable=self.preview).pack(side="left")
        self.model_label()
        self.canvas = tk.Canvas(parent,bg="#0d1418",height=170,highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,pady=5)
        self.canvas.bind("<Configure>",lambda e:self.paint())
        nav = ttk.Frame(parent)
        nav.pack(fill="x")
        self.play = ttk.Button(nav,text="抽帧播放",command=self.toggle)
        self.play.pack(side="left")
        for name,step in [("上一帧",-1),("下一帧",1)]:
            ttk.Button(nav,text=name,width=7,command=lambda s=step:self.seek(self.idx+s)).pack(side="left",padx=2)
        self.slider = ttk.Scale(nav,from_=0,to=1,command=lambda v:self.seek(round(float(v))))
        self.slider.pack(side="left",fill="x",expand=True,padx=6)
        self.clock = ttk.Label(nav,text="0.00 s",width=19)
        self.clock.pack(side="right")
        ttk.Label(parent,textvariable=self.status).pack(anchor="w",pady=3)
        ttk.Label(parent,textvariable=self.details,wraplength=670).pack(anchor="w")
        row = ttk.Frame(parent)
        row.pack(fill="x",pady=4)
        for kind in ("正确","误报","漏检"):
            ttk.Button(row,text=kind,width=7,command=lambda k=kind:self.mark(k)).pack(side="left",padx=2)
        ttk.Button(row,text="标注目录",command=self.folder).pack(side="right")
        self.marks = []
        self.period = tk.StringVar(value="按时间顺序标记连续两波以上的刷新帧")
        ttk.Button(row,text="记刷新",command=self.measure).pack(side="left",padx=4)
        ttk.Button(row,text="清空计时",command=self.reset_period).pack(side="left")
        ttk.Label(parent,textvariable=self.period).pack(anchor="w")
        self.parent = parent
        parent.bind("<Destroy>",self.close)
        self.started = False

    def reset_period(self):
        self.marks.clear()
        self.period.set("按时间顺序标记连续两波以上的刷新帧")

    def measure(self):
        if self.playing:
            self.toggle()
        if self.result is None or self.n<2:
            self.period.set("请先选中录像中的刷新帧")
            return
        if self.marks and self.idx<=self.marks[-1]:
            self.period.set("请选择上次标记之后的帧，或清空计时重新开始")
            return
        self.marks.append(self.idx)
        delta = [(b-a)/self.fps for a,b in zip(self.marks,self.marks[1:])]
        if not delta:
            self.period.set(f"第 1 波 {self.idx/self.fps:.2f} 秒，继续标记下一波")
        else:
            self.period.set(f"{len(self.marks)} 波    最近间隔 {delta[-1]:.2f} 秒    中位数 {statistics.median(delta):.2f} 秒    范围 {min(delta):.2f}–{max(delta):.2f} 秒")

    def close(self,event):
        self.stop.set()
        self.requests.put(None)

    def folder(self):
        d = self.base/"识别标注"
        d.mkdir(exist_ok=True)
        os.startfile(_layout.locate(d))

    def model_label(self):
        p = Path(self.model.get())
        self.preview.set(f"{p.parent.name}/{p.name}   CPU · 阈值 {self.conf:g}" if p.name else "请选择 ONNX 模型")

    def choose(self):
        p = filedialog.askopenfilename(parent=self.parent,filetypes=[("模型","*.onnx")])
        if p:
            self.model.set(p)
            self.model_label()
            self.seek(self.idx)

    def open(self):
        path = filedialog.askopenfilename(parent=self.parent,initialdir=_layout.locate(self.base/"日志"),
            filetypes=[("视频或图片","*.mp4 *.avi *.mkv *.mov *.png *.jpg *.jpeg *.bmp")])
        if path:
            self.reset_period()
            self.path = Path(path)
            self.n = 1
            self.seek(0)

    def seek(self,idx,auto=False):
        if not auto:
            self.playing = False
            self.play.config(text="抽帧播放")
        if not self.path:
            return
        if not self.started:
            threading.Thread(target=worker,args=(self.requests,self.results,self.stop),daemon=True).start()
            self.started = True
            self.parent.after(35,self.poll)
        self.seq += 1
        self.idx = max(0,min(self.n-1,idx))
        self.result = None
        self.status.set("正在分析…")
        self.details.set("")
        while not self.requests.empty():
            try:
                self.requests.get_nowait()
            except queue.Empty:
                break
        self.requests.put((self.seq,self.path,Path(self.model.get()),self.conf,self.idx))

    def toggle(self):
        if self.n<2:
            return
        self.playing = not self.playing
        self.play.config(text="暂停" if self.playing else "抽帧播放")
        if self.playing:
            self.seek(0 if self.idx>=self.n-1 else self.idx,True)

    def poll(self):
        try:
            seq,n,res = self.results.get_nowait()
        except queue.Empty:
            seq = -1
        if seq==self.seq:
            if not n:
                self.playing=False
                self.play.config(text="抽帧播放")
                self.canvas.delete("all")
                self.status.set(res[:85])
            else:
                self.n,self.result = n,res
                self.idx,self.fps = res[3:5]
                self.slider.configure(to=max(1,n-1),value=self.idx)
                self.clock.config(text=f"{self.idx/self.fps:.2f} / {(n-1)/self.fps:.2f} s")
                boxes = res[-1]
                self.status.set(f"第 {self.idx+1}/{n} 帧    M 怪物 {sum(b[0]=='M' for b in boxes)}    D 掉落 {sum(b[0]=='D' for b in boxes)}    P 人物 {sum(b[0]=='P' for b in boxes)}    仅模型检测")
                self.details.set("   ".join(f"{b[0]}{i} {b[1]}" for i,b in enumerate(boxes,1))[:88])
                self.paint()
                if self.playing:
                    if self.idx>=n-1:
                        self.toggle()
                    else:
                        self.parent.after(175,lambda:self.playing and self.seq==seq and self.seek(self.idx+max(1,round(self.fps/5)),True))
        self.parent.after(35,self.poll)

    def paint(self):
        if self.result is None:
            return
        im = Image.fromarray(cv2.cvtColor(self.result[6],cv2.COLOR_BGR2RGB))
        w,h = self.canvas.winfo_width(),self.canvas.winfo_height()
        im.thumbnail((max(1,w),max(1,h)))
        self.photo = ImageTk.PhotoImage(im)
        self.canvas.delete("all")
        self.canvas.create_image(w//2,h//2,image=self.photo)

    def mark(self,kind):
        if self.playing:
            self.toggle()
        if self.result is None:
            self.status.set("请先等待当前帧分析完成")
            return
        result = self.result
        note = simpledialog.askstring("标注"+kind,"可填目标编号或漏检物品，例如 M2 是宠物、左下角漏卷轴",parent=self.parent)
        if note is not None:
            try:
                original=messagebox.askyesnocancel("标注保存范围","是：另存原图和完整路径（仅本地）。\n否：只保存无路径标注 JSON，含备注，注意不要填写私密信息。",default="no",parent=self.parent)
                if original is None:
                    return
                name = annotate(self.base/"识别标注",result,kind,note,original=original)
                self.status.set(f"已保存{kind} · {name}")
            except Exception as exc:
                messagebox.showerror("标注保存失败",str(exc),parent=self.parent)
