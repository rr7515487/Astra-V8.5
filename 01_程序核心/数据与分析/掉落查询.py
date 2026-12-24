"""地图掉落目录。物品偏好独立于只读资源数据库。"""
from 配置与维护 import 目录布局 as _layout
import sqlite3
from contextlib import closing
from pathlib import Path
import json

DB = _layout.locate(Path("astra_drops.sqlite"))
PREF = _layout.locate(Path("地图拾取.json"))
revision = 0


def rows(mid):
    with closing(sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True)) as c:
        return c.execute("""SELECT item,name,kind,png FROM drops LEFT JOIN icons USING(hash)
            WHERE mid=? AND kind IN ('卷轴','装备') ORDER BY kind,item""",(int(mid),)).fetchall()


def preferences():
    return json.loads(PREF.read_text(encoding="utf8")) if PREF.exists() else {}


def selected(mid):
    data = preferences()
    ids = data.get(str(mid),[])
    items = rows(mid)
    icons = {}
    for i,name,kind,png in items:
        if png and (kind=="卷轴" or i in ids):
            icons[png] = "卷轴（模板）" if kind=="卷轴" else name
    # 图鉴包含缺失编号时，用客户端已知的三种普通卷轴外观兜底。
    if any(kind=="卷轴" and not png for _,_,kind,png in items):
        with closing(sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True)) as c:
            for png, in c.execute("SELECT png FROM icons WHERE hash IN (SELECT hash FROM items WHERE kind='卷轴')"):
                icons[png]="卷轴（模板）"
    return str(mid) in data, icons


def choose(root,mid):
    import tkinter as tk
    from tkinter import ttk,messagebox
    global revision
    items = rows(mid)
    if not items:
        messagebox.showinfo("地图掉落","这张图暂无卷轴或装备资料，继续沿用 YOLO。",parent=root)
        return
    w=tk.Toplevel(root)
    w.title(f"地图拾取 · {mid}")
    w.geometry("600x570")
    w.transient(root)
    chosen=set(preferences().get(str(mid),[]))
    chosen.intersection_update(i for i,_,k,p in items if p and k=="装备")
    ttk.Label(w,text="卷轴默认全选，共用外观只匹配一次。点击装备切换选择。").pack(pady=8)
    ttk.Label(w,text="保存后仅拾取卷轴和勾选装备，无法区分品种的 YOLO 高价值框将跳过。").pack()
    query=tk.StringVar()
    ttk.Entry(w,textvariable=query).pack(fill="x",padx=12,pady=8)
    bar=ttk.Frame(w)
    bar.pack(side="bottom",fill="x",padx=10,pady=10)
    box=ttk.Frame(w)
    box.pack(fill="both",expand=True,padx=10)
    style=ttk.Style(w)
    style.configure("Drops.Treeview",rowheight=38)
    tree=ttk.Treeview(box,columns=("id","status"),style="Drops.Treeview",selectmode="browse")
    tree.heading("#0",text="物品名称")
    tree.column("#0",width=250)
    for key,label in (("id","物品编号"),("status","匹配状态")):
        tree.heading(key,text=label)
        tree.column(key,width=125)
    sb=ttk.Scrollbar(box,command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    sb.pack(side="right",fill="y")
    tree.pack(fill="both",expand=True)
    images={i:tk.PhotoImage(master=w,data=p) for i,_,_,p in items if p}
    def refresh(*args):
        pos=tree.yview()[0]
        tree.delete(*tree.get_children())
        for i,name,kind,png in items:
            if query.get().strip() not in f"{i} {name} {kind}":continue
            status=("通用外观兜底" if kind=="卷轴" else "缺图标") if not png else "全选 · 共用外观" if kind=="卷轴" else "✓ 已选" if i in chosen else "未选"
            tree.insert("","end",iid=str(i),text=name,image=images.get(i,""),values=(i,status))
        tree.yview_moveto(pos)
    def toggle(e):
        key=tree.identify_row(e.y)
        if key and int(key) in images and key.startswith("1"):
            chosen.symmetric_difference_update({int(key)})
            refresh()
    def save(reset=False):
        global revision
        data=preferences()
        if reset:data.pop(str(mid),None)
        else:data[str(mid)]=sorted(chosen)
        tmp=PREF.with_suffix(".tmp")
        tmp.write_text(json.dumps(data,indent=2),encoding="utf8")
        tmp.replace(PREF)
        revision+=1
        w.destroy()
    tree.bind("<ButtonRelease-1>",toggle)
    query.trace_add("write",refresh)
    refresh()
    ttk.Button(bar,text="恢复 YOLO 混合拾取",command=lambda:save(True)).pack(side="left")
    ttk.Button(bar,text="清空装备",command=lambda:(chosen.clear(),refresh())).pack(side="left")
    ttk.Button(bar,text="保存本图选择",command=save).pack(side="right")
