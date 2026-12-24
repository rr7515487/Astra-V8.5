# -*- coding: utf-8 -*-
"""系统托盘图示（纯 ctypes，不用装套件）。
点一下 / 双击：叫出视觉系大视窗；右键：选单（显示视窗 / 暂停继续 / 停止挂机）。
自己开一个执行绪跑 Windows 讯息回圈；要动 Tk 的东西一律用 root.after 丢回主执行绪。"""
from 配置与维护 import 目录布局 as _layout
import ctypes
import os
import sys
import threading
from ctypes import wintypes

WM_USER = 0x0400
WM_TRAY = WM_USER + 20
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x10
LR_DEFAULTSIZE = 0x40
IDI_APPLICATION = 32512
MF_STRING = 0
MF_SEPARATOR = 0x800
TPM_RIGHTBUTTON = 2
TPM_RETURNCMD = 0x100

ID_SHOW, ID_PAUSE, ID_STOP = 1001, 1002, 1003

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128)]


class Tray:
    def __init__(self, root, on_show, on_pause=None, on_stop=None, tip="视觉系", icon_path="icon.ico"):
        self.root, self.on_show, self.on_pause, self.on_stop = root, on_show, on_pause, on_stop
        self.tip, self.icon_path = tip, icon_path
        self.hwnd = None
        self.ok = False
        if sys.platform != "win32":
            return
        threading.Thread(target=self._run, daemon=True, name="托盘").start()

    def _call(self, fn):
        if fn is None:
            return
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def _menu(self):
        u = ctypes.windll.user32
        m = u.CreatePopupMenu()
        u.AppendMenuW(m, MF_STRING, ID_SHOW, "显示视觉系视窗")
        u.AppendMenuW(m, MF_SEPARATOR, 0, None)
        u.AppendMenuW(m, MF_STRING, ID_PAUSE, "暂停 / 继续（F11）")
        u.AppendMenuW(m, MF_STRING, ID_STOP, "停止挂机（F10）")
        pt = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        u.SetForegroundWindow(self.hwnd)
        cmd = u.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, 0, self.hwnd, None)
        u.PostMessageW(self.hwnd, 0, 0, 0)
        u.DestroyMenu(m)
        if cmd == ID_SHOW:
            self._call(self.on_show)
        elif cmd == ID_PAUSE:
            self._call(self.on_pause)
        elif cmd == ID_STOP:
            self._call(self.on_stop)

    def _proc(self, hwnd, msg, wp, lp):
        u = ctypes.windll.user32
        if msg == WM_TRAY:
            if lp in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._call(self.on_show)
            elif lp == WM_RBUTTONUP:
                self._menu()
            return 0
        if msg == WM_DESTROY:
            u.PostQuitMessage(0)
            return 0
        return u.DefWindowProcW(hwnd, msg, wp, lp)

    def _run(self):
        try:
            u, k, sh = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.shell32
            u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            u.DefWindowProcW.restype = LRESULT
            u.CreateWindowExW.restype = wintypes.HWND
            u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                          wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
            u.LoadImageW.restype = wintypes.HANDLE
            u.LoadIconW.restype = wintypes.HICON
            u.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                         wintypes.HWND, ctypes.c_void_p]
            u.CreatePopupMenu.restype = wintypes.HMENU
            u.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
            u.DestroyMenu.argtypes = [wintypes.HMENU]
            u.SetForegroundWindow.argtypes = [wintypes.HWND]
            u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            k.GetModuleHandleW.restype = wintypes.HMODULE
            hinst = k.GetModuleHandleW(None)
            self._wndproc = WNDPROC(self._proc)                 # 要留着参照，不然会被回收
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = "VisualBotTray"
            u.RegisterClassW(ctypes.byref(wc))
            self.hwnd = u.CreateWindowExW(0, "VisualBotTray", "视觉系托盘", 0, 0, 0, 0, 0, None, None, hinst, None)
            icon = None
            p = self.icon_path
            if p and not os.path.isabs(p):
                base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                for cand in (_layout.locate(os.path.join(base, p)), os.path.abspath(_layout.locate(p))):
                    if os.path.exists(_layout.locate(cand)):
                        p = cand
                        break
            if p and os.path.exists(_layout.locate(p)):
                icon = u.LoadImageW(None, p, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if not icon:
                icon = u.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
            self.nid = NOTIFYICONDATAW()
            self.nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            self.nid.hWnd = self.hwnd
            self.nid.uID = 1
            self.nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            self.nid.uCallbackMessage = WM_TRAY
            self.nid.hIcon = icon
            self.nid.szTip = self.tip[:127]
            self.ok = bool(sh.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self.nid)))
            msg = wintypes.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            self.ok = False

    def set_tip(self, tip):
        if not self.ok:
            return
        try:
            self.nid.szTip = str(tip)[:127]
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self.nid))
        except Exception:
            pass

    def close(self):
        if not self.hwnd:
            return
        try:
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self.nid))
            ctypes.windll.user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass
