# -*- coding: utf-8 -*-
"""
测试录影（手动）：按热键（预设 F7）或『⏺ 录制』开始，再按一次停止并存档。
不另外截图：直接录挂机 / 预览本来就在读的游戏画面（双机也一样）。
主窗口右键选择档位，默认 RGB 无损原尺寸无叠字，设置 ASTRA_RECORD_LEGACY=1 恢复旧模式。
旧模式每张画面上方印：时间（到 0.1 秒，和日志对得上）、位置、最新一行日志。
存到『日志\录影_YYYYmmdd_HHMMSS.mp4』（每秒 10 张、宽 960）。
"""
from 配置与维护 import 目录布局 as _layout
import os
import threading
import time

from 数据与分析 import 录像档位 as profiles85
import cv2
import numpy as np

FPS = 10
WIDTH = 960
MAX_MIN = 30          # 最长录几分钟（忘了关也不会塞爆硬碟）


def _font(size):
    try:
        from PIL import ImageFont
        for f in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyh.ttf", "C:/Windows/Fonts/simhei.ttf",
                  "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(_layout.locate(f)):
                return ImageFont.truetype(f, size)
    except Exception:
        pass
    return None


class Recorder:
    def __init__(self, get_frame, get_text, log, folder="日志", *, get_action=None, draw_frame=None, max_minutes=MAX_MIN, raw85=False, journal85=None, remember85=False):
        """get_frame() → (frame BGR, state) 或 None；get_text() → 最新一行日志；log(msg)。"""
        self.get_frame, self.get_text, self.log = get_frame, get_text, log
        self.get_action = get_action
        self.pref85=profiles85.preference() if remember85 else None
        self.mode85=(profiles85.load_mode(self.pref85) if self.pref85 else "raw") if raw85 else "light"
        if os.environ.get("ASTRA_RECORD_LEGACY")=="1":self.mode85="light"
        self.raw85=self.mode85!="light"
        self.fps85=profiles85.MODES[self.mode85][1]
        self._wake85=threading.Event()
        self.journal85=journal85
        self.draw_frame = draw_frame
        self.folder = os.path.abspath(os.fspath(_layout.locate(folder)))
        self.max_minutes = max_minutes
        self.stage85="idle"
        self.on = False
        self.path = None
        self.t0 = 0.0
        self._th = None
        self._font = None
        self._event_lock = threading.Lock()
        self._transfers = []

    def busy85(self):
        return self.on or (self._th is not None and self._th.is_alive())

    def select85(self,mode):
        if self.busy85() or mode not in profiles85.MODES:return False
        if self.pref85:
            try:profiles85.save_mode(self.pref85,mode)
            except OSError as exc:
                self.log(f"无法保存录像偏好 · {exc}")
                return False
        self.mode85=mode
        self.raw85=mode!="light"
        self.fps85=profiles85.MODES[mode][1]
        self.log(f"下次录制使用{profiles85.MODES[mode][0]} · {self.fps85} FPS")
        return True

    def record_transfer(self, stamp, title):
        with self._event_lock:
            if self.on and stamp >= self._started and len(self._transfers)<5000:
                self._transfers.append((stamp,title))

    def toggle(self):
        if self.on:
            self.stop(wait=False)
        else:
            self.start()

    def start(self, *, prefix="录影"):
        if self.on or (self._th is not None and self._th.is_alive()):
            return
        try:
            os.makedirs(self.folder, exist_ok=True)
            self.remaining_bytes=profiles85.budget(self.folder)
        except OSError as exc:
            self.stage85="failed"
            self.log(f"录像目录不可用：{exc}")
            return
        if self.remaining_bytes <= 8*1024**2:
            self.log("⚠ 录像可用空间不足，请检查 5 GiB 配额及磁盘余量")
            return
        stem = time.strftime(f"{prefix}_%Y%m%d_%H%M%S")
        ext=".avi" if self.raw85 else ".mp4"
        self.path = os.path.join(self.folder, stem + ext)
        if os.path.exists(_layout.locate(self.path)):
            self.path = os.path.join(self.folder, f"{stem}_{time.time_ns()}{ext}")
        with self._event_lock:
            self._transfers=[]
            self._wake85.clear()
            self._started=time.monotonic()
            self.on = True
            self.stage85="recording"
        self.t0 = time.time()
        self._th = threading.Thread(target=self._run, daemon=True,name="Astra-recorder")
        hint = "（再按一次停止存档）" if prefix == "录影" else "（结束后自动存档）"
        self.log(f"⏺ 开始{prefix} · {profiles85.MODES[self.mode85][0]} {self.fps85} FPS{hint}：{self.path}")

        try:self._th.start()
        except Exception:
            self.on=False
            self.stage85="failed"
            raise

    def stop(self, *, wait=True):
        if self.on:
            self.on=False
        self._wake85.set()
        th=self._th
        if th is not None and th.is_alive():
            if wait and th is not threading.current_thread():th.join(timeout=3)
            if th.is_alive():
                self.log("正在收尾，等待录像文件关闭")
                return False
        return self.stage85=="saved"

    def elapsed(self):
        return time.time() - self.t0 if self.on else 0.0

    def _overlay(self, img, state):
        h, w = img.shape[:2]
        now = time.time()
        t = time.strftime("%H:%M:%S", time.localtime(now)) + f".{int(now * 10) % 10}"
        pos = ""
        try:
            if state is not None and state.ok:
                where = f"P{state.platform.id}" if state.platform is not None else (
                    f"梯子 L{state.ladder.id}" if getattr(state, "ladder", None) is not None else "空中")
                pos = f"{where} ({int(state.x)},{int(state.y)})"
        except Exception:
            pos = ""
        line1 = f"{t}　{pos}"
        line2 = (self.get_text() or "")[:70]
        action = (self.get_action() or "") if self.get_action is not None else ""
        self._chapter=action if action.startswith("巡逻判断  ") else ""
        strip_height = min(h, 64 if action else 44)
        img[:strip_height] = 0
        if self._font is None:
            self._font = _font(16) or False
        if self._font:
            from PIL import Image, ImageDraw
            strip = Image.new("RGB", (w, strip_height))                  # 只画上面这条字，不转整张图（省 CPU）
            d = ImageDraw.Draw(strip)
            d.text((6, 2), line1, font=self._font, fill=(255, 230, 80))
            if action:
                d.text((6, 22), action, font=self._font, fill=(140, 235, 255))
            d.text((6, 42 if action else 22), line2, font=self._font, fill=(220, 220, 220))
            img[:strip_height] = cv2.cvtColor(np.asarray(strip), cv2.COLOR_RGB2BGR)
        else:
            cv2.putText(img, t, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (80, 230, 255), 1)
        return img

    def _run(self):
        try:
            written=self._record85()
            if not written or not os.path.isfile(_layout.locate(self.path)) or os.path.getsize(_layout.locate(self.path))<=0:
                self.stage85="failed"
                self.log("⚠ 录影未写入有效画面")
                return
            secs=time.time()-self.t0
            mb=os.path.getsize(_layout.locate(self.path))/1048576
            self.stage85="saved"
            self.log(f"⏹ 录影已存：{self.path}（{secs:.0f} 秒，{mb:.1f} MB）")
        except Exception as exc:
            self.stage85="failed"
            self.log(f"⚠ 录影出错，文件可能不完整 · {exc}")
        finally:
            self.on=False

    def _record85(self):
        wr = None
        observations=[]
        chapters=[]
        frame_times=[]
        if self.raw85:
            from 数据与分析.全局诊断 import Timeline
            timeline=Timeline()
        previous=""
        written=0
        self._chapter=""
        size = None
        nxt = time.monotonic()
        try:
            check_disk = 0
            headroom=8*1024**2
            while self.on:
                if time.monotonic() >= check_disk:
                    remaining=profiles85.budget(self.folder)
                    check_disk=time.monotonic()+(.1 if remaining<128*1024**2 else 1.)
                    if remaining<=headroom+written*(2048 if self.raw85 else 1024):
                        self.log("⚠ 录像配额或磁盘余量不足，预留索引空间后停止录影")
                        self.on = False
                        break
                if self.max_minutes is not None and time.monotonic() - self._started > self.max_minutes * 60:
                    self.log(f"⏹ 录影已满 {self.max_minutes} 分钟，自动停止")
                    self.on = False
                    break
                got = self.get_frame()
                sampled=time.monotonic()
                if got is not None and got[0] is not None:
                    frame, state = got
                    fh, fw = frame.shape[:2]
                    if size is None:
                        original85=(fw,fh)
                        size = ((fw+fw%2,fh+fh%2) if self.raw85 else (WIDTH, int(fh * WIDTH / fw) // 2 * 2))
                        headroom=max(headroom,fw*fh*6)
                        if remaining<=headroom:
                            self.log("分辨率所需空间不足")
                            break
                        wr,codec85=profiles85.writer(self.path,self.fps85,size,self.raw85,self.log)
                    if self.raw85:
                        if original85!=(fw,fh):
                            self.log("原始分辨率改变，已结束当前录像")
                            break
                        img=np.ascontiguousarray(frame[:,:,:3])
                        if size!=original85:
                            img=cv2.copyMakeBorder(img,0,fh%2,0,fw%2,cv2.BORDER_CONSTANT)
                        try:journal=self.journal85() if self.journal85 else None
                        except Exception:journal=None
                        import zlib
                        checksum85=zlib.crc32(img)
                        wr.write(img)
                        try:
                            action=self.get_action() if self.get_action else ""
                            self._chapter=action if action and action.startswith("巡逻判断  ") else ""
                        except Exception:self._chapter=""
                        timeline.append(frame,state,journal,sampled)
                        timeline.rows[-1].update(index=len(timeline.rows)-1,crc32=checksum85)
                    else:
                        img = cv2.resize(frame[:, :, :3], size, interpolation=cv2.INTER_AREA)
                        if self.draw_frame is not None:
                            self.draw_frame(img, state, size[0] / fw, size[1] / fh)
                        wr.write(self._overlay(img, state))
                    marker=self._chapter.partition("  |  ")[0]
                    if marker and marker!=previous and len(chapters)<5000:
                        chapters.append((written,self._chapter[:500]))
                    previous=marker
                    if len(observations)<40000 and written%max(1,int(self.fps85/2))==0:
                        obs=(self._chapter.partition("  |  ")[2] or "")[:180]
                        where="定位未确认"
                        if state is not None and getattr(state,"ok",False):
                            where=f"P{getattr(state,'pid',None)} ({getattr(state,'x',None)}, {getattr(state,'y',None)})"
                        observations.append((written,where+" "+obs))
                    frame_times.append(sampled)
                    written+=1
                nxt = max(nxt+1.0/self.fps85,time.monotonic())
                self._wake85.wait(max(0.0, nxt - time.monotonic()))
        finally:
            self.on=False
            self.stage85="finalizing"
            if wr is not None:wr.release()
        if written:
            try:
                with self._event_lock:
                    events=self._transfers[:]
                if events:
                    from 战斗与巡逻.巡逻时间线 import merge
                    chapters=merge(frame_times,chapters,events)
                if self.raw85 or chapters or observations:
                    from pathlib import Path
                    from 配置与维护.运行会话 import atomic
                    atomic(Path(self.path+".patrol.json"),dict(frames=written,chapters=chapters,observations=observations,
                        wall_ms85=[round((self.t0+t-self._started)*1000) for t in frame_times]))
                    if self.raw85:
                        timeline.flush(True)
                        atomic(Path(self.path+".g8.json"),dict(schema=1,codec=codec85,mode=self.mode85,fps=self.fps85,size=original85,
                            integrity="crc32-bgr-padded",frames=written,rows=timeline.rows,sessions=timeline.sessions))
            except Exception as exc:
                if self.raw85:raise
                self.log(f"巡逻索引写入失败 · {exc}")
        return written
