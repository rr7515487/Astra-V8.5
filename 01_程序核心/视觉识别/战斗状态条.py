"""Short-lived, platform-scoped evidence from the same frame as each track."""
import cv2
import numpy as np
from 数据与分析.诊断时间线 import emit, evidence46e


def bar(frame,x,top,reason=None):
    # Native HUD: ~48 x 8, green fill on a black bed with a light outline.
    x,top=round(x),round(top)
    if reason is not None:reason[0]='越界'
    if x<25 or x+25>=frame.shape[1] or top<6:
        return
    y=max(0,top-42)
    roi=frame[y:top+10,x-36 if x>=36 else 0:x+37,:3]
    if roi.shape[0]<7:return
    green=cv2.inRange(roi,(0,128,0),(125,255,125))
    if reason is not None:reason[0]='无绿色'
    cx=min(x,36)
    for c in cv2.findContours(green,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        l,t,w,h=cv2.boundingRect(c)
        if reason is not None and reason[0]=='无绿色':reason[0]="形状或位置"
        if not (2<=h<=7 and 2<=w<=46 and abs(l+22-cx)<=10 and t>=2 and t+h+1<len(roi)):
            continue
        if l<2 or l+46>=roi.shape[1]:continue
        if reason is not None and reason[0]=='形状或位置':reason[0]='填充不足'
        if cv2.countNonZero(green[t:t+h,l:l+w])<.8*w*h:continue
        strip=roi[t-1:t+h+1,l-1:l+45]
        # Compressed HUD edges bleed green into the two black border rows.
        dark=(strip[:,:,0]<85)&(strip[:,:,2]<85)&(strip[:,:,1]<165)
        if reason is not None:reason[0]='背景或边框'
        if min(dark[0].mean(),dark[-1].mean())<.72:continue
        if w<40 and dark[1:-1,w+2:44].mean()<.72:continue
        return min(1.,w/44),x-cx+l+22,y+t


def digits85(frame,x,top):
    """A small warm digit cluster above a tracked enemy; supporting evidence only."""
    if frame is None or frame.ndim!=3 or frame.shape[2]<3:
        return None
    x,y=round(x),round(top)
    a,b=max(0,x-75),max(0,y-104)
    if a>=frame.shape[1] or b>=frame.shape[0] or x+75<=a or y+18<=b:
        return None
    patch=frame[b:y+18,a:x+75,:3]
    red=cv2.inRange(patch,(0,0,201),(80,97,255))
    gold=cv2.inRange(patch,(0,152,226),(66,255,255))
    if cv2.countNonZero(red)<35 or cv2.countNonZero(gold)<30:
        # Compressed frames lose saturation. Only accept coherent paired
        # glyphs below; a single frame never establishes damage.
        red=cv2.inRange(patch,(0,0,181),(107,111,255))
        gold=cv2.inRange(patch,(0,142,205),(94,255,255))
        if cv2.countNonZero(red)<35 or cv2.countNonZero(gold)<30:return None
    white=cv2.inRange(patch,(154,165,174),(255,255,255))
    # Multiple glyphs can share a black border. Check color order, not OCR value.
    hot=cv2.bitwise_or(red,gold)
    joined=cv2.morphologyEx(hot,cv2.MORPH_CLOSE,np.ones((7,9),np.uint8))
    for contour in cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        i,j,w,h=cv2.boundingRect(contour)
        if not (22<=w<=136 and 16<=h<=66 and abs(a+i+w/2-x)<50):
            continue
        r=red[j:j+h,i:i+w]
        g=gold[j:j+h,i:i+w]
        paired=np.any(r>0,axis=0)&np.any(g>0,axis=0)
        # Two overlapping lines of digits can form a tall contour. Check each
        # red-to-gold band separately, with a light outline on that same band.
        if h>=32 and paired.sum()>=10:
            for start in range(0,h-17,3):
                rr=r[start:start+9]
                gg=g[start+9:start+18]
                shared=np.any(rr>0,axis=0)&np.any(gg>0,axis=0)
                if (shared.sum()>=10 and cv2.countNonZero(rr)>=35 and cv2.countNonZero(gg)>=30
                        and cv2.countNonZero(white[max(0,j+start-3):j+start+21,max(0,i-3):i+w+3])>=24):
                    return a+i+w//2,b+j+start+9
        if (paired.sum()<10 or cv2.countNonZero(r[:h//2])<35 or cv2.countNonZero(g[h//2:])<30
              or cv2.countNonZero(white[max(0,j-3):j+h+3,max(0,i-3):i+w+3])<24):
            continue
        return a+i+w//2,b+j+h//2


class Memory:
    def __init__(self):
        self.last=None
        self.live={}
        self.digits85={}
        self.kills=0
        self.exp=None
        self.drops=set()

    def observe(self,view,pid,stamp,marks,motion):
        journal=getattr(motion,'journal',None)
        tracing=getattr(journal,'timeline46',None) is not None
        if self.last is not None and stamp<=self.last:
            emit(journal,'hp','入口/重复或倒序',stamp,pid=pid)
            return
        if tracing:emit(journal,'hp','入口/已观察',stamp,pid=pid,boxes=len(view[3]))
        self.last=stamp
        if not hasattr(self,'_digit_log85'):self._digit_log85=stamp
        frame,ox,oy,boxes=view
        visible=set()
        matches={}
        signals={}
        journal=getattr(motion,'journal',None)
        self.digits85={k:v for k,v in self.digits85.items() if k[0]==pid and 0<=stamp-v[0]<.65}
        for tid,x,y,w,h,kind,score in boxes:
            k=(pid,tid)
            visible.add(k)
            if k in self.live:
                m=self.live[k]
                if str(kind)!=m['kind'] or abs(x-m['x'])>105 or abs(y-m['y'])>75:
                    del self.live[k]
                    self.digits85.pop(k,None)
                    marks.pop(k,None)
                else:
                    m.pop('gain',None)
                    m.pop('drop',None)
                    m.update(x=x,y=y,seen=stamp,missing=0)
            if journal and 0<=stamp-marks.get(k,-100)<=1.25 and len(signals)<12:
                point=digits85(frame,x-ox,y-oy-h/2)
                if point:
                    signals.setdefault(point,[]).append((k,x,y))
            if tracing:
                reason=['未知']
                found=bar(frame,x-ox,y-oy-h/2,reason)
                if not found:emit(journal,'hp','框/'+reason[0],stamp,pid=pid,tid=tid)
            else:
                found=bar(frame,x-ox,y-oy-h/2)
            if found:
                ratio,bx,by=found
                matches.setdefault((bx,by),[]).append((k,ratio,x,y,str(kind)))
        log=getattr(motion,'log',lambda s:None)
        if signals and hasattr(journal,'event') and stamp-getattr(self,'_digit_log85',stamp)>=2:
            journal.event("飘字候选采样",platform=pid,points=len(signals),
                          ambiguous=sum(len(group)>1 for group in signals.values()))
            self._digit_log85=stamp
        for (u,v),group in signals.items():
            if len(group)!=1:
                continue
            k,x,y=group[0]
            prior=self.digits85.get(k)
            # One event per mark. Respect camera motion and reject static artwork.
            if prior and prior[3]==marks[k] and prior[4]:
                continue
            dx,dy=u+ox-x,v+oy-y
            # A held skill can refresh its mark between two delayed video frames.
            # Carry only unconfirmed motion across that refresh, never a previous hit.
            rising=bool(prior and not prior[4] and prior[3]<=marks[k]<=stamp
                        and 0<stamp-prior[0]<=.4 and 0<=stamp-prior[3]<=1.25
                        and abs(dx-prior[1])<=28 and 2<=prior[2]-dy<=52)
            self.digits85[k]=(stamp,dx,dy,marks[k],rising)
            if rising and hasattr(journal,'event'):
                journal.event('疑似伤害飘字',target=k[1],platform=pid)
                progress=self.live.get(k,{}).get('progress85')
                if progress is not None and marks[k]<=progress<stamp and stamp-progress<=.4:
                    journal.event('飘字与血量交叉佐证',target=k[1],platform=pid)
        for group in matches.values():
            if len(group)!=1:
                if tracing:
                    for candidate in group:
                        emit(journal,'hp','框/多候选',stamp,pid=pid,tid=candidate[0][1])
                continue
            k,hp,x,y,kind=group[0]
            if not (0<=stamp-marks.get(k,-100)<=1.6 or k in self.live):
                if tracing:emit(journal,'hp','框/缺近期标记',stamp,pid=pid,tid=k[1])
                continue
            if k not in self.live:
                if hasattr(journal,'event'):journal.event('首次攻击血条',target=k[1],platform=pid)
                log(f'P{pid} #{k[1]} 攻击后检测到血条，剩余约 {hp:.0%}')
            prev=self.live.get(k)
            # Do not attribute a decrease across a long occlusion or recycled ID.
            changed=bool(prev and 0<stamp-prev['hit']<=1.6 and hp<prev['hp']-.025
                         and 0<=stamp-marks.get(k,-100)<=1.6)
            if tracing:
                state46 = ('首条' if not prev else '下降' if changed else '断档' if stamp-prev['hit']>1.6
                           else '标记失效' if not 0<=stamp-marks.get(k,-100)<=1.6 else '无显著下降')
                from 数据与分析.诊断时间线 import image_tag_x71
                evidence46e(journal,'bar',stamp,raw_tag=image_tag_x71(stamp,view=view),pid=pid,tid=k[1],mark=marks.get(k),ratio=hp,
                            previous=prev['hp'] if prev else None,prior_stamp=prev['hit'] if prev else None,
                            state=state46,x=x,y=y)
                emit(journal,'hp','框/'+state46,stamp,pid=pid,tid=k[1],ratio=hp,
                     prev=prev['hp'] if prev else None,mark=marks.get(k))
            if changed:
                journal=getattr(motion,'journal',None)
                if journal:
                    if hasattr(journal,'evidence85'):journal.evidence85('血量相关',pid,stamp)
                    journal.event('攻击后血量下降',target=k[1],before=round(prev['hp'],2),after=round(hp,2))
            last_progress=prev.get('progress85') if prev else None
            if changed:
                signal=self.digits85.get(k)
                if (signal and signal[4] and signal[3]==marks[k] and
                        0<=stamp-signal[0]<=.4 and hasattr(journal,'event')):
                    journal.event('飘字与血量交叉佐证',target=k[1],platform=pid)
                last_progress=stamp
            self.live[k]=dict(progress85=last_progress,hp=hp,x=x,y=y,kind=kind,seen=stamp,hit=stamp,missing=0)
        exp=getattr(motion,'combat_exp60',None)
        gain=exp is not None and self.exp is not None and exp>self.exp
        self.exp=exp
        drops={(round(d[0]),round(d[1])) for d in getattr(motion,'drops_world',()) or ()}
        new=drops-self.drops
        self.drops=drops
        missing=[]
        for key,m in list(self.live.items()):
            if stamp-m['hit']>12 or stamp-m['seen']>1.8:
                del self.live[key]
            elif key[0]==pid and key not in visible:
                if 35<m['x']-ox<frame.shape[1]-35 and 30<m['y']-oy<frame.shape[0]-35:
                    m['missing']+=1
                    missing.append((key,m))
                else:
                    m['missing']=0
        if len(missing)==1:
            key,m=missing[0]
            if gain and sum(k[0]==pid for k in self.live)==1:m['gain']=stamp
            if any(abs(x-m['x'])<48 and abs(y-m['y'])<72 for x,y in new):m['drop']=stamp
            if m['missing']>=3 and stamp-m['seen']>=.23 and stamp-max(m.get('gain',-100),m.get('drop',-100))<1:
                marks.pop(key,None)
                del self.live[key]
                self.kills+=1
                if journal and hasattr(journal,'event'):
                    journal.event("推定击杀",target=key[1],platform=pid)
                log(f'P{pid} #{key[1]} 连续消失且有经验或掉落佐证，推定击杀')
        if len(self.live)>64:
            self.live=dict(sorted(self.live.items(),key=lambda item:item[1]['hit'])[-64:])

    def observed_hp85(self,key,stamp):
        # A disappearing bar stays in memory for targeting, never as a new reading.
        item=self.live.get(key)
        if item and item['hit']==stamp:return item['hp']

    def hp(self,key,now):
        m=self.live.get(key)
        if m and 0<=now-m['hit']<=12 and now-m['seen']<=.4:
            return m['hp']
