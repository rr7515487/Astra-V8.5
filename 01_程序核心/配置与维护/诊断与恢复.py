"""Local diagnostics and per-plan recovery; no input hooks."""
from 配置与维护 import 目录布局 as _layout
from collections import Counter,deque
from pathlib import Path
import hashlib, threading, time
import cv2,numpy as np

class Diagnostics:
    def __init__(self):
        self.lock=threading.Lock()
        self.totals=Counter()
        self.last={}
        self.slow=deque(maxlen=80)
    def record(self,loc,r):
        ok=r.get("source")=="名牌"
        streak=0 if ok else getattr(loc,"_streak",0)+1
        loc._streak=streak
        r["tag_misses"]=streak
        with self.lock:
            self.totals["检查"]+=1
            self.totals["分块" if ok and r.get("partial") else "完整" if ok else "身体补位" if r["found"] else "丢失"]+=1
            self.totals["最长连续失配"]=max(self.totals["最长连续失配"],streak)
            self.last=dict(r)
    def timing(self,page,ms):
        with self.lock:self.slow.append((page,ms))
    def report(self):
        with self.lock:
            r=self.last
            return ("名牌匹配统计（本次进程，含预览与后台，不含纯 YOLO 帧）\n"+
                    "   ".join(f"{k} {v}" for k,v in self.totals.items())+
                    f"\n最近来源 {r.get('source') or '无'}   名牌 {r.get('tag_score',r.get('score',0)):.2f}   身体 {r.get('body_score',0):.2f}   当前连续失配 {r.get('tag_misses',0)} 次\n"+
                    "\n页面切换耗时（至界面空闲）及主线程延迟\n"+
                    "\n".join(f"{p}   {t:.1f} ms" for p,t in list(self.slow)[-14:][::-1]))
diag=Diagnostics()

def fingerprint(img):
    return (img.shape,min(hashlib.sha256(x.tobytes()).digest() for x in (img,img[:,::-1])))

def custom(base,mid):
    if not str(mid).isdecimal():return
    for p in sorted((_layout.locate(Path(base))/"实机"/str(mid)).glob("*.png")):
        try:
            img=cv2.imdecode(np.fromfile(p,np.uint8),cv2.IMREAD_UNCHANGED)
        except (OSError,cv2.error):
            continue
        if img is not None and img.ndim==3 and img.shape[2]==4:
            yield p,img

def save_pose(frame,mid,base="mobs",mask=None):
    from 视觉识别.本地怪物 import Signature
    if not str(mid).isdecimal() or not all(12<=v<=360 for v in frame.shape[:2]):
        raise ValueError("请选择怪物并框选 12 至 360 像素的局部区域")
    img=cv2.cvtColor(frame,cv2.COLOR_BGR2BGRA)
    if mask is not None:img[:,:,3]=np.where(mask>0,255,0)
    Signature(str(mid),img,"left")
    key=fingerprint(img)
    if any(fingerprint(x)==key for _,x in custom(base,mid)):
        raise ValueError("已有相同或镜像截图")
    folder=_layout.locate(Path(base))/"实机"/str(mid)
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/(str(time.time_ns())+".png")
    with p.open("xb") as f:f.write(cv2.imencode(".png",img)[1].tobytes())
    return p

def audit(ids,base="mobs"):
    import json
    from 视觉识别.本地怪物 import read_frames
    base=_layout.locate(Path(base))
    idx=base/"client"/"index.json"
    index=json.loads(idx.read_bytes()) if idx.exists() else {}
    lines=["本图模板检查 · 仅报告，不删除。相似项需人工核对。"]
    for mid in sorted(ids):
        seen={}; thumbs=[];matches=[]
        poses=[(p.name,x) for p,x in custom(base,mid)]
        try:poses.extend((f"内置{i+1}",x) for i,x in enumerate(read_frames(base,mid,index.get(mid))))
        except Exception as exc:lines.append(str(exc))
        for name,x in poses:
            key=fingerprint(x)
            if key in seen:
                matches.append(f"重复或镜像 {name} ≈ {seen[key]}");continue
            seen[key]=name
            thumb=cv2.resize(x,(32,32),interpolation=cv2.INTER_AREA).astype(np.float32)
            for label,other,shape in thumbs:
                if shape==x.shape and min(np.abs(thumb-other).mean(),np.abs(thumb[:,::-1]-other).mean())<4:
                    matches.append(f"近似 {name} ≈ {label}");break
            thumbs.append((name,thumb,x.shape))
        lines.append(f"{mid}  共 {len(poses)} 帧，去除完全重复后 {len(seen)} 帧")
        lines.extend(matches)
    return "\n".join(lines)

def recovery_steps(text,md,start,target):
    try:
        mid,seq=(text or "").split(":",1)
        ids=[int(x) for x in seq.split(",")]
        if (mid!=str(md.id) or not 2<=len(ids)<=32 or len(set(ids))!=len(ids)
             or ids[-1]!=target or start==target or start not in ids
             or not set(ids)<={p.id for p in md.platforms}):return []
        return ids[ids.index(start)+1:]
    except (ValueError,AttributeError,TypeError):return []
