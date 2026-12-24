"""Read-only local replay. No access to the game or remote input."""
import json
from bisect import bisect_right
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import cv2
from PIL import Image, ImageTk

def markers(path,count,field="chapters"):
    index=Path(str(path)+".patrol.json")
    try:
        if index.stat().st_size>10_000_000:return []
        data=json.loads(index.read_text("utf8"))
        if not isinstance(data,dict) or data.get("frames")!=count:return []
        rows=data.get(field)
        if not isinstance(rows,list):return []
        out=[]
        for row in rows[:40000 if field=="observations" else 5000]:
            if not isinstance(row,list) or len(row)!=2:continue
            pos,text=row
            if type(pos) is int and 0<=pos<count and isinstance(text,str) and (not out or pos>=out[-1][0]):
                out.append((pos,text[:500]))
        return out
    except (OSError,ValueError,RecursionError):
        return []

def open_video(parent,folder,path=None,initial=0):
    path=path or filedialog.askopenfilename(parent=parent,initialdir=str(folder),filetypes=[("本地录像","*.mp4 *.avi")])
    if not path:return
    cap=cv2.VideoCapture(path)
    try:
        count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or count<1 or not 0<fps<=240:
            raise ValueError("请先停止录屏，再打开已保存的录像")
        return viewer(parent,cap,count,fps,markers(path,count),markers(path,count,"observations"),initial)
    except Exception as exc:
        cap.release()
        messagebox.showerror("无法回放",str(exc),parent=parent)

def viewer(parent,cap,count,fps,rows,observations=(),initial=0):
    top=tk.Toplevel(parent)
    top.title("Astra · 离线录像回放")
    top.geometry(f"{min(1140,top.winfo_screenwidth()-60)}x{min(730,top.winfo_screenheight()-100)}")
    controls=ttk.Frame(top,padding=6)
    controls.pack(fill='x')
    pos=tk.IntVar(top,0)
    stamp=tk.StringVar(top)
    detail=tk.StringVar(top,value="选取时间点回看前 1 秒。等待为决定至首次位移，在途为位移至到达。" if rows else "没有匹配的巡逻索引，可拖动进度条或逐帧查看。")
    label=ttk.Label(top,textvariable=detail,wraplength=950)
    label.pack(fill="x",padx=8)
    observed=tk.StringVar(top)
    indices=[x[0] for x in observations]
    if indices:
        ttk.Label(top,textvariable=observed,wraplength=950).pack(fill="x",padx=8)
    if rows:
        box=ttk.Combobox(top,state="readonly",values=[f"{i/fps:.1f} 秒   {s.partition('  |  ')[0]}" for i,s in rows])
        box.pack(fill="x",padx=8)
        def choose(_):
            i,s=rows[box.current()]
            detail.set("所选记录 · "+s)
            seek(i-round(fps))
        box.bind("<<ComboboxSelected>>",choose)
    stages=("决定换层","实际出发","到达","未到达","中断","到达未复核")
    colors=("#387cd6","#d48816","#189862","#da4949","#da4949","#da4949")
    points=[]
    for index,(frame,text) in enumerate(rows):
        stage=text.split(" · ")[1:2]
        if text.startswith("第") and stage and stage[0] in stages:
            points.append((frame,index,min(3,stages.index(stage[0]))))
    if points:
        positions=[p[0] for p in points]
        legend=ttk.Frame(top)
        legend.pack(fill="x",padx=8)
        for title,color in zip(("决定换层","实际出发","到达","未到达或未复核"),colors):
            ttk.Label(legend,text="● "+title,foreground=color).pack(side="left",padx=5)
        live=tk.StringVar(top)
        ttk.Label(legend,textvariable=live).pack(side="left",padx=6)
        line=tk.Canvas(top,height=34,bg="#182636",highlightthickness=0)
        line.pack(fill="x",padx=8)
        def px(frame):
            return 4+max(1,line.winfo_width()-8)*frame/max(1,count-1)
        def move(i):
            line.coords("cursor",px(i),0,px(i),34)
            j=bisect_right(positions,i)-1
            live.set(rows[points[j][1]][1] if j>=0 else "")
        def draw(_):
            line.delete("all")
            line.create_line(4,0,4,34,fill="white",tags="cursor")
            for frame,index,lane in points:
                x,y=px(frame),5+8*lane
                line.create_oval(x-3,y-3,x+3,y+3,fill=colors[lane],outline="")
            move(pos.get())
        def click(e):
            frame,index,lane=min(points,key=lambda p:(px(p[0])-e.x)**2+(5+8*p[2]-e.y)**2)
            box.current(index)
            choose(None)
        line.bind("<Configure>",draw)
        line.bind("<Button-1>",click)
    panel=ttk.Label(top,anchor="center")
    panel.pack(expand=True,fill="both")
    job=None
    closed=False
    def pause():
        nonlocal job
        if job is not None:top.after_cancel(job)
        job=None
        play.configure(text="播放")
    def show(i):
        i=max(0,min(i,count-1))
        if int(cap.get(cv2.CAP_PROP_POS_FRAMES))!=i:
            cap.set(cv2.CAP_PROP_POS_FRAMES,i)
        ok,img=cap.read()
        if not ok:
            detail.set("当前帧无法解码，请尝试其他位置")
            return False
        rgb=Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB))
        rgb.thumbnail((max(320,top.winfo_width()-8),max(180,top.winfo_height()-190)))
        panel.photo=ImageTk.PhotoImage(rgb,master=top)
        panel.config(image=panel.photo)
        j=bisect_right(indices,i)-1
        observed.set("最近采样 · "+observations[j][1] if j>=0 and i-indices[j]<=fps else "")
        pos.set(i)
        if points:move(i)
        stamp.set(f"{i/fps:.1f} / {count/fps:.1f} 秒")
        return True
    def seek(i):
        pause()
        show(int(float(i)))
    def step():
        nonlocal job
        job=None
        if pos.get()>=count-1 or not show(pos.get()+1):
            pause()
            return
        job=top.after(max(1,round(1000/fps)),step)
    def toggle():
        nonlocal job
        if job is not None:
            pause()
            return
        if pos.get()>=count-1:show(0)
        play.config(text="暂停")
        job=top.after(max(1,round(1000/fps)),step)
    def cleanup(e):
        nonlocal closed
        if e.widget is top and not closed:
            closed=True
            if job is not None:top.after_cancel(job)
            cap.release()
    top.bind("<Destroy>",cleanup)
    play=ttk.Button(controls,text="播放",command=toggle)
    play.pack(side="left")
    for title,delta in (("上一帧",-1),("下一帧",1)):
        ttk.Button(controls,text=title,command=lambda d=delta:seek(pos.get()+d)).pack(side="left")
    ttk.Label(controls,textvariable=stamp).pack(side="right")
    tk.Scale(controls,orient="horizontal",variable=pos,from_=0,to=count-1,showvalue=False,command=seek).pack(side="left",fill="x",expand=True)
    top.update_idletasks()
    show(max(0,min(int(initial),count-1)))
    return top
