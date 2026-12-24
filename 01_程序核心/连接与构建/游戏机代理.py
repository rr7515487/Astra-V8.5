"""Astra 可信局域网游戏机代理。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
import ctypes
import os
import random
import socket
import sys
import threading
import time

import cv2

from 连接与构建.通信协议 import DEFAULT_PORT, PROTO_VERSION, recv_msg, send_msg

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else os.path.dirname(__file__)))
os.chdir(APP_DIR)

import 战斗与巡逻.核心运行 as bot                                   # noqa: E402  （借用 Keyboard、权限检查）
from 视觉识别.小地图识别 import Grabber, list_windows, window_title   # noqa: E402

WATCHDOG_SEC = 3.0
TOKEN_FILE = "代理连线码.txt"
OLD_TOKEN_FILE = "agent_token.txt"


def load_token():
    for fn in (TOKEN_FILE, OLD_TOKEN_FILE):          # 旧版的连线码档沿用，连线码不会变
        try:
            t = open(_layout.locate(fn), encoding="utf-8").read().strip()
            if t:
                if fn != TOKEN_FILE:
                    with open(_layout.locate(TOKEN_FILE), "w", encoding="utf-8") as f:
                        f.write(t)
                return t
        except Exception:
            pass
    t = f"{random.randint(0, 999999):06d}"
    with open(_layout.locate(TOKEN_FILE), "w", encoding="utf-8") as f:
        f.write(t)
    return t


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.1.1", 80))           # 不会真的送出封包，只是查出走哪张网卡
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass
    return sorted(ips) or ["127.0.0.1"]


import secrets
from contextlib import nullcontext

class Agent:
    def __init__(self, port=DEFAULT_PORT, log=print):
        self.port = port
        self.token = load_token()
        self.log = log
        self.kb = bot.Keyboard(False)
        self.grabbers = {}
        self.active = None                      # 目前控制中的连线
        self.lock = threading.Lock()
        self.capture_lock = threading.Lock()
        self.video_session = None
        self.video_conn = None
        self.last_msg = time.monotonic()
        self.stats = {"frames": 0, "keys": 0, "client": "", "fps": 0.0}
        self._fps_t, self._fps_n = time.time(), 0
    # ---------------- 动作 ----------------
    def release_all(self, extra=()):
        ok = True
        for k in set(self.kb.down) | set(extra):
            if k not in bot.SCANCODES:
                ok = False
                continue
            if k in self.kb.down:
                if self.kb.release(k) is False:
                    ok = False
        return ok and not self.kb.down

    def grabber(self, keyword, method):
        key = (keyword, method)
        g = self.grabbers.get(key)
        if g is None:
            g = self.grabbers[key] = Grabber(keyword, method)
        return g

    def is_focused(self, keyword):
        if sys.platform != "win32":
            return True
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        fg = u.GetForegroundWindow()
        hwnd = self.grabber(keyword, "auto").resolve()
        if hwnd and fg == hwnd:
            return True
        return bool(keyword) and keyword in window_title(fg)

    def focus(self, keyword):
        if sys.platform != "win32":
            return False
        hwnd = self.grabber(keyword, "auto").resolve()
        if not hwnd:
            return False
        u = ctypes.windll.user32
        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
        # 只请求系统切换前台，不注入额外按键。
        return bool(u.SetForegroundWindow(hwnd))

    # ---------------- 指令 ----------------
    def manual_direction(self,h):
        # Only sample game-side directions, never desktop typing or controller hotkeys.
        if not h.get("takeover"):
            return False
        g=getattr(self,"_active_grabber",None)
        if g is None or sys.platform!="win32":
            return False
        hwnd=g.resolve()
        u=ctypes.windll.user32
        u.GetForegroundWindow.restype=ctypes.c_void_p
        if not hwnd or hwnd!=u.GetForegroundWindow():
            return False
        if not any(k not in self.kb.down and self.kb.hotkey(vk)
                   for k,vk in (("left",37),("up",38),("right",39),("down",40))):
            return False
        if self.kb.down and not self.release_all():
            raise RuntimeError("手动接管时未能松开脚本按键")
        return True

    def handle(self, h, payload):
        cmd = h.get("cmd")
        if cmd == "ping":
            return {"ok": True}, b""
        if cmd == "grab":
            g = self.grabber(h.get("keyword", ""), h.get("method", "auto"))
            previous = getattr(self, "_active_grabber", None)
            if previous is not None and previous is not g:
                previous.close()
            self._active_grabber = g
            start=time.monotonic()
            frame = g.grab()
            captured=time.monotonic()
            if frame is None:
                return {"ok": False, "error": g.used or "截不到游戏画面"}, b""
            early=h.get('_early')
            box=h.get('mini')
            if callable(early) and isinstance(box,list) and len(box)==4 and all(type(i)==int for i in box):
                x,y,w,v=box
                if 0<=x<x+w<=frame.shape[1] and 0<=y<y+v<=frame.shape[0] and w*v<=90000:
                    early(box,frame[y:y+v,x:x+w].tobytes())
            fmt = h.get("fmt", "jpg")
            if fmt == "png":
                ok, buf = cv2.imencode(".png", frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            else:
                # 4:4:4 不做色度抽样：小地图黄点只有几个像素，抽样会把颜色糊掉
                params = [cv2.IMWRITE_JPEG_QUALITY, int(h.get("quality", 90))]
                if hasattr(cv2, "IMWRITE_JPEG_SAMPLING_FACTOR"):
                    params += [cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]
                ok, buf = cv2.imencode(".jpg", frame, params)
            self.stats["frames"] += 1
            self._fps_n += 1
            now = time.time()
            if now - self._fps_t >= 1.0:
                self.stats["fps"] = self._fps_n / (now - self._fps_t)
                self._fps_t, self._fps_n = now, 0
            return {"ok": True, "w": frame.shape[1], "h": frame.shape[0], "used": g.used,
                    "hwnd": int(g.resolve() or 0), "manual": self.manual_direction(h),
                    "grab_ms":round((captured-start)*1000,2),
                    "encode_ms":round((time.monotonic()-captured)*1000,2)}, buf.tobytes()
        if cmd == "ammo_step":
            import 战斗与巡逻.弹药商店 as ammo_shop
            g = getattr(self, "_active_grabber", None)
            if g is None or not g.resolve() or int(g.resolve()) != h.get("hwnd"):
                return {"ok": False, "error": "游戏窗口已变化"}, b""
            ammo_shop.perform(g, self.kb, h["action"], h["point"])
            return {"ok": True}, b""
        if cmd == "key":
            op, key = h.get("op"), h.get("key")
            if key and key not in bot.SCANCODES:
                return {"ok": False, "error": f"不认得的按键 {key}"}, b""
            if op not in ("press", "release", "tap", "release_all","chord"):
                return {"ok": False, "error": "未知输入操作"}, b""
            if op != "release_all" and not key:
                return {"ok": False, "error": "缺少输入参数"}, b""
            if op in ("press","tap","chord") and h.get("takeover") and self.manual_direction(h):
                return {"ok":True,"manual":True,"down":[]}, b""
            if op=="chord":
                direction=h.get('direction')
                hold=h.get('hold')
                if direction not in ('left','right','up','down') or hold not in (.06,.12) or key==direction:
                    return {'ok':False,'error':'组合参数无效'},b''
                ok=False
                try:
                    if self.kb.press(direction):
                        time.sleep(.06 if hold==.12 else .015)
                        if self.manual_direction(h):
                            return {'ok':True,'manual':True},b''
                        ok=self.kb.tap(key,hold)
                finally:
                    if not ok:self.kb.release(direction)
            elif op == "press":
                ok = self.kb.press(key)
            elif op == "release":
                ok = self.kb.release(key)
            elif op == "tap":
                hold = float(h.get("hold", 0.05))
                if not 0 <= hold <= 3:
                    return {"ok": False, "error": "按键时长无效"}, b""
                ok = self.kb.tap(key, hold)
            else:
                ok = self.release_all(h.get("extra") or ())
            if not ok:
                return {"ok": False, "error": "系统未确认输入，请停止并核实状态"}, b""
            self.stats["keys"] += 1
            return {"ok": True, "down": sorted(self.kb.down)}, b""
        if cmd == "focused":
            return {"ok": True, "focused": self.is_focused(h.get("keyword", "")), "manual": self.manual_direction(h)}, b""
        if cmd == "focus":
            return {"ok": True, "result": self.focus(h.get("keyword", ""))}, b""
        if cmd == "windows":
            return {"ok": True, "windows": [[int(hw), t] for hw, t in list_windows()]}, b""
        if cmd == "elevation":
            me, game = bot.elevation_status(self.grabber(h.get("keyword", ""), "auto").resolve())
            return {"ok": True, "me": me, "game": game}, b""
        if cmd == "client_rect":
            g = self.grabber(h.get("keyword", ""), "auto")
            return {"ok": True, "hwnd": int(g.resolve() or 0)}, b""
        return {"ok": False, "error": f"不认得的指令 {cmd}"}, b""

    # ---------------- 连线 ----------------
    def _retire_video(self):
        self.video_session=None
        video,self.video_conn=self.video_conn,None
        if video is not None:
            try:video.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    def _video(self,conn,addr,hello):
        with self.lock:
            if (self.active is None or not self.video_session or
                    hello.get('session')!=self.video_session or addr[0]!=self.active.getpeername()[0]):
                return
            old=self.video_conn
            self.video_conn=conn
            if old is not None:
                try:old.shutdown(socket.SHUT_RDWR)
                except OSError:pass
        send_msg(conn,{'ok':True})
        try:
            while True:
                req,body=recv_msg(conn)
                if body or req.get('cmd')!='grab':return
                with self.capture_lock:
                    if self.video_conn is not conn:return
                    try:
                        # 画面线程不操作键盘，手动接管在控制锁内复核。
                        def early(box,data):
                            send_msg(conn,{'mini':box,'id':req.get('id')},data)
                        rh,rp=self.handle(dict(req,takeover=False,_early=early),b'')
                    except Exception as exc:
                        rh,rp={'ok':False,'error':str(exc)},b''
                with self.lock:
                    if self.video_conn is not conn:return
                    rh['manual']=self.manual_direction(req)
                rh['id']=req.get('id')
                send_msg(conn,rh,rp)
        finally:
            with self.lock:
                if self.video_conn is conn:self.video_conn=None

    def serve_client(self, conn, addr):
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(10)
        try:
            h, _ = recv_msg(conn)
            if h.get("cmd")=="video":
                if str(h.get("token",""))==self.token:self._video(conn,addr,h)
                return
            if h.get("cmd") != "hello" or str(h.get("token", "")) != self.token:
                send_msg(conn, {"ok": False, "error": "连线码错误"})
                self.log(f"✋ 拒绝 {addr[0]}：连线码错误")
                return
            with self.lock:
                if self.active is not None:
                    self.log("↪ 新的连线，取代原本的控制端")
                    try:
                        self.active.close()
                    except Exception:
                        pass
                    if not self._release_report85("切换控制端"):
                        raise RuntimeError("旧连接松键未确认，请重试")
                self._retire_video()
                self.active = conn
                self.video_session=session=secrets.token_hex(24)
            me, _ = bot.elevation_status(None)
            send_msg(conn, {"ok": True, "version": PROTO_VERSION, "host": socket.gethostname(), "admin": me, "ammo_shop": 6, "takeover": 1, "video_session":session,"chord":1})
            self.stats["client"] = addr[0]
            self.log(f"✅ {addr[0]} 已连线，开始受控")
            conn.settimeout(WATCHDOG_SEC + 2)
            while True:
                h, payload = recv_msg(conn)
                if self.active is not conn: break
                self.last_msg = time.monotonic()
                try:
                    cmd=h.get("cmd")
                    gate=self.capture_lock if cmd in ("grab","ammo_step") else self.lock if cmd=="key" else nullcontext()
                    with gate:
                        if self.active is not conn:break
                        rh, rp = self.handle(h, payload)
                except Exception as e:
                    rh, rp = {"ok": False, "error": str(e)}, b""
                rh["id"] = h.get("id")
                send_msg(conn, rh, rp)
        except Exception as e:
            if self.active is conn:
                self.log(f"⛔ {addr[0]} 断线（{e}）")
        finally:
            with self.lock:
                if self.active is conn:
                    self.active = None
                    self._retire_video()
                    self._release_report85("断线")
                    grabber = getattr(self, "_active_grabber", None)
                    if grabber is not None:
                        with self.capture_lock:
                            grabber.close()
                            self._active_grabber = None
                    self.stats["client"] = ""
            try:
                conn.close()
            except Exception:
                pass

    def _release_report85(self,why):
        try:
            ok=self.release_all()
        except Exception as exc:
            self.log(f"{why} · 松键失败 {exc}")
            return False
        self.log(f"{why} · "+("已确认松键" if ok else "松键未确认，请检查按键状态"))
        return ok

    def expire85(self,now):
        if self.kb.down and now-self.last_msg>=WATCHDOG_SEC:
            with self.lock:
                if self.kb.down and now-self.last_msg>=WATCHDOG_SEC:
                    self._release_report85("控制超时")

    def watchdog(self):
        while True:
            time.sleep(.25)
            self.expire85(time.monotonic())

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", self.port))
        srv.listen(2)
        threading.Thread(target=self.watchdog, daemon=True).start()
        self.log(f"代理已启动，连接埠 {self.port}")
        while True:
            conn, addr = srv.accept()
            from 连接与构建.远程连接 import validate_lan
            try:
                validate_lan(addr[0], self.port, self.token)
            except ValueError:
                conn.close()
                continue
            threading.Thread(target=self.serve_client, args=(conn, addr), daemon=True).start()


# ---------------- 小视窗 ----------------
def run_gui():
    import tkinter as tk
    root = tk.Tk()
    root.title(f"视觉系 Astra代理 {ASTRA_VERSION} 双通道（游戏机）")
    root.geometry("460x360")
    root.configure(bg="#11151c")
    try:
        root.iconbitmap(_layout.locate(os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "icon.ico")))
    except Exception:
        pass
    logs = []

    def log(m):
        logs.append(time.strftime("%H:%M:%S ") + m)
        del logs[:-12]

    agent = Agent(log=log)
    threading.Thread(target=agent.run, daemon=True).start()
    me, _ = bot.elevation_status(None)

    fg, mut, acc = "#e6e9ef", "#8b93a3", "#5aa9ff"
    tk.Label(root, text="在笔记本的视觉系『基本设定 → 远端游戏机』填入：", bg="#11151c", fg=mut).pack(anchor="w", padx=14, pady=(12, 2))
    tk.Label(root, text="IP：" + "  /  ".join(local_ips()), bg="#11151c", fg=acc, font=("Consolas", 14, "bold")).pack(anchor="w", padx=14)
    tk.Label(root, text=f"连接埠：{agent.port}　　连线码：{agent.token}", bg="#11151c", fg=acc,
             font=("Consolas", 14, "bold")).pack(anchor="w", padx=14, pady=(2, 6))
    if not me:
        tk.Label(root, text="⚠ 没有用系统管理员执行：游戏是管理员权限的话按键会被挡",
                 bg="#11151c", fg="#ffb454").pack(anchor="w", padx=14)
    st = tk.Label(root, text="", bg="#11151c", fg=fg, justify="left", font=("Consolas", 10))
    st.pack(anchor="w", padx=14, pady=6)
    lg = tk.Label(root, text="", bg="#11151c", fg=mut, justify="left", font=("Consolas", 9))
    lg.pack(anchor="w", padx=14)

    def tick():
        s = agent.stats
        st.config(text=f"控制端：{s['client'] or '（尚未连线）'}\n"
                       f"画面：{s['fps']:.1f} 张/秒　总共 {s['frames']}\n"
                       f"按键指令：{s['keys']}　目前按住：{', '.join(sorted(agent.kb.down)) or '无'}")
        lg.config(text="\n".join(logs))
        root.after(300, tick)
    tick()
    root.mainloop()


if __name__ == "__main__":
    if "--console" in sys.argv:
        Agent().run()
    else:
        run_gui()
