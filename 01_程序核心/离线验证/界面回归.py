"""Render only the offline settings widgets with neutral sample configuration."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import ctypes,sys,time
from unittest.mock import patch,Mock
import tkinter as tk
from PIL import Image
import 配置与维护.配置存储 as astra_store
with patch.object(astra_store,"read",return_value={}):
    import 主窗口与设置.主窗口 as app,战斗与巡逻.核心运行 as bot
from 配置与维护.诊断与恢复 import diag

class Preview(app.App):
    def _load_config(self):
        self._apply_loaded({"PROFILE":"示例角色","RUN_MODE":"本机","MAP_JSON":"地图数据/101030112.json","REMOTE_HOST":"","NAMETAG_PATH":"","YOLO_MODEL":"","PLAYER_BY_YOLO":False})
    def nothing(self,*a,**k):pass
    init_panel=refresh_windows=start_preview=_start_hotkeys=_tick=_reload_templates=_run_mode_changed=save_config=nothing

def shot(win,path):
    u=ctypes.windll.user32;g=ctypes.windll.gdi32
    hwnd=u.GetParent(win.winfo_id())
    width,height=win.winfo_width(),win.winfo_height()
    dc=u.GetDC(hwnd); mem=g.CreateCompatibleDC(dc); bmp=g.CreateCompatibleBitmap(dc,width,height)
    old=g.SelectObject(mem,bmp)
    try:
        if not u.PrintWindow(hwnd,mem,3):raise RuntimeError("PrintWindow")
        bits=ctypes.create_string_buffer(width*height*4)
        head=(ctypes.c_int*10)(40,width,-height,1+(32<<16),0,0,0,0,0,0)
        if not g.GetDIBits(mem,bmp,0,height,bits,ctypes.byref(head),0):raise RuntimeError("GetDIBits")
        image=Image.frombytes("RGB",(width,height),bits.raw,"raw","BGRX")
        assert image.getextrema()[0][1]>100
        image.save(path)
    finally:
        g.SelectObject(mem,old);g.DeleteObject(bmp);g.DeleteDC(mem);u.ReleaseDC(hwnd,dc)

def main():
    root=tk.Tk();root.withdraw()
    root.attributes("-alpha",0.0)
    root.report_callback_exception=lambda *ex:errors.append(ex)
    errors=[]
    dest=_layout.locate(Path("教程"));dest.mkdir(exist_ok=True)
    smoke_only="--no-images" in sys.argv
    with patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch("socket.socket.connect",side_effect=AssertionError("offline")),patch.object(bot.Keyboard,"_send",side_effect=AssertionError("offline")),patch("配置与维护.数据补写.retry",return_value=0):
        a=Preview(root)
        root.geometry("1400x840+0+0")
        user=ctypes.windll.user32
        outer=user.GetParent(root.winfo_id())
        user.SetWindowLongW(outer,-20,user.GetWindowLongW(outer,-20)|0x08000000)
        root.deiconify()
        root.update()
        print(list(a.pages),flush=True)
        for _ in range(22):root.update();time.sleep(.02)
        for i,name in enumerate(a.pages):
            a.show_page(name);root.update()
            if not smoke_only:shot(root,dest/f"page{i}.png")
            if not smoke_only and name=="共用·人物定位":
                a.page_canvas.yview_moveto(1);root.update();shot(root,dest/"tools.png")
        for _ in range(3):
            samples=[]
            for name in a.pages:
                start=time.perf_counter();a.show_page(name);root.update();assert a.page_inner.winfo_height()==a.pages[name].winfo_reqheight();samples.append(round((time.perf_counter()-start)*1000,1))
            print("repeat",samples)
        a.show_home();root.update()
        for name in a.pages:
            a.show_page(name);root.update();a.show_home();root.update()
            assert not a.pages[name].winfo_manager()
        print(diag.report())
        print('errors',errors[:2])
        root.destroy()
        assert not errors
if __name__=="__main__":main()
