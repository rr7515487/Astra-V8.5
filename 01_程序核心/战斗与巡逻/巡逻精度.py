"""全图巡逻动作诊断。坐标单位为原始画面像素，时间单位为秒。"""
import statistics
import cv2

def recent_lag(samples, fallback):
    if len(samples)<5:return fallback
    recent=statistics.median(samples[-7:])
    stable=statistics.median(samples[-30:])
    return min(.25,max(0,stable+max(-.055,min(.055,(recent-stable)*.7))))

class Anchor:
    """缓存可信名牌或角色中心；桥接帧不能刷新模板及有效期。"""
    def __init__(self):
        self.ref=None
        self.misses=0

    def update(self,frame,p,t):
        if self.ref and t<self.ref[0]:return None
        if self.ref and (t-self.ref[0]>.32 or self.misses>=4 or frame.shape!=self.ref[1]):
            self.ref=None
        h,w=frame.shape[:2]
        if p and p.get('found') and p.get('feet') and p.get('center'):
            x,y=p['center']
            if not self.ref or (abs(x-self.ref[2]['center'][0])<=48+360*(t-self.ref[0]) and
                                 abs(y-self.ref[2]['center'][1])<=60+650*(t-self.ref[0])):
                a,b,u,v=map(int,p.get('tag_box') or (x-15,y-17,30,34))
                if 0<=a<a+u<=w and 0<=b<b+v<=h and min(u,v)>=8:
                    patch=cv2.cvtColor(frame[b:b+v,a:a+u],cv2.COLOR_BGR2GRAY)
                    # A nearby player's nametag must not overwrite a fresh trusted tag.
                    if self.ref and p.get('tag_box') and self.ref[2].get('tag_box'):
                        old=self.ref[-1]
                        if old.shape==patch.shape and old.std()>12:
                            score=cv2.matchTemplate(patch,old,cv2.TM_CCOEFF_NORMED)[0,0]
                            if patch.std()<=12 or score<.48:
                                return self.update(frame,None,t)
                    if patch.std()>12:
                        self.ref=(t,frame.shape,dict(p),a,b,patch)
                        self.misses=0
                return p
        if not self.ref:return None
        self.misses+=1
        stamp,_,old,a,b,patch=self.ref
        v,u=patch.shape
        radius=min(116,round(25+360*(t-stamp)))
        l,r=max(0,a-radius),min(w,a+u+radius)
        top,bot=max(0,b-radius),min(h,b+v+radius)
        roi=cv2.cvtColor(frame[top:bot,l:r],cv2.COLOR_BGR2GRAY)
        scores=cv2.matchTemplate(roi,patch,cv2.TM_CCOEFF_NORMED)
        _,score,_,(i,j)=cv2.minMaxLoc(scores)
        if score<.86:return None
        scores[max(0,j-5):j+6,max(0,i-5):i+6]=-1
        if scores.max()>score-.05:return None
        dx,dy=l+i-a,top+j-b
        q=dict(old,source='cv_bridge',score=score,facing=None)
        for k in ('center','feet','tag_box','bbox'):
            if old.get(k):
                x,y,*rest=old[k]
                q[k]=(x+dx,y+dy,*rest)
        return q

def classify(edge,after,ok,launch,hit,age,platform):
    if not after.ok or not getattr(after,'scroll_trusted',True):return '定位未确认',0
    if age>.22:return '画面过期',0
    if hit:return '受伤，可能被击退',0
    if ok:return '到达',0
    if edge.kind not in ('jump_across','grab'):return '落点偏离',0
    if not launch:return '未记录起跳',0
    if edge.kind=='grab':return '未挂住目标绳',0
    sign=1 if edge.dir=='right' else -1
    if platform is None or after.x is None:return '落点未知',0
    if (edge.x-launch[0])*sign<=10 and after.pid!=edge.frm[1]:
        return '疑似起跳偏晚',4
    if (after.x-(platform.x_min if sign>0 else platform.x_max))*sign < -10:
        return '落点偏近',-4
    if (after.x-(platform.x_max if sign>0 else platform.x_min))*sign > 10:
        return '落点偏远',4
    return '落在其他层',0
