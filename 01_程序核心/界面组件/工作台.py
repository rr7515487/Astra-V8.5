from 配置与维护 import 目录布局 as _layout
from 界面组件.界面公共组件 import *
from pathlib import Path
from 配置与维护.诊断与恢复 import diag,audit,save_pose

from 界面组件.控件库 import CropWindow,PolygonEditor
from tkinter.scrolledtext import ScrolledText

def help_page(app):
    from 界面组件.教程中心 import show
    return show(app)

def report(app):
    w=tk.Toplevel(app.root);w.title("定位与页面性能")
    out=ScrolledText(w,width=74,height=21,bg=C["page"],fg=C["fg"],font=("Microsoft YaHei UI",10))
    out.pack(fill="both",expand=True)
    def refresh():
        from 数据与分析.怪物性能 import metrics
        pos=out.yview()[0]
        out.configure(state="normal");out.delete("1.0","end");out.insert("end",metrics.report()+"\n\n"+diag.report());out.configure(state="disabled")
        out.yview_moveto(pos)
        w.after(800,refresh)
    refresh()

def pulse(app):
    last=time.perf_counter()
    def tick():
        late=1000*(time.perf_counter()-last)-250
        if late>80:diag.timing("主线程延迟",late)
        pulse(app)
    app.root.after(250,tick)

def tools(app,yf):
    box=ttk.Frame(yf);box.grid(row=7,column=0,columnspan=3,sticky="ew",pady=5)
    def ids():
        import 战斗与巡逻.核心运行 as bot
        return sorted(bot.map_monsters(app.md,app.vars["MOB_ADDITIONS"][0].get()))
    def fresh():
        with app.latest_lock:
            if app.latest and app.latest[0] is not None:return app.latest[0].copy()
        messagebox.showwarning("标定","请先打开游戏画面预览。")
    def calibrate():
        frame=fresh()
        if frame is None:return
        def done(fr,rect):
            loc=app._make_locator();loc.dx=loc.dy=0
            result=loc.detect(fr)
            if result.get("source")!="名牌":return messagebox.showwarning("未找到名牌","请先框选清晰的名牌，再进行标定。")
            x,y,w,h=rect
            dx=x+w//2-result["feet"][0];dy=y+h-result["feet"][1]
            if max(abs(dx),abs(dy))>80:return messagebox.showwarning("偏移过大","请检查名牌和角色是否一致。")
            if messagebox.askyesno("脚底标定",f"脚底偏移 X {dx:+d}，Y {dy:+d} 像素，应用到当前方案？"):
                for k,v in zip(("TAG_DX","TAG_DY"),(dx,dy)):app.vars[k][0].set(v)
                app._reload_templates()
                app.save_config()
        CropWindow(app,"框住站立角色全身，底边贴脚底，不含名牌",frame,on_done=done)
    for k,label in (("TAG_DX","偏移 X"),("TAG_DY","Y")):
        ttk.Label(box,text=label).pack(side="left")
        ttk.Spinbox(box,from_=-80,to=80,width=5,textvariable=app._var(k,"int",0)).pack(side="left",padx=3)
    ttk.Button(box,text="框选脚底标定",command=calibrate).pack(side="left")
    ttk.Button(box,text="定位诊断",command=lambda:report(app)).pack(side="left",padx=4)
    bar=ttk.Frame(yf);bar.grid(row=8,column=0,columnspan=3,sticky="ew",pady=4)
    cb=ttk.Combobox(bar,state="readonly",width=23)
    def refill():
        cb["values"]=[f"{mid}  {mob_name(mid)}" for mid in ids()]
        if cb.get() not in cb["values"]:cb.set("")
    cb.configure(postcommand=refill);cb.pack(side="left")
    def grab():
        mid=cb.get().split(" ")[0]
        if mid not in ids():return messagebox.showinfo("实机截怪","请先在左侧选择本图怪物。")
        fr=fresh()
        if fr is None:return
        def store(img,mask):
            try:p=save_pose(img,mid,mask=mask)
            except Exception as ex:return messagebox.showwarning("未保存",str(ex))
            app.mob_det=None
            app.log(f"已保存 {p}，重新开始挂机后生效。")
        def crop(frame,rect):
            x,y,w,h=rect
            PolygonEditor(app.root,frame[y:y+h,x:x+w].copy(),"怪物",store)
        CropWindow(app,"只框一只怪物，下一步圈出身体轮廓",fr,on_done=crop)
    def check():
        mids=ids()
        if not mids:return messagebox.showinfo("模板查重","请先选择有怪物的地图。")
        w=tk.Toplevel(app.root);w.title("本图模板查重")
        text=ScrolledText(w,width=64,height=18,bg=C["page"],fg=C["fg"]);text.pack(fill="both",expand=True)
        text.insert("end","正在检查…")
        import queue
        q=queue.Queue()
        def worker():
            try:q.put(audit(mids))
            except Exception as ex:q.put(str(ex))
        def wait():
            if q.empty():w.after(100,wait);return
            text.delete("1.0","end");text.insert("end",q.get())
        threading.Thread(target=worker,daemon=True).start();wait()
    ttk.Button(bar,text="实机截怪",command=grab).pack(side="left",padx=3)
    ttk.Button(bar,text="本图查重",command=check).pack(side="left")
    ttk.Button(bar,text="实机目录",command=lambda:open_bank()).pack(side="left",padx=3)
    def open_bank():
        path=_layout.locate(Path(APP_DIR)/"mobs")/"实机";path.mkdir(exist_ok=True,parents=True);os.startfile(_layout.locate(path))

