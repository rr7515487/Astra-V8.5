"""原尺寸地面掉落。模板分数是像素相似度。"""
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import time
import cv2
import numpy as np


NAME = "卷轴（模板）"


def _parts(a, mask):
    """九宫格各选一个有色特征点，保留每格的实心像素用于复核。"""
    h,w = mask.shape
    yy,xx = np.nonzero(mask)
    cells = (yy*3//h)*3 + xx*3//w
    colors = a[mask,:3].astype(int)
    saturation = np.ptp(colors,axis=1)
    anchors = []
    for cell in range(9):
        ids = np.flatnonzero((cells==cell) & (saturation>=45))
        if len(ids)<3:
            continue
        i = ids[len(ids)//2]
        anchors.append((int(yy[i]),int(xx[i]),tuple((colors[i]-32).tolist()),tuple((colors[i]+32).tolist())))
    sample = np.arange(0,len(yy),13)
    return anchors,cells,np.bincount(cells,minlength=9),saturation>=45, (yy[sample],xx[sample],colors[sample].astype(np.int16))


def _candidates(roi,h,w,parts):
    rows,cols = roi.shape[0]-h+1,roi.shape[1]-w+1
    votes = np.zeros((rows,cols),np.uint8)
    for y,x,lo,hi in parts[0]:
        hit = cv2.inRange(roi[y:y+rows,x:x+cols,:3],lo,hi)
        cv2.add(votes,1,dst=votes,mask=hit)
    # Bound work even if a large effect fills the platform.
    ys,xs = np.where((votes>=2) & (votes==cv2.dilate(votes,None)))
    order = np.argsort(votes[ys,xs])[::-1][:24]
    if not len(order):
        return []
    ys,xs = ys[order],xs[order]
    sy,sx,values = parts[4]
    samples = roi[ys[:,None]+sy,xs[:,None]+sx,:3]
    keep = (np.abs(samples-values).max(axis=2)<=34).sum(axis=1)>=8
    return list(zip(ys[keep],xs[keep]))


def _partial_score(diff,parts):
    _,cells,total,colored = parts[:4]
    good = diff.max(axis=1)<=34
    if good.sum()<len(diff)*.30 or (good & colored).sum()<48:
        return 0.
    hits = np.bincount(cells[good],minlength=9)
    strong = (hits>=16) & (hits>=total*.68)
    if strong.sum()<2:
        return 0.
    # Score all pixels in supported regions, including imperfect matches.
    return 1-float(diff[strong[cells]].mean())/255


class Scanner:
    def __init__(self, mid=101030112):
        import 数据与分析.掉落查询 as astra_drops
        self.key = (str(mid),astra_drops.revision)
        self.strict, icons = astra_drops.selected(mid)
        self.templates = []
        self.parts = {}
        self.local = set()
        for data,name in icons.items():
            a = cv2.imdecode(np.frombuffer(data, np.uint8), -1)
            mask = a[:, :, 3] > 200
            if name == NAME:
                self.parts[id(mask)] = _parts(a,mask)
            self.templates.append((cv2.cvtColor(a, cv2.COLOR_BGRA2GRAY), mask, a[:, :, :3][mask],name))
        self.last = -100
        self.history = []
        self.reported = {}
        self.frame = None

    def detect(self, frame, md, ox, oy, threshold):
        self.local.clear()
        H, W = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        for p in md.platforms:
            left = max(0, int(p.x_min-ox)-16)
            right = min(W, int(p.x_max-ox)+17)
            bottom = round(p.y-oy)
            top = max(0, bottom-65)
            end = min(H-60, bottom+22)
            if right-left < 30 or end-top < 26:
                continue
            roi = gray[top:end, left:right]
            for tpl, mask, colors,name in self.templates:
                h,w=tpl.shape
                if h>roi.shape[0] or w>roi.shape[1]:continue
                scores = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                peaks = (scores >= .38) & (scores == cv2.dilate(scores, None))
                candidates = set(zip(*np.where(peaks)))
                parts = self.parts.get(id(mask))
                if parts:
                    candidates.update(_candidates(frame[top:end,left:right],h,w,parts))
                for j,i in candidates:
                    x, y = left+int(i), top+int(j)
                    wx, wy = x+w//2+ox, y+h+oy
                    if not p.x_min-4 <= wx <= p.x_max+4:
                        continue
                    if not -12 <= p.surface_y_at(min(p.x_max,max(p.x_min,wx)))-wy <= 32:
                        continue
                    diff = cv2.absdiff(frame[y:y+h,x:x+w,:3][mask], colors)
                    score = 1-float(diff.mean())/255
                    if peaks[j,i] and score >= threshold:
                        yield score, x, y, p.id,w,h,name
                    elif parts:
                        score = _partial_score(diff,parts)
                        if score >= max(.92,threshold):
                            self.local.add((score,x,y,p.id,w,h,name))
                            yield score,x,y,p.id,w,h,name

    def scan(self, frame, md, ox, oy, drops, threshold, count, interval, save, log):
        now = time.monotonic()
        if now-self.last < interval or self.frame is frame:
            return []
        old = self.history if now-self.last < max(1, interval*3) else []
        self.last, self.frame, self.history = now, frame, []
        result = []
        started=time.perf_counter()
        found = list(self.detect(frame,md,ox,oy,threshold))
        self.cv_sample=(now,(time.perf_counter()-started)*1000)
        for score,x,y,pid,w,h,name in sorted(found,key=lambda v:(v not in self.local,v[0]),reverse=True):
            wx, wy = x+ox+w//2, y+oy+h
            def near(t):
                return t[2]==pid and t[4]==name and abs(t[0]-wx)<=14 and abs(t[1]-wy)<=14
            if any(map(near,self.history)):
                continue
            match = next(filter(near,old),None)
            if match:
                old.remove(match)
            n = match[3]+1 if match else 1
            self.history.append((wx,wy,pid,n,name))
            if n < count:
                continue
            result.append((x,y,w,h,score,name))
            self.reported = {k:t for k,t in self.reported.items() if now-t<20}
            if any(map(near,self.reported)):
                continue
            self.reported[wx,wy,pid,0,name] = now
            both = any(abs(a+dw/2-x-w/2)<15 and abs(b+dh-y-h)<15 for a,b,dw,dh,*_ in drops)
            source = "模板+YOLO候选" if both else "模板独立"
            if (score,x,y,pid,w,h,name) in self.local:
                source += "·局部"
            log(f"{name} {source} P{pid} ({wx:.0f},{wy:.0f}) 相似度{score:.3f} 连续{n}帧")
            if save:
                try:
                    folder = _layout.locate(Path("掉落截图/地图模板"))
                    folder.mkdir(parents=True,exist_ok=True)
                    crop = frame[max(0,y-36):y+62,max(0,x-36):x+66]
                    path = folder/f"{time.time_ns()}_{md.id}_P{pid}_{score:.3f}_{source}.png"
                    cv2.imencode(".png",crop)[1].tofile(str(path))
                except (OSError,cv2.error) as e:
                    log(f"卷轴截图失败 {e}")
        return result
