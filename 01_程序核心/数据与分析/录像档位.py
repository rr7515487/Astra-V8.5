"""手动录像档位与独立无损编码器。无 UI 或编码库启动副作用。"""
import os
import sys
import json
import shutil
import tempfile
from pathlib import Path

MODES={'light':('轻量录像',10),'raw':('原始录像',10),'sample':('低频无损采样',2)}
CAP=5*1024**3
RESERVE=512*1024**2

def preference():
    from 配置与维护 import 目录布局 as layout
    return Path(layout.locate('astra_ui.json')).resolve().with_name('录像偏好85.json')

def load_mode(path):
    try:
        if path.stat().st_size<=4096:
            value=json.loads(path.read_bytes()).get('mode')
            if value in MODES:return value
    except (OSError,ValueError,AttributeError,TypeError):pass
    return 'raw'

def save_mode(path,mode):
    if mode not in MODES:raise ValueError(mode)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(json.dumps(dict(mode=mode)).encode())
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def menu(event,rec):
    import tkinter as tk
    old=getattr(event.widget,'_record_menu85',None)
    if old is not None:old.destroy()
    m=tk.Menu(event.widget,tearoff=False)
    choice=tk.StringVar(m,value=rec.mode85)
    event.widget._record_menu85=m
    m._choice85=choice
    for key,(name,fps) in MODES.items():
        m.add_radiobutton(label=f'{name}   {fps} FPS',value=key,variable=choice,
                          command=lambda k=key:rec.select85(k),state='disabled' if rec.busy85() else 'normal')
    try:m.tk_popup(event.x_root,event.y_root)
    finally:
        m.grab_release()
    return 'break'

def budget(folder):
    total=0
    with os.scandir(folder) as items:
        for f in items:
            if f.name.lower().endswith(('.avi','.mp4','.avi.g8.json','.avi.patrol.json','.mp4.patrol.json')) and f.is_file():
                try:total+=f.stat().st_size
                except FileNotFoundError:pass
    return min(CAP-total,shutil.disk_usage(folder).free-RESERVE)

class RGBWriter:
    """一个编码线程，无 B 帧。短关键帧间距支持巡逻时间轴随机访问。"""
    def __init__(self,path,fps,size):
        private=Path(__file__).resolve().parents[1]/'.astra-env'/('codec%d%d'%sys.version_info[:2])
        if private.is_dir() and str(private) not in sys.path:sys.path.append(str(private))
        import av
        self.av=av
        self.out=av.open(path,'w',format='avi')
        try:
            s=self.out.add_stream('libx264rgb',rate=fps)
            s.width,s.height=size
            s.pix_fmt='bgr24'
            s.options={'crf':'0','preset':'ultrafast','tune':'zerolatency','threads':'1','g':str(fps)}
            self.stream=s
            self.out.start_encoding()
        except Exception:
            self.out.close()
            raise
    def write(self,img):
        f=self.av.VideoFrame.from_ndarray(img,format='bgr24')
        for pkt in self.stream.encode(f):self.out.mux(pkt)
    def release(self):
        try:
            for pkt in self.stream.encode():self.out.mux(pkt)
        finally:self.out.close()

def writer(path,fps,size,raw,log):
    import cv2
    if raw:
        try:return RGBWriter(path,fps,size),'libx264rgb'
        except Exception as exc:
            log(f'快速编码器不可用，回退 FFV1 · {type(exc).__name__}')
    codec='FFV1' if raw else 'mp4v'
    wr=cv2.VideoWriter(path,cv2.VideoWriter_fourcc(*codec),fps,size)
    if not wr.isOpened():
        wr.release()
        raise OSError(f'无法建立录像文件：{path}')
    return wr,codec
