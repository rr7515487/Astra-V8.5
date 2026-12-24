"""Small yellow HUD numerals. All time values in the observer use wall seconds."""
import time
from functools import lru_cache
import cv2
import numpy as np

# Five-bit rows for the eight-pixel countdown font.
FONT=(
 (14,17,17,17,17,17,17,14),
 (4,12,4,4,4,4,4,31),
 (14,17,1,1,2,4,8,31),
 (30,1,1,14,1,1,1,30),
 (2,6,10,18,31,2,2,2),
 (31,16,16,30,1,1,1,30),
 (14,16,16,30,17,17,17,14),
 (31,1,1,2,2,4,4,4),
 (14,17,17,14,17,17,17,14),
 (14,17,17,15,1,1,2,12))

@lru_cache(maxsize=12)
def templates(width):
    cells=[]
    for n in range(60):
        canvas=np.zeros((10,14),np.float32)
        for j,c in enumerate(str(n)):
            glyph=np.array([[int(v) for v in f'{row:05b}'] for row in FONT[int(c)]],np.float32)
            canvas[1:9,1+j*6:6+j*6]=glyph
        cell=cv2.resize(canvas,(round(width*14/32),round(width*10/32)),interpolation=cv2.INTER_AREA)
        cells.append(cv2.GaussianBlur(cell,(3,3),.55))
    bank=np.array(cells).reshape(60,-1)
    bank-=bank.mean(axis=1,keepdims=True)
    return bank/np.linalg.norm(bank,axis=1,keepdims=True),cell.shape


def scores(frame,box):
    x,y,w,h=box
    if not 24<=w<=44 or abs(w-h)>3 or x<0 or y<0:return
    icon=frame[y:y+h,x:x+w,:3]
    if icon.shape[:2]!=(h,w):return
    b,g,r=cv2.split(icon.astype(np.float32))
    mask=np.clip(np.minimum(r,1.24*g)-b-33,0,135)
    bank,(hh,ww)=templates(w)
    patch=mask[h-hh-3:h,:ww+4]
    if patch.max()<65:return
    windows=np.lib.stride_tricks.sliding_window_view(patch,(hh,ww)).reshape(-1,hh*ww).copy()
    windows-=windows.mean(axis=1,keepdims=True)
    windows/=np.maximum(1,np.linalg.norm(windows,axis=1,keepdims=True))
    return (windows@bank.T).max(axis=0)


def white_minute65(frame,box):
    # White 1: stem and baseline, not the gold wing beside the digit.
    if not box:return False
    x,y,w,h=box
    if not 24<=w<=44 or abs(h-w)>3:return False
    roi=frame[y:y+h,x:x+w,:3]
    if roi.shape[:2]!=(h,w):return False
    px=cv2.resize(roi,(29,29)).astype(np.int16)
    white=(px.min(2)>132)&(np.ptp(px,axis=2)<64)
    for k in (3,4,5):
        for j in (26,27,28):
            if white[j-5:j,k].sum()>=4 and white[j,k-2:k+3].sum()>=4 and white[j-4:j,k+1:k+3].sum()<=3:
                return True
    return False

def yellow(frame,box):
    x,y,w,h=box
    patch=frame[y+h-round(.35*h):y+h-1,x+1:x+round(.48*w),:3]
    if not patch.size:return False
    b,g,r=cv2.split(patch.astype(np.float32))
    return np.count_nonzero(np.minimum(r,g*1.24)-b>55)>=max(8,round(w*h*.012))


def read(frame,box):
    values=scores(frame,box)
    if values is None:return None
    second,best=values.argsort()[-2:]
    if values[best]>=.54 and values[best]-values[second]>=.028:
        return int(best)


class Clock:
    def __init__(self):
        self.pending=None
        self.stamp=None
        self.synced=None
        self.change=None
        self.value=None
        self.show_min=False
        self.cast62=None
        self.deadline=None

    def confirm(self,value,now):
        prior=self.pending
        if value is None:return None
        if prior and now<=prior[1]:return None
        self.pending=(value,now)
        if prior:
            old,t=prior
            dt=now-t
            if 0<dt<=2.5 and 0<old-value<=3 and abs(old-value-dt)<1:
                self.deadline=now+value
                return value
            if (old==value and self.deadline is not None
                    and abs(now+value-self.deadline)<.85):
                return value

    def filter_phase(self,phase,previous,now):
        if phase==previous:
            self.change=None
            return True
        if not self.change or self.change[0]!=phase:
            self.change=phase,now
            return False
        return now-self.change[1]>=(.8 if phase=='absent' else .15)


def status(bot,now):
    if not bot or not getattr(bot,'flower',None):return '',''
    if getattr(bot,'_flower_trip60',False):
        action='返回巡逻点' if getattr(bot,'_flower_return62',False) is True else ('等花中' if getattr(bot,'_flower_wait60',False) else '接花途中')
    elif now<getattr(bot,'flower_retry',0):
        action=f'{int(bot.flower_retry-now)}秒后重试'
    else:action=''
    left=bot.flower_left()
    clock=getattr(bot,'_clock60',None)
    if clock and clock.show_min:
        if left is not None and left>=60 and getattr(clock,'cast62',None) is not None:
            sec=int(left+.5)
            return f'花 ≥1分钟 · 约{sec//60}:{sec%60:02d}',action
        return '花 已生效 ≥1分钟',action
    if left is None:
        return ('花 --:-- 校时中' if bot.flower_seen is not False else '花 --:-- 未发现'),action
    sync=getattr(clock,'synced',None)
    exact=sync is not None and 0<=now-sync<.85 and clock.value is not None
    if left<=0 and not exact:
        if getattr(clock,'stamp',None) is not None and bot.flower_seen:
            if 0<=time.monotonic()-clock.stamp<=1:
                return '花 已生效 · 秒数校准中',action
            return '花 画面过期 · 等待新帧',action
        return '花 --:-- 待复核（剩余未知）',action
    sec=clock.value if exact else max(0,int(left+.5))
    label=f"花 {'' if exact else '约'}{sec//60}:{sec%60:02d}"
    eta=getattr(bot,'_eta60',None)
    if not action and eta and 0<=now-eta[0]<4:
        _,travel,lead=eta
        action=(f'路程约 {travel:.0f}秒 · ' if travel is not None else '')+(f'{left-lead:.0f}秒后出发' if left>lead else '准备接花')
    return label,action
