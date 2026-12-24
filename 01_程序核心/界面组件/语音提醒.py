"""Offline announcements. Playback never waits on the capture or UI thread."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import threading
import time

OPTIONS = {
    "lie": ("测谎提醒", "注意，出现测谎，请立即手动接管。", True),
    "boss": ("首领提醒", "发现首领，艾利杰。", True),
    "lost": ("地图定位丢失", "地图定位丢失，请检查游戏画面。", False),
    "flower": ("接花成功", "接花成功。", False),
}
FOLDER = _layout.locate(Path(__file__).resolve().parent.parent / "voice62")
_lock = threading.Lock()
_last = {}


def key(event):
    return "VOICE62_" + event.upper()


def play(event, fallback, preview=False):
    try:
        import winsound
        path = FOLDER / (event + ".wav")
        with _lock:
            now = time.monotonic()
            if event != "lie" and now - _last.get("lie", -100) < 5:
                return
            if not preview and now - _last.get(event, -100) < 4:
                return
            if not path.is_file():
                raise FileNotFoundError(path)
            winsound.PlaySound(str(path),winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            if not preview:
                _last[event] = now
    except (RuntimeError, ImportError, OSError):
        fallback(2)


def panel(app):
    import tkinter as tk
    from tkinter import ttk
    win=getattr(app,"_voices62",None)
    if win is not None and win.winfo_exists():
        win.deiconify()
        win.lift()
        return
    win=app._voices62=tk.Toplevel(app.root)
    win.title("中文人声提醒")
    body=ttk.Frame(win,padding=16)
    body.pack(fill="both",expand=True)
    ttk.Label(body,text="勾选后使用本地中文语音。试听只播放声音。").grid(row=0,column=0,columnspan=3,sticky="w",pady=6)
    for i,(event,(title,line,_)) in enumerate(OPTIONS.items(),1):
        ttk.Checkbutton(body,text=title,variable=app.vars[key(event)][0]).grid(row=i,column=0,sticky="w",pady=6)
        ttk.Label(body,text=line).grid(row=i,column=1,sticky="w",padx=12)
        ttk.Button(body,text="试听",width=6,command=lambda e=event:play(e,lambda n:app._test_alert(),True)).grid(row=i,column=2)
    ttk.Label(body,text="测谎和首领须开启对应检测。关闭人声后沿用原提示，接花成功保持静音。").grid(row=5,column=0,columnspan=3,sticky="w",pady=8)
    ttk.Button(body,text="保存设置",command=app.save_config).grid(row=6,column=1,sticky="e")
    ttk.Button(body,text="关闭",command=win.destroy).grid(row=6,column=2)
