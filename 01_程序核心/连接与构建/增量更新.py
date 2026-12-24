"""Apply only local Astra core files. No network, no extraction outside the selected install."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import hashlib,json,os,shutil,sys,tempfile,zipfile,time,re
from pathlib import Path
MAIN="视觉系 Astra.exe"
CORE={MAIN,"视觉系 Astra代理.exe","更新日志.txt","使用说明.txt","快速上手.txt"}
def valid(k):
    return k in CORE or bool(re.fullmatch(r"教程/(?:page[0-9]+\.png|tools\.png|使用手册\.html)",k))
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes()) if p.is_file() else None

def create(old,new,out):
    old,new=Path(old),Path(new)
    rows={}
    with zipfile.ZipFile(out,"x",zipfile.ZIP_DEFLATED) as z:
        for p in sorted(new.rglob("*")):
            k=p.relative_to(new).as_posix()
            if not valid(k):continue
            prev=digest(old/k)
            if prev!=digest(p):
                rows[k]=[prev,digest(p)]
                z.write(p,"data/"+k)
        if MAIN not in rows or not rows[MAIN][0]:raise ValueError("缺少适用的旧版主程序")
        z.writestr("patch.json",json.dumps(rows,ensure_ascii=False))
    return rows

def safe(root,k):
    if not valid(k):raise ValueError("不允许更新此文件")
    p=_layout.locate(root/k)
    for x in (p,p.parent):
        if x.is_symlink() or (x.exists() and getattr(x.stat(),"st_file_attributes",0)&1024):raise ValueError("不允许链接")
    if not p.resolve().is_relative_to(root):raise ValueError("路径超限")
    return p

def swap(path,data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def install(folder,pack,undo=False):
    root=Path(folder).resolve(strict=True)
    if not (_layout.locate(root/MAIN)).is_file():raise ValueError("请选择含主程序的文件夹")
    with zipfile.ZipFile(pack) as z:
        if sum(i.file_size for i in z.infolist())>600*1024*1024:raise ValueError("包过大")
        rows=json.loads(z.read("patch.json"))
        if MAIN not in rows:raise ValueError("缺少主程序")
        for k,(before,after) in rows.items():
            p=safe(root,k)
            if digest(p)!=before:raise ValueError(f"版本不符或文件已更改：{k}。请改用完整包。")
            if after is None:
                if not undo or k in (MAIN,"视觉系 Astra代理.exe"):raise ValueError("不能删除程序")
            elif sha(z.read("data/"+k))!=after:raise ValueError("校验失败 "+k)
        backup=root/"更新备份"
        if backup.resolve()!=backup or backup.is_symlink():raise ValueError("备份目录异常")
        backup.mkdir(exist_ok=True)
        rollback=backup/("恢复_"+str(time.time_ns())+".zip")
        with zipfile.ZipFile(rollback,"x",zipfile.ZIP_STORED) as back:
            for k,(before,after) in rows.items():
                if before:back.write(_layout.locate(root/k),"data/"+k)
            back.writestr("patch.json",json.dumps({k:v[::-1] for k,v in rows.items()},ensure_ascii=False))
        done=[]
        try:
            for k,(before,after) in rows.items():
                p=safe(root,k)
                if digest(p)!=before:raise ValueError("文件使用中 "+k)
                swap(p,z.read("data/"+k) if after else None)
                done.append(k)
                if digest(p)!=after:raise ValueError("写入核对失败")
        except Exception:
            with zipfile.ZipFile(rollback) as back:
                for k in reversed(done):swap(safe(root,k),back.read("data/"+k) if rows[k][0] else None)
            raise
    return rollback

if __name__=="__main__":
    import tkinter as tk
    from tkinter import messagebox,filedialog
    w=tk.Tk();w.title("Astra · 本地更新");w.geometry("480x210")
    tk.Label(w,text="先退出主程序和代理，选择安装文件夹。\n仅使用可信来源的补丁，版本不符请用完整包。\n回滚包在安装目录的「更新备份」内。",pady=18).pack()
    def run(undo):
        d=filedialog.askdirectory(title="选择主程序所在文件夹")
        if not d:return
        f=filedialog.askopenfilename(initialdir=str(Path(d)/"更新备份" if undo else Path(sys.executable).parent),filetypes=[("Astra 补丁","*.zip")])
        if not f or not messagebox.askokcancel("确认操作",("回滚" if undo else "更新")+f"到目录 {d}\n使用 {Path(f).name}"):return
        try:
            if undo and Path(f).resolve().parent!=(Path(d)/"更新备份").resolve():raise ValueError("请选择此安装目录的更新备份")
            path=install(d,f,undo)
            messagebox.showinfo("完成",f"已校验，恢复包位于 {path}")
        except Exception as e:messagebox.showerror("未完成",str(e))
    for name,v in [("应用补丁",False),("回滚更新",True)]:tk.Button(w,text=name,width=22,command=lambda b=v:run(b)).pack(pady=3)
    w.mainloop()
