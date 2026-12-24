"""
笔记本端：连到台式机上的『视觉系 Astra代理』，提供和本机一样介面的截图器 / 键盘。
bot.REMOTE_HOST 有填就用远端；空白就完全照旧用本机。
"""
import socket
from 配置与维护 import 运行状态 as _life
import threading
import time

import cv2
import numpy as np

from 连接与构建.通信协议 import DEFAULT_PORT, recv_msg, send_msg


class RemoteError(Exception):
    pass


def validate_lan(host, port, token):
    from ipaddress import IPv4Address, IPv4Network
    addr = IPv4Address(str(host).strip())
    if not any(addr in IPv4Network(net) for net in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12","127.0.0.0/8")):
        raise ValueError("只允许局域网地址")
    if not 1 <= int(port) <= 65535 or not str(token or "").strip():
        raise ValueError("请填写端口和连线码")


# A standalone client without a Tk loop retains the legacy network watchdog.
_ui_tick85=None

def ui_alive85(now,stamp):
    return stamp is None or 0<=now-stamp<3.

class RemoteLink:
    def __init__(self, host, port=DEFAULT_PORT, token="", log=print):
        validate_lan(host,port,token)
        self.host, self.port, self.token = host, int(port or DEFAULT_PORT), str(token or "")
        self.log = log
        self.sock = None
        self.lock = threading.Lock()
        self._video_lock=threading.Lock()
        self._video_sock=self._pending=self._video_token=None
        self._legacy_until=self._video_id=0
        self.key_wait_ms=0
        self._manual_seen = 0
        self._id = 0
        self._last_io = 0.0
        self._last_fail_log = -31.0
        self.info = {}
        self.rtt_ms = 0.0
        self._alive = True
        self._cancel = threading.Event()
        self._channel_gate = threading.Lock()
        self._connecting = set()
        self._ui_alive85=lambda:ui_alive85(time.monotonic(),_ui_tick85)
        self._heartbeat = _life.launch85(threading.Thread(target=self._keepalive,
                                                          name='Astra远程保活',daemon=True))

    # ---- 连线 ----
    def _lan_source(self):
        """找本机跟游戏机同网段的 IP。用它当来源位址连线，可以绕过 VPN / Clash TUN 之类的虚拟网卡。"""
        try:
            parts = self.host.split(".")
            if len(parts) != 4 or not all(p.isdigit() for p in parts):
                return None
            ips = {ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
            pre3, pre2 = ".".join(parts[:3]) + ".", ".".join(parts[:2]) + "."
            for pre in (pre3, pre2):
                for ip in sorted(ips):
                    if ip.startswith(pre) and ip != self.host:
                        return ip
        except Exception:
            pass
        return None

    def _dial(self, src, timeout):
        # Publish before connect so retirement can interrupt connect and hello.
        sock = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        try:
            with self._channel_gate:
                if not self._alive:
                    raise RemoteError("连线已关闭")
                self._connecting.add(sock)
            sock.settimeout(timeout)
            if src:
                sock.bind((src,0))
            sock.connect((self.host,self.port))
            if not self._alive:
                raise RemoteError("连线已关闭")
            return sock
        except BaseException:
            with self._channel_gate:
                self._connecting.discard(sock)
            sock.close()
            raise

    def connect(self):
        src = self._lan_source()
        try:
            s = self._dial(src,5)
        except OSError:
            if not src or not self._alive:
                raise
            src = None
            s = self._dial(None,5)
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.settimeout(8)
            send_msg(s, {"cmd": "hello", "token": self.token})
            h, _ = recv_msg(s)
            if not h.get("ok"):
                raise RemoteError(h.get("error", "代理拒绝连线"))
            if not self._alive:
                raise RemoteError("连线已关闭")
            with self._channel_gate:
                if not self._alive:
                    raise RemoteError("连线已关闭")
                self.sock, self.info = s, h
                self._connecting.discard(s)
            self.log("双机 · "+("画面和按键分离可用" if h.get("video_session") else "旧代理，共用连接"))
            if not h.get("takeover"):
                self.log("⚠ 当前代理不支持双机手动接管，请使用与当前主控配套的游戏机代理。")
        except Exception:
            with self._channel_gate:
                self._connecting.discard(s)
                if self.sock is s:
                    self.sock = None
            s.close()
            raise
        self.log(f"🖧 已连上游戏机 {h.get('host', self.host)}（{self.host}:{self.port}"
                 + (f"，走本机 {src}" if src else "") + "）"
                 + ("" if h.get("admin") else "　⚠ 代理不是系统管理员权限"))

    def close(self):
        with self._channel_gate:
            self._alive = False
            self._cancel.set()
            channels = [*self._connecting,self.sock,self._video_sock]
            self._connecting.clear()
            self.sock = self._video_sock = None
        for sock in channels:
            if sock is None:
                continue
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def call(self, cmd, **kw):
        """仅只读查询可在传输失败时重试；输入及切换前台禁止重放。"""
        readonly = cmd in {"ping", "focused", "windows", "grab", "client_rect", "elevation"}
        check=getattr(self,'_ui_alive85',None)
        if check is not None and not check():
            self._stall85()
            raise RemoteError('界面失去响应，已断开控制连接，请检查松键并重新连接')
        queued=time.monotonic()
        with self.lock:
            if cmd=="key":self.key_wait_ms=(time.monotonic()-queued)*1000
            for attempt in range(2):
                if not self._alive:
                    raise RemoteError("连线已关闭")
                try:
                    if self.sock is None:
                        self.connect()
                    self._id += 1
                    t0 = time.monotonic()
                    if cmd in ("grab","focused","key") and getattr(self,"info",{}).get("takeover"):
                        kw["takeover"]=True
                    send_msg(self.sock, {"cmd": cmd, "id": self._id, **kw})
                    h, payload = recv_msg(self.sock)
                    if not self._alive:
                        raise RemoteError("连线已关闭")
                    if 'id' in h and h['id']!=self._id:
                        raise ConnectionError('代理回复序号不匹配')
                    self.rtt_ms = 0.8 * self.rtt_ms + 0.2 * (time.monotonic() - t0) * 1000
                    self._last_io = time.monotonic()
                    if not h.get("ok"):
                        raise RemoteError(h.get("error", "代理回报失败"))
                    if h.get("manual"):
                        self._manual_seen+=1
                    return h, payload
                except RemoteError:
                    raise
                except Exception as e:
                    try:
                        if self.sock:
                            self.sock.close()
                    except Exception:
                        pass
                    self.sock = None
                    if not self._alive:
                        raise RemoteError("连线已关闭") from e
                    if not readonly:
                        raise RemoteError("操作结果未知，已停止重试；请核实设备状态") from e
                    if attempt == 1:
                        if time.monotonic() - self._last_fail_log > 30:
                            self._last_fail_log = time.monotonic()
                            self.log(f"⚠ 连不到游戏机 {self.host}:{self.port}（{e}）"
                                     "——游戏在这台电脑的话，把首页画面上方的『运行』改成『本机』")
                        raise RemoteError(str(e))

    def _reset_video(self):
        v=self._video_sock
        self._video_sock=None
        self._pending=None
        if v:
            try:v.close()
            except OSError:pass

    def frame(self,request,pipeline=False,early=None):
        if self.sock is None:self.call('ping')
        control=self.sock
        session=self.info.get('video_session')
        if not session or time.monotonic()<self._legacy_until:
            return self.call('grab',**request)
        with self._video_lock:
            try:
                if not self._alive:raise RemoteError('连线已关闭')
                def current():
                    return self._alive and self.sock is control and self.info.get('video_session')==session
                if self._video_token!=(control,session) or (self._pending and
                        (not pipeline or self._pending[0]!=request or time.monotonic()-self._pending[1]>.14)):
                    self._reset_video()
                if self._video_sock is None:
                    v=self._dial(control.getsockname()[0],2)
                    with self._channel_gate:
                        self._connecting.discard(v)
                        if not self._alive:
                            v.close()
                            raise RemoteError('连线已关闭')
                        self._video_sock=v
                    v.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                    send_msg(v,dict(cmd='video',session=session,token=self.token))
                    if not recv_msg(v)[0].get('ok'):raise ConnectionError('画面连接未确认')
                    self._video_token=(control,session)
                if not current():raise ConnectionError('画面会话已变更')
                v=self._video_sock
                def submit():
                    self._video_id+=1
                    self._pending=(dict(request),time.monotonic(),self._video_id)
                    send_msg(v,dict(request,cmd='grab',id=self._video_id,takeover=True))
                if not self._pending:submit()
                _,start,serial=self._pending
                self._pending=None
                h,data=recv_msg(v)
                if 'mini' in h and h.get('id')==serial:
                    # Don't deliver the previous session's minimap while the
                    # control channel reconnects, or a crop already past deadline.
                    if early and current() and 0<=time.monotonic()-start<=.22 and h['mini']==request.get('mini'):
                        early(h['mini'],data)
                    h,data=recv_msg(v)
                if h.get('id')!=serial or not current():
                    raise ConnectionError('画面会话已变更')
                if h.get('manual'):self._manual_seen+=1
                if not h.get('ok'):raise RemoteError(h.get('error','抓图失败'))
                h['_start']=start
                if getattr(self,'_recovering_video',False):
                    self._recovering_video=False
                    self.log("双机 · 独立画面通道已恢复")
                if pipeline and not h.get('manual'):submit()
                return h,data
            except RemoteError:raise
            except (OSError,ValueError,AttributeError,RuntimeError) as exc:
                self._reset_video()
                if not self._alive:raise RemoteError('连线已关闭') from exc
                self._recovering_video=True
                self._legacy_until=time.monotonic()+5
                self.log('画面通道中断，暂用原连接，5 秒后重试')
        h,data=self.call('grab',**request)
        h['_fallback']=True
        return h,data

    def _stall85(self):
        stop=getattr(self,'_stop85',None)
        if stop is not None:stop.set()
        self.close()

    def _keepalive(self):
        """没在传东西时每秒 ping 一次：代理 3 秒没收到讯息会自动放开按键。"""
        while not self._cancel.wait(1.0) and self._alive:
            if not ui_alive85(time.monotonic(),_ui_tick85):
                # Cancel sockets without waiting on the command lock. Disconnect
                # causes both legacy and new agents to release all held keys.
                self._stall85()
                return
            if self.sock is not None and time.monotonic() - self._last_io > 1.0:
                try:
                    self.call("ping")
                except Exception:
                    pass

    # ---- 便利函式 ----
    def windows(self):
        h, _ = self.call("windows")
        return [(hw, t) for hw, t in h.get("windows", [])]

    def focused(self, keyword):
        h, _ = self.call("focused", keyword=keyword)
        return bool(h.get("focused"))

    def focus(self, keyword):
        h, _ = self.call("focus", keyword=keyword)
        return bool(h.get("result"))

    def elevation(self, keyword):
        h, _ = self.call("elevation", keyword=keyword)
        return h.get("me"), h.get("game")


class RemoteGrabber:
    """和 step1_minimap.Grabber 一样的用法：.title .method .used .resolve() .grab()"""

    def __init__(self, link: RemoteLink, title: str, method: str = "auto", fmt="jpg", quality=None):
        self.link, self.title, self.method = link, title, method
        if quality is None:
            import 战斗与巡逻.核心运行 as bot
            quality = getattr(bot, "REMOTE_JPEG_QUALITY", 97)
        self.fmt, self.quality = fmt, int(quality)
        self.used = ""
        self.hwnd = None
        self.pipeline=False
        self.mini=None
        self.early=None
        self._report_at=time.monotonic()
        self._samples=[]
        self._drops=0
        self.frame_time=None

    def resolve(self):
        try:
            h, _ = self.link.call("client_rect", keyword=self.title)
            self.hwnd = h.get("hwnd") or None
        except Exception:
            self.hwnd = None
        return self.hwnd

    def grab(self):
        delivered=False
        def mini(box,data):
            nonlocal delivered
            if self.early:
                self.early(box,data)
                delivered=box is not None
        def discard():
            self.frame_time=None
            if delivered and self.early:self.early(None,None)
        try:
            self.frame_time=None
            req=dict(keyword=self.title,method=self.method,fmt=self.fmt,quality=self.quality)
            if self.mini:req['mini']=list(map(int,self.mini))
            requested=time.monotonic()
            h,payload=self.link.frame(req,self.pipeline,mini if self.early else None)
            received=time.monotonic()
            if h.get("_fallback") and delivered:discard()
            if not payload:
                raise RemoteError("空画面")
            img = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise RemoteError("画面解码失败")
            if "_start" not in h:
                self.frame_time=requested
                if self.pipeline and time.monotonic()-requested > .22:
                    self.used="原通道画面已过期，等待新帧"
                    discard()
                    return None
        except Exception as e:
            discard()
            self.used = f"远端抓图失败：{e}"
            now = time.monotonic()
            if now - getattr(self, "_err_t", -11.0) > 10:          # 同样的错误 10 秒最多记一次
                self._err_t = now
                try:
                    self.link.log(f"⚠ 远端截图失败：{e}")
                except Exception:
                    pass
            return None
        self.hwnd = h.get("hwnd") or self.hwnd
        # 不读取或保存旧版代理附带的实体按键信息。
        self.used = f"远端·{h.get('used', '')} {self.link.rtt_ms:.0f}ms"
        if '_start' in h:
            now=time.monotonic()
            duration=(received-h['_start'])*1000
            grab=h.get('grab_ms',0)
            enc=h.get('encode_ms',0)
            self.frame_time=h['_start']  # 保守按请求发出时刻计龄，包含抓图卡顿。
            self.used=f"双通道·{h.get('used','')} {duration:.0f}ms"
            self._samples.append((grab,enc,max(0,duration-grab-enc),(now-received)*1000))
            stale=self.pipeline and now-self.frame_time>.22
            if stale:self._drops+=1
            if now-self._report_at>=10:
                a,b,c,d=np.mean(self._samples,axis=0)
                key=getattr(self.link,'key_latency_ms',None)
                reply=f"{key:.1f}ms" if key is not None else '未采样'
                self.link.log(f"双通道 · 采集{a:.1f} 编码含局部传输{b:.1f} 传输与排队估算{c:.1f} 解码{d:.1f} ms · 最近按键排队{self.link.key_wait_ms:.1f}ms 回应{reply} · 过期{self._drops}/{len(self._samples)}")
                self._report_at=now
                self._samples.clear()
                self._drops=0
            if stale:
                discard()
                return None
        return img


from 战斗与巡逻.控制入口 import serialized
class RemoteKeyboard:
    """和 bot.Keyboard 一样的用法：press / release / tap / release_all / down / dry / hotkey"""

    def __init__(self, link: RemoteLink, dry_run=False, jump_key="alt", *, trace=None, stop_event=None):
        self._stop_event = stop_event
        if isinstance(link,RemoteLink) and not dry_run:link._stop85=stop_event
        self._input_lock85=threading.RLock()
        self.link, self.dry, self.jump_key = link, dry_run, jump_key
        self._consumed=getattr(link,"_manual_seen",0)
        self.trace = trace
        self.down = set()
        self.user32 = None

    def manual_direction(self):
        n=getattr(self.link,"_manual_seen",0)
        if n==self._consumed:return False
        self._consumed=n
        return True


    @serialized
    def _key(self, op, key=None, *, trace_success=True, **kw):
        if self._stop_event is not None and self._stop_event.is_set() and op in ("press", "tap","chord"):
            return False
        action = {"press": "按下", "release": "松开", "tap": "点按", "release_all": "全松键","chord":"组合"}[op]
        if key:
            action += f" {key}"
        if "hold" in kw:
            action += f" {kw['hold'] * 1000:.0f}ms"
        if self.dry:
            if self.trace and trace_success:
                self.trace(f"双机 {action} · 模拟")
            return
        started = time.monotonic()
        if self.trace and trace_success:
            self.trace(f"双机 {action} · 发送")
        try:
            reply=self.link.call("key", op=op, key=key, **kw)
            if isinstance(reply,tuple) and reply[0].get("manual"):
                self.down.clear()
                return False
        except Exception as exc:
            if self.trace:
                self.trace(f"双机 {action} · 失败 {type(exc).__name__}: {exc}")
            if self._stop_event is not None:
                self._stop_event.set()
            self.link.key_latency_ms = None
            return False
        else:
            self.link.key_latency_ms = max(0,(time.monotonic()-started-kw.get("hold",0)-((.06 if kw.get("hold")==.12 else .015) if op=="chord" else 0))*1000)
            sample=min(150,self.link.key_latency_ms)
            prev=getattr(self.link,"_brake_ms",None)
            self.link._brake_ms=.8*prev+.2*sample if isinstance(prev,(int,float)) else sample
            if self.trace and trace_success:
                self.trace(f"双机 {action} · 代理已回覆 {(time.monotonic() - started) * 1000:.0f}ms")

    @serialized
    def press(self, key):
        if self._stop_event is not None and self._stop_event.is_set():return False
        if key and key not in self.down:
            if self._key("press", key) is not False:
                self.down.add(key)
                return True
            return False
        return bool(key)

    @serialized
    def release(self, key):
        if key and key in self.down:
            if self._key("release", key) is not False:
                self.down.discard(key)
                return True
            return False
        return bool(key)

    @serialized
    def tap(self, key, hold=0.05):
        if not key:
            return
        # 在游戏机那边按＋放，按住时间才准（不受网路影响）；代理按完才回覆，所以这里不用再等
        return self._key("tap", key, hold=hold) is not False

    @serialized
    def force_up(self, key):
        """不管记录，直接送一次放开（防止放开的指令没送到 → 卡键）。"""
        if self._key("release", key, trace_success=key in self.down) is False:
            return False
        self.down.discard(key)
        return True

    @serialized
    def release_all(self):
        had_keys = bool(self.down)
        if self._key("release_all", trace_success=had_keys, extra=[self.jump_key] if self.jump_key else []) is not False:
            self.down.clear()
            return True
        return False

    @serialized
    def _send(self, key, up):
        self._key("release" if up else "press", key)

    def hotkey(self, vk):
        """热键还是看笔记本这边的键盘。"""
        try:
            import ctypes
            import sys
            return sys.platform == "win32" and bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False


_link = None
_link_lock = threading.Lock()


def _retire_link(link):
    if link is not None:
        link._alive = False
        _life.launch85(threading.Thread(target=link.close, name='Astra远程断开', daemon=True))


def disconnect(*,expected=None):
    """摘除共享连接，后台收尾，避免等待正在执行的远端请求。"""
    global _link
    with _link_lock:
        if expected is not None and _link is not expected:
            return
        previous, _link = _link, None
    _retire_link(previous)


def get_link(host, port, token, log=print):
    """同一组设定共用一条连线。"""
    global _link
    key = host, int(port or DEFAULT_PORT), str(token)
    with _link_lock:
        previous = _link
        if previous is not None and previous._alive and (previous.host, previous.port, previous.token) == key:
            return previous
        link = _link = RemoteLink(*key, log=log)
    _retire_link(previous)
    return link