def recovery(app):
    md=app.md
    if md is None:return messagebox.showinfo("独立回正","先选择地图。")
    w=tk.Toplevel(app.root);w.title("独立回正路线");w.transient(app.root);w.grab_set()
    ttk.Label(w,text=f"地图 {md.id}  ·  从掉落平台依次加入，最后一站选回归平台。\n每个方案保存一条。全图巡逻只在路线外、且目标为末站时使用。").pack(padx=14,pady=12)
    path=app.vars["RECOVERY_PATH"][0]
    mid,_,seq=path.get().partition(":")
    opts=[str(p.id) for p in md.platforms]
    route=[v for v in seq.split(",") if v in opts] if str(md.id)==mid else []
    label=tk.StringVar()
    def refresh():
        label.set(" → ".join("P"+v for v in route) or "空路线 · 使用原导航")
    refresh()
    ttk.Label(w,textvariable=label,wraplength=440,foreground=C["link"]).pack(pady=10)
    row=ttk.Frame(w);row.pack(padx=12,pady=12)
    cb=ttk.Combobox(row,values=["P"+v for v in opts],width=9,state="readonly");cb.pack(side="left")
    if opts:cb.current(0)
    def add():
        v=cb.get()[1:]
        if v in opts and v not in route and len(route)<32:route.append(v);refresh()
    def save():
        if len(route)==1:return messagebox.showwarning("路线不完整","至少加入两个平台，或清空关闭。",parent=w)
        if route:
            from 地图与寻路.寻路层 import NavGraph
            g=NavGraph(md,bot.physics(),bot.EXIT_ABOVE)
            for a,b in zip(route,route[1:]):
                if g.path(("P",int(a)),int(b)) is None:return messagebox.showwarning("不可达",f"P{a} → P{b} 无可用路径",parent=w)
        path.set(str(md.id)+":"+",".join(route) if route else "")
        if app.save_config() is not None:w.destroy()
    def preview85():
        if len(route)<2:return messagebox.showinfo("回正预览","请至少添加两个平台",parent=w)
        from 地图与寻路.地图编辑器 import launch
        w.grab_release()
        editor=launch(app,tab=5)
        if getattr(editor,'source',None) is md and editor.owner==editor.identity():
            editor.recovery_path(['P'+i for i in route])
            editor.win.lift()
        else:w.grab_set()
    for name,fn in [("加入",add),("撤销",lambda:(route and route.pop(),refresh())),("清空",lambda:(route.clear(),refresh())),("预览路线",preview85),("保存路线",save)]:
        ttk.Button(row,text=name,command=fn).pack(side="left",padx=2)
