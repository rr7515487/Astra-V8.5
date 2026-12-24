# Only called with the isolated Sample used for --offline-smoke.
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
def capture(a):
    import 离线验证.界面布局检查 as offline_layout30,win32gui,win32ui,ctypes,界面组件.界面框架55 as ui55
    from PIL import Image
    root=a.root
    folder=_layout.locate(Path(__file__).parent.parent/'教程')/'V55'
    folder.mkdir(exist_ok=True)
    offline_layout30.noactivate(root)
    root.geometry('1366x768+30+50')
    a.v_plan.set('示例角色 · 第3军营')
    a.prefs={}
    root.update()
    hwnd=win32gui.GetParent(root.winfo_id())
    for name,idx in [(None,0),*zip(a.pages,range(1,11)),('快速开始',11),('共用·按键喝水',12),('共用·基本设定',13),('平台巡逻',14),('共用·进阶',15),('共用·人物定位',16)]:
        if name:
            ui55.goto(a,name,{11:'接花',12:'增益',13:'双机',14:'技能',15:'热键',16:'怪物检测'}.get(idx))
        root.update()
        root.after(520,root.quit);root.mainloop();root.update()
        width,height=root.winfo_width(),root.winfo_height()
        handle=win32gui.GetWindowDC(hwnd)
        dc=win32ui.CreateDCFromHandle(handle);mem=dc.CreateCompatibleDC()
        img=win32ui.CreateBitmap();img.CreateCompatibleBitmap(dc,width,height)
        old=mem.SelectObject(img)
        try:
            assert ctypes.windll.user32.PrintWindow(hwnd,mem.GetSafeHdc(),3)
            shot=Image.frombuffer('RGB',(width,height),img.GetBitmapBits(True),'raw','BGRX',0,1)
            assert len(shot.getcolors(100000) or [])>60
            shot.save(folder/f'{idx}.png')
            print(idx,name)
        finally:
            mem.SelectObject(old);mem.DeleteDC();win32gui.ReleaseDC(hwnd,handle);win32gui.DeleteObject(img.GetHandle())
