"""仅恢复用户已打开的远程会话，不发按键、不启动连接。"""
AUTO="自动 · Moonlight"
UU="自动 · UU远程"
OFF="关闭"

def uu_session(row):
    title = "".join(row[3].lower().split())
    return (row[2].lower()=="gameviewer.exe" and bool(title)
            and title not in {"gameviewer","网易uu远程","uu远程","设置","控制中心","登录","文件传输","远程控制","消息中心"})

def first_alert(motion):
    if getattr(motion, "_fronted_lie", None)==motion.lie_count:
        return False
    motion._fronted_lie=motion.lie_count
    return True

def windows():
    import win32gui as gui,win32process,psutil,os
    result=[]
    def visit(hwnd,_):
        try:
            if not gui.IsWindowVisible(hwnd):return True
            title=gui.GetWindowText(hwnd).strip()
            if not title:return True
            pid=win32process.GetWindowThreadProcessId(hwnd)[1]
            if pid==os.getpid():return True
            exe=psutil.Process(pid).name()
            if exe.lower()=="gameviewer.exe":
                cls=gui.GetClassName(hwnd)
                if not cls.endswith("QWindowIcon") or gui.GetWindow(hwnd,4):
                    return True
            result.append((hwnd,pid,exe,title))
        except (OSError,psutil.Error,gui.error):
            pass
        return True
    gui.EnumWindows(visit,None)
    return result

def label(row):
    return f"{row[2]} | {row[3]}"

def choose(mode,rows):
    if not mode or mode==OFF:return None
    if mode==UU:
        hits=[r for r in rows if uu_session(r)]
    elif mode==AUTO:
        hits=[r for r in rows if r[2].lower()=="moonlight.exe" and
              r[3].lower().endswith(" - moonlight") and r[3][:-12].strip()]
    else:
        hits=[r for r in rows if label(r)==mode]
    return hits[0] if len(hits)==1 else None

def bring(mode):
    import win32gui as gui,win32process,win32con
    row=choose(mode,windows())
    if not row and mode==UU:
        return "未找到唯一 UU 会话，请连接 UU 或在进阶设置指定设备窗口，手动接管"
    if not row:return "未找到唯一会话，请连接后重新选择窗口"
    hwnd,pid,exe,title=row
    if win32process.GetWindowThreadProcessId(hwnd)[1]!=pid or gui.GetWindowText(hwnd).strip()!=title:
        return "窗口已变化，请重新选择"
    if gui.IsIconic(hwnd):gui.ShowWindow(hwnd,win32con.SW_RESTORE)
    if gui.GetForegroundWindow()!=hwnd:
        try:gui.SetForegroundWindow(hwnd)
        except gui.error:pass
    if gui.GetForegroundWindow()==hwnd:return f"已前置 {title}"
    gui.FlashWindow(hwnd,True)
    return "Windows 未允许切换，已闪烁目标窗口，请手动切换"

def eligible(kind,remote,motion):
    return kind=="测谎" and bool(remote) and getattr(motion,"lie_active",False)
