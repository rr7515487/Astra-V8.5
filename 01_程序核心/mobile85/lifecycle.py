"""Desktop-owned, read-only Mobile service. No Tk calls from the worker."""
import json
import subprocess
import os
from pathlib import Path
import sys
import tempfile
import threading
import time


def folder():
    return Path(os.environ["LOCALAPPDATA"]) / "AstraMobile85"


def enabled():
    try:
        return (folder() / "readonly.pref").read_bytes() == b"enabled-v1"
    except (OSError, KeyError):
        return False


def save(value):
    directory = folder()
    directory.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
        path = Path(stream.name)
        stream.write(b"enabled-v1" if value else b"disabled-v1")
    try:
        path.replace(directory / "readonly.pref")
    finally:
        path.unlink(missing_ok=True)


def private_host():
    from mobile85.pair import address
    host = address()
    raw = subprocess.check_output(["tailscale", "status", "--json"], timeout=2,
        stderr=subprocess.DEVNULL, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    state = json.loads(raw)
    if (state.get("BackendState") != "Running" or not state["Self"].get("Online")
            or not state["CurrentTailnet"].get("MagicDNSEnabled")
            or state["Self"]["DNSName"].rstrip(".") + ":8443" != host):
        raise ValueError("私网离线或主机不匹配")
    return host


class Owner:
    def __init__(self, legacy=False, port=18785):
        self.legacy = legacy
        self.port = port
        self.bridge = None
        self.stop = threading.Event()
        self.clean = True
        self.state = "正在检查私网"
        self.worker = threading.Thread(target=self.run, name="Astra只读管理", daemon=True)
        self.worker.start()

    def report(self, state):
        self.state = state
        try:
            directory = folder()
            directory.mkdir(exist_ok=True, parents=True)
            (directory / "readonly-status.txt").write_text(
                time.strftime("%Y-%m-%d %H:%M:%S ") + str(os.getpid()) + " " + state, "utf8")
        except (OSError, KeyError):
            pass

    def run(self):
        bridge = None
        try:
            if getattr(sys, "frozen", False):
                self.report("打包环境缺少独立网关，保持关闭")
                return
            try:
                host = private_host()
            except Exception:
                host = None
                if not self.legacy:
                    self.report("私网 HTTPS 配置未通过，保持关闭")
                    return
            if self.stop.is_set():
                return
            from mobile85.bridge import Bridge
            bridge = Bridge(self.port, quiet=not self.legacy)
            ready = bridge.signal.with_suffix(".ready")
            deadline = time.monotonic() + 5
            while not ready.exists():
                if bridge.child.poll() is not None or time.monotonic() >= deadline:
                    self.report("网关未就绪，请检查端口占用或依赖")
                    return
                if self.stop.wait(.05):
                    return
            if host:
                try:
                    from mobile85.bridge import LiveControl
                    bridge.live=LiveControl.restore()
                except Exception:
                    bridge.live=None
            self.bridge = bridge
            self.report("手机网关就绪 · " + ("HTTPS 配置通过" if host else "旧入口，私网未确认"))
            while not self.stop.wait(.2):
                if bridge.stop.is_set() or bridge.child.poll() is not None:
                    self.report("网关异常断开，桌面继续运行")
                    return
        except Exception:
            self.report("只读服务启动或检查失败")
        finally:
            self.bridge = None
            if bridge is not None:
                try:
                    self.clean = bridge.close()
                except Exception:
                    self.clean = False
                if not self.clean:
                    self.report("网关退出异常")
                elif self.stop.is_set():
                    self.report("只读服务已关闭")

    def tick(self, ui):
        current = self.bridge
        if current is not None and not self.stop.is_set():
            current.tick(ui)

    def close(self):
        self.stop.set()
        self.worker.join(7)
        return not self.worker.is_alive() and self.clean


def attach(app, legacy=False):
    current = vars(app).get("_mobile85")
    if current is None and (legacy or enabled()):
        current = app._mobile85 = Owner(legacy)
    return current
