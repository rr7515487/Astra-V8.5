"""从本机客户端导出的原尺寸 BGRA 动作帧中做同帧匹配。"""
from 配置与维护 import 目录布局 as _layout
import json,time
import zipfile
from pathlib import Path
import numpy as np
import cv2
from 视觉识别.怪物检测 import MobHit, nms, _load_frames


def read_frames(base,mid,entry):
    if not entry:
        for ext in (".gif",".png"):
            f=base/(mid+ext)
            if f.is_file():
                yield from _load_frames(str(f))
                return
        return
    source=entry["source"]
    if not source.isdecimal():
        raise ValueError("怪物资源编号无效")
    with zipfile.ZipFile(base/"client"/(source+".zip")) as z:
        for key in entry["frames"]:
            img=cv2.imdecode(np.frombuffer(z.read(key+".png"),np.uint8),cv2.IMREAD_UNCHANGED)
            if img is not None and img.ndim==3 and img.shape[2]==4:
                yield img


class Signature:
    def __init__(self,mid,img,face):
        self.mid,self.face=mid,face
        self.h,self.w=img.shape[:2]
        if 190<=img[:,:,3].max()<235:
            # 半透明动作帧按中间亮度估计背景。
            img=img.copy()
            alpha=img[:,:,3:4].astype(np.float32)/255
            img[:,:,:3]=img[:,:,:3]*alpha+110*(1-alpha)
            img[:,:,3]=np.where(img[:,:,3]>=190,255,0)
        g=cv2.cvtColor(img,cv2.COLOR_BGRA2GRAY).astype(np.int16)
        opaque=img[:,:,3]>=235
        y,x=np.where(opaque)
        if len(x)<50:
            raise ValueError("可见像素不足")
        # 分散特征点，避免上半身被伤害数字遮挡后整帧失配。
        contrast=np.abs(g[:,2:]-g[:,:-2])*(opaque[:,2:] & opaque[:,:-2])
        details=contrast.copy()
        self.anchors=[]
        for _ in range(2):
            ay,ax=np.unravel_index(contrast.argmax(),contrast.shape)
            if contrast[ay,ax]<35:
                break
            self.anchors.append((int(ax),int(ay),int(g[ay,ax]),int(g[ay,ax+2])))
            contrast[max(0,ay-self.h//4):ay+self.h//4+1,max(0,ax-self.w//4):ax+self.w//4+1]=0
        if self.anchors and all(y<self.h//2 for _,y,*_ in self.anchors):
            cut=self.h//2
            region=contrast[cut:]
            if region.size and region.max()>=75:
                ay,ax=np.unravel_index(region.argmax(),region.shape)
                ay+=cut
                self.anchors.append((int(ax),int(ay),int(g[ay,ax]),int(g[ay,ax+2])))
        if not self.anchors:
            raise ValueError("缺少特征")
        order=np.random.default_rng(27).permutation(len(y))[:112]
        self.y,self.x=y[order].astype(np.int32),x[order].astype(np.int32)
        self.gray=g[self.y,self.x]
        points=np.where(contrast>max(27,contrast.max()*.7))
        self.checks=[(int(x),int(y),int(g[y,x]),int(g[y,x+2])) for y,x in zip(points[0][:1],points[1][:1])]
        # Verify near each anchor too when every other anchor is behind an overlay.
        self.neighbors={}
        for ax,ay,*_ in self.anchors:
            y0,y1=max(0,ay-10),min(self.h,ay+11)
            x0,x1=max(0,ax-10),min(self.w-2,ax+11)
            nearby=details[y0:y1,x0:x1].copy()
            nearby[max(0,ay-y0-2):ay-y0+3,max(0,ax-x0-2):ax-x0+3]=0
            if nearby.size and nearby.max()>=50:
                py,px=np.unravel_index(nearby.argmax(),nearby.shape)
                py,px=int(py+y0),int(px+x0)
                self.neighbors[(ax,ay)]=[(px,py,int(g[py,px]),int(g[py,px+2]))]
        # 同一模板的灰度容差表只构建一次，避免每帧反复分配差值数组。
        self.filters={}
        values=np.arange(256,dtype=np.int16)
        for ax,ay,_,_ in self.anchors:
            points=self.neighbors.get((ax,ay),[])+self.checks or [t for t in self.anchors if t[:2]!=(ax,ay)][:1]
            self.filters[ax,ay]=[(px,py,np.abs(values-v)<=32,np.abs(values-w)<=32) for px,py,v,w in points]
        self.colors=img[self.y,self.x,:3].astype(np.int16)

    def search(self,frame,lookup):
        H,W=frame.shape[:2]
        for ax,ay,a,b in self.anchors:
            x,y=lookup(a,b)
            if not len(x):
                continue
            # 极端纹理下限制单个特征开销。
            step=max(1,(len(x)+11999)//12000)
            x,y=x[::step]-ax,y[::step]-ay
            ok=(x>=0)&(y>=0)&(x<=W-self.w)&(y<=H-self.h)
            x,y=x[ok],y[ok]
            if len(x)>25:
                # 快速筛去背景边线，两个采样点保留任意一个。
                keep=np.zeros(len(x),bool)
                for px,py,lo,hi in self.filters[ax,ay]:
                    iy,ix=y+py,x+px
                    keep |= lo[lookup.gray[iy,ix]] & hi[lookup.gray[iy,ix+2]]
                if self.checks or len(self.anchors)>1:
                    x,y=x[keep],y[keep]
            for n,threshold in ((12,.50),(len(self.x),.54)):
                if not len(x):
                    break
                pixels=frame[y[:,None]+self.y[:n],x[:,None]+self.x[:n],:3]
                diff=np.abs(pixels-self.colors[:n])
                scores=(diff.sum(axis=2,dtype=np.int16)<=96).mean(axis=1)
                ok=scores>=threshold
                x,y,scores=x[ok],y[ok],scores[ok]
            if len(x):
                # 纹理相关性排除大面积暗色相近的砖墙和聊天区。
                u=self.gray-self.gray.mean()
                v=lookup.gray[y[:,None]+self.y,x[:,None]+self.x].astype(np.float32)
                v-=v.mean(axis=1,keepdims=True)
                corr=(u*v).sum(axis=1)/(np.linalg.norm(u)*np.linalg.norm(v,axis=1)+1e-6)
                strong=(scores>=.72)&(corr>=.67)
                # A partial pose needs close colour matches and spatially separated detail.
                good=(diff[ok].max(axis=2)<=30)
                strict=good.mean(axis=1)
                mask=good.astype(np.float32)
                count=mask.sum(axis=1,keepdims=True).clip(1)
                def center(q):
                    return (q-(q*mask).sum(axis=1,keepdims=True)/count)*mask
                a,b=center(u),center(v)
                local=(a*b).sum(axis=1)/(np.linalg.norm(a,axis=1)*np.linalg.norm(b,axis=1)+1e-6)
                zones=sum((good[:,region].sum(axis=1)>=5).astype(np.int32)
                          for region in ((self.x<self.w/2)&(self.y<self.h/2),
                                         (self.x>=self.w/2)&(self.y<self.h/2),
                                         (self.x<self.w/2)&(self.y>=self.h/2),
                                         (self.x>=self.w/2)&(self.y>=self.h/2)))
                partial=(strict>=.50)&(local>=.94)&(zones>=2)&(np.linalg.norm(a,axis=1)>200)
                scores=np.where(strong,scores,np.where(partial,np.minimum(scores,.71),0))
                for i in scores.argsort()[::-1][:20]:
                    if not scores[i]:continue
                    yield MobHit(self.mid,int(x[i]),int(y[i]),self.w,self.h,float(scores[i]),self.face)


class LocalMobs:
    backend="OpenCV"
    on_gpu=False
    last_player=None
    last_drops=()
    last_t=0.
    infer_ms=0.
    def __init__(self,ids,base="mobs",log=print):
        base=_layout.locate(Path(base))
        index=base/"client"/"index.json"
        bank=json.loads(index.read_bytes()) if index.exists() else {}
        self.patterns=[]
        self.probe_ids=set()
        self.required=True
        self.partial_count=0
        self.pending_partial=False
        self._weak={}
        self.loaded=set()
        from 配置与维护.诊断与恢复 import custom,fingerprint
        seen=set()
        self.duplicates=0
        for mid in sorted(set(map(str,ids))):
            entry=bank.get(mid)
            source=entry["source"] if entry else mid
            def frames():
                for _,img in custom(base,mid):yield img
                if source not in seen:yield from read_frames(base,mid,entry)
            keys=set()
            start=len(self.patterns)
            try:
                for img in frames():
                    key=fingerprint(img)
                    if key in keys:
                        self.duplicates+=1
                        continue
                    keys.add(key)
                    for face,pose in (("left",img),("right",img[:,::-1])):
                        try:
                            self.patterns.append(Signature(mid,pose,face))
                        except ValueError:
                            continue
            except Exception as e:
                log(f"怪物模板 {mid} 读取失败 {e}")
            if len(self.patterns)>start or source in seen:
                self.loaded.add(mid)
                seen.add(source)

    def detect(self,frame,exclude_boxes=(),*,include_known=True):
        self.partial_count=0
        self.pending_partial=False
        now=time.monotonic()
        from functools import lru_cache
        gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        a,b=gray[:,:-2],gray[:,2:]
        floor=min((abs(u-v) for t in self.patterns for _,_,u,v in t.anchors),default=70)
        edges=cv2.findNonZero(cv2.compare(cv2.absdiff(a,b),max(18,floor-48),cv2.CMP_GE))
        if edges is None:
            self._weak.clear()
            return []
        x,y=edges.reshape(-1,2).T
        left,right=a[y,x].astype(np.int16),b[y,x].astype(np.int16)
        @lru_cache(maxsize=12)
        def band(sign,edge):
            sel=(left-right)*sign>=edge
            idx=np.flatnonzero(sel)
            return x[idx],y[idx],left[idx],right[idx]
        @lru_cache(maxsize=512)
        def lookup(v,w):
            xx,yy,l,r=band(1 if v>w else -1,max(18,(abs(v-w)-48)//40*40))
            ok=(l>=v-24)&(l<=v+24)&(r>=w-24)&(r<=w+24)
            idx=np.flatnonzero(ok)
            return xx[idx],yy[idx]
        lookup.gray=gray
        hits=[]
        for pattern in self.patterns:
            if not include_known and pattern.mid in self.probe_ids:continue
            for h in pattern.search(frame,lookup):
                cx,cy=h.center
                if not any(x0<=cx<=x1 and y0<=cy<=y1 for x0,y0,x1,y1 in exclude_boxes):
                    hits.append(h)
        kept=[]
        old=self._weak
        current={}
        for h in nms(hits,.4):
            if not any(abs(k.center[0]-h.center[0])<min(k.w,h.w)*.45 and
                       abs(k.center[1]-h.center[1])<min(k.h,h.h)*.45 for k in kept):
                kept.append(h)
        confirmed=[]
        for h in kept:
            current.setdefault(h.mob_id,[]).append((now,h))
            if h.score<.72:
                self.pending_partial=True
                if not any(0<=now-t<=.30 and abs(h.center[0]-p.center[0])<=min(32,h.w*.5)
                           and abs(h.center[1]-p.center[1])<=min(20,h.h*.4)
                           for t,p in old.get(h.mob_id,())):continue
                self.partial_count+=1
            confirmed.append(h)
        if not include_known:
            for k in self.probe_ids:
                if k in old:current[k]=old[k]
        self._weak=current
        return confirmed
