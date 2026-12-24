"""平台巡逻专用。同帧名牌复核；轨迹和光流只能协助找回，不能产生攻击确认。"""
import math
import cv2
import numpy as np
from 视觉识别.人物定位 import HUD_CUT


def plausible(st, md, shape, feet):
    # 由黄点和候选脚底反推镜头。考虑地图边界留白，绝不假设角色居中。
    h,w=shape[:2]
    for world,screen,total,size in ((st.x+md.center_x,feet[0],md.world_w,w),
                                    (st.y+md.center_y,feet[1],md.world_h,h)):
        if not min(0,total-size)-110 <= world-screen <= max(0,total-size)+110:
            return False
    return True


def flow(old, new, feet):
    x,y=map(round,feet)
    a,b=max(0,x-50),max(0,y-94)
    before=old[b:y+32,a:x+50]
    after=new[b:y+32,a:x+50]
    if min(before.shape)<32:return
    corners=cv2.goodFeaturesToTrack(before,24,.02,5)
    if corners is None or len(corners)<5:return
    nxt,ok,err=cv2.calcOpticalFlowPyrLK(before,after,corners,None,winSize=(15,15),maxLevel=2)
    if nxt is None:return
    diff=(nxt-corners).reshape(-1,2)[((ok>0)&(err<18)).ravel()]
    if len(diff)<5:return
    delta=np.median(diff,axis=0)
    if np.linalg.norm(delta)>42 or (np.linalg.norm(diff-delta,axis=1)<4).sum()<max(5,len(diff)*.65):return
    return (round(x+float(delta[0])),round(y+float(delta[1])))



def camera85(old,frame,feet):
    """Estimate common background translation. Ignore HUD, avatar and isolated effects."""
    h,w=old.shape
    if frame.shape[:2]!=(h,w) or h<320 or w<480:return
    previous=old[::2,::2]
    current=cv2.cvtColor(frame[::2,::2],cv2.COLOR_BGR2GRAY)
    votes=[]
    for fy in (.34,.56,.73):
        for fx in (.16,.39,.61,.84):
            u,v=int(w*fx/2),int(h*fy/2)
            if abs(u*2-feet[0])<135 and abs(v*2-feet[1])<135:continue
            if 2*u<260 and 2*v<250:continue
            template=previous[v-12:v+12,u-15:u+15]
            if template.std()<19:continue
            x,y=max(0,u-70),max(0,v-37)
            area=current[y:min(v+37,int(h*HUD_CUT/2)),x:u+70]
            if area.shape[0]<24 or area.shape[1]<30:continue
            scores=cv2.matchTemplate(area,template,cv2.TM_CCOEFF_NORMED)
            _,s,_,(i,j)=cv2.minMaxLoc(scores)
            if s<.78:continue
            scores[max(j-3,0):j+4,max(i-3,0):i+4]=-1
            if scores.max()>s-.08:continue
            votes.append((2*(x+i+15-u),2*(y+j+12-v),fx,fy))
    if len(votes)<4:return
    dx,dy=np.median(np.asarray(votes)[:,:2],axis=0)
    group=[p for p in votes if abs(p[0]-dx)<=3 and abs(p[1]-dy)<=3]
    if (len(group)<max(4,len(votes)*.7) or len({p[2] for p in group})<2
            or len({p[3] for p in group})<2):return
    return float(dx),float(dy)

class Identity:
    def __init__(self):
        self.reset()

    def reset(self):
        self.joint_y85=None
        self.anchor85=self.edge85=None
        self.camera_hint85=None
        self.pair72=None
        self.last=self.pending=self.key=None
        self.hint=None
        self.count=0
        self.edge_ref=self.body=None

    def verified(self,frame,det,loc,st,md,t,base,yolo,recovery,age):
        # The two scanning threads keep separate histories but enforce identical gates.
        self.camera_hint85=None
        key=(id(md),id(loc),frame.shape,getattr(st,'source_epoch85',None))
        if key!=getattr(self,"stream80",None):
            self.last_time85=None
            recovery.prev=None
            self.reset()
            self.stream80=key
        if not 0<=age<=.35:
            recovery.prev=None
            self.reset()
            return dict(found=False,score=0.,reason="人物画面已过期")
        stamp=getattr(st,'position_time85',t)
        if (not math.isfinite(t) or stamp!=t or
                str(getattr(st,'map_id85',None))!=str(getattr(md,'id',None)) and getattr(st,'map_id85',None) is not None or
                (getattr(st,'ok',False) and any(not isinstance(v,(int,float)) or not math.isfinite(v)
                  for v in (getattr(st,'x',0),getattr(st,'y',0))))):
            recovery.prev=None
            self.reset()
            return dict(found=False,score=0.,reason="坐标与画面不一致")
        if self.last_time85 is not None and t<=self.last_time85:
            return dict(found=False,score=0.,reason="忽略重复或倒序定位帧")
        self.last_time85=t
        from 视觉识别.小地图识别 import RecoveredDot
        weak=isinstance(getattr(st,"dot",None),RecoveredDot)
        if getattr(self,"weak_dot",False) and not weak:
            self.reset()
            recovery.prev=None
        self.weak_dot=weak
        if weak and (st.pid is None or st.on_ladder or not st.scroll_trusted):
            self.reset()
            recovery.prev=None
            return dict(found=False,reason="弱黄点缺少平台依据",score=0.)
        if weak:
            # 禁止仅凭站立框或绳上玩家确认身份。
            base=dict(found=False,score=0.,reason="弱黄点等待名牌")
        if (yolo and getattr(det,'joint_y85',False) is True
                and base.get('source')=='YOLO' and base.get('score',0.)<.75):
            # Medium scores may be another character. Keep the ROI for
            # current-frame tag review, never treat it alone as identity.
            base=dict(found=False,score=0.)
        if yolo and not weak and getattr(det,'joint_y85',False) is True and age<.30:
            import time
            started=time.monotonic()
            joint=self._joint_y85(frame,det,loc,st,md,t,base)
            if age+(time.monotonic()-started)>=.35:
                self.joint_y85=None
                recovery.prev=None
                return dict(found=False,score=0.,reason='联合复核预算耗尽')
            if joint is not None:
                self.pair72=None
                recovery.prev=None
                return joint
        else:
            self.joint_y85=None
        p=self.resolve(frame,det,loc,st,md,t,base,yolo)
        if weak and p.get("source")!="名牌+黄点复核":
            recovery.prev=None
            return dict(found=False,reason=p.get("reason") or "弱黄点等待名牌",score=0.)
        if not p.get("found") and not p.get("reason") and age<.30:
            p=recovery.check(frame,st,md,loc,t) or p
        else:
            recovery.prev=None
        if not (getattr(st,"ok",False) and getattr(st,"pid",None) is not None and not getattr(st,"on_ladder",True) and getattr(st,"scroll_trusted",False)):
            self.anchor85=self.edge85=None
        if p.get("found") and p.get("source")=="名牌+黄点复核" and self.last:
            self.anchor85=(self.key,self.last)
        elif (not p.get("found") and age<.30 and self.anchor85 and
              p.get("reason") in (None,"","站台黄点与爬梯人物冲突","边缘轨迹未连续确认")):
            rescued=self._fresh_tag85(frame,loc,st,md,t)
            if rescued is not None:return rescued
            edge=self._edge_match85(frame,det,loc,st,md,t)
            if edge is not None:return edge
            if self.anchor85:
                candidate=self._parts85(frame,loc,st,md,t)
                if candidate is not None:return candidate
                if (not weak and not getattr(det,"player_ambiguous70",False)
                        and not getattr(st,"on_ladder",True) and age<=.22):
                    tagged=self._camera_tag85(frame,loc,st,md,t)
                    if tagged is not None:return tagged
        return p

    def _camera_tag85(self,frame,loc,st,md,t):
        key,(stamp,offset,ref,old)=self.anchor85
        dt=t-stamp
        if (not 0<dt<=.45 or not st.ok or not st.scroll_trusted or st.pid is None
                or key!=(id(md),id(loc),frame.shape,st.pid,False) or st.on_ladder):return
        px,py=st.x-offset[0],st.y-offset[1]
        if abs(px-ref[0])>25+275*dt or abs(py-ref[1])>42:return
        shift=camera85(old,frame,ref)
        if shift is None or math.hypot(*shift)>24+300*dt:return
        guess=round(px+shift[0]),round(py+shift[1])
        if (not 24<=guess[0]<frame.shape[1]-24 or not 60<=guess[1]<frame.shape[0]*HUD_CUT-40
                or not plausible(st,md,frame.shape,guess)):return
        self.camera_hint85=guess
        # Never publish the projection. Only a unique current name in agreement with
        # both stored templates can restore identity, without refreshing the anchor.
        if math.hypot(*shift)<=14:return
        return self._fresh_tag85(frame,loc,st,md,t,projected=guess)

    def _parts85(self,frame,loc,st,md,t):
        # Last resort only. Never extend the anchor from a recovered frame.
        key,(stamp,offset,ref,old)=self.anchor85
        age=t-stamp
        if not 0<age<=1.2 or key!=(id(md),id(loc),frame.shape,st.pid,False):return
        from 视觉识别.人物定位 import FEET_ABOVE_TAG
        u,y=map(round,ref)
        y+=FEET_ABOVE_TAG
        template=old[y:y+36,u-21:u+21]
        if template.shape!=(36,42):return
        px,py=round(st.x-offset[0]),round(st.y-offset[1])
        a,b=max(0,px-120),max(0,py-36)
        roi=frame[b:min(py+84,int(frame.shape[0]*HUD_CUT)),a:px+120]
        if roi.shape[0]<40 or roi.shape[1]<46:return
        gray=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
        votes=[]
        for x,y,w,h in ((0,0,22,36),(20,0,22,36),(8,0,26,36),
                (0,0,18,21),(12,0,18,21),(24,0,18,21),(0,15,18,21),(12,15,18,21),(24,15,18,21)):
            part=template[y:y+h,x:x+w]
            if part.std()<22:continue
            scores=cv2.matchTemplate(gray,part,cv2.TM_CCOEFF_NORMED)
            _,score,_,(i,j)=cv2.minMaxLoc(scores)
            if score<.75:continue
            scores[max(0,j-4):j+5,max(0,i-5):i+6]=-1
            if scores.max()>score-.06:continue
            votes.append((i-x,j-y,y,score))
        for i,j,_,_ in votes:
            group=[v for v in votes if abs(v[0]-i)<=2 and abs(v[1]-j)<=2]
            if len(group)<5 or not any(v[2]==15 for v in group):continue
            if i<0 or j<0 or i+42>gray.shape[1] or j+36>gray.shape[0]:return
            tag=loc.tag.gray
            th,tw=tag.shape
            glyph=tag[:18,tw//2-21:tw//2+21]
            if glyph.shape!=(18,42) or glyph.std()<28:return
            similarity=cv2.matchTemplate(gray[j:j+18,i:i+42],glyph,cv2.TM_CCOEFF_NORMED)[0,0]
            if not similarity>=.58:return
            feet,center,bbox=loc._from_tag(a+i+21-tw//2,b+j,tw,th)
            if (abs(feet[0]-px)>min(75,24+150*age) or abs(feet[1]-py)>20
                    or center[1]<0 or not plausible(st,md,frame.shape,feet)):return
            return dict(found=True,source="局部名牌交叉复核",score=min(v[3] for v in group),
                feet=feet,center=center,bbox=bbox,tag_box=(a+i,b+j,42,18),facing=None,facing_score=0.)

    def _edge_match85(self,frame,det,loc,st,md,t):
        previous,self.edge85=self.edge85,None
        if self.anchor85 is None:return
        key,(stamp,offset,ref,_)=self.anchor85
        h,w=frame.shape[:2]
        if not 0<t-stamp<=6 or min(ref[0],w-ref[0])>175:return
        pack=getattr(det,"candidates71",None)
        if not pack or pack[0] is not frame:return
        px,py=st.x-offset[0],st.y-offset[1]
        if min(px,w-px)>155 or (px<w/2)!=(ref[0]<w/2):return
        bodies=[]
        for x,y,bw,bh,score,face in pack[1]:
            if face not in ("left","right") or score<.62:continue
            if abs(x+bw/2-px)<=32 and abs(y+bh-py)<=24:
                bodies.append((round(x+bw/2),round(y+bh)))
        if len(bodies)!=1:return
        cx,cy=bodies[0]
        tag=loc.tag.gray
        th,tw=tag.shape
        glyph=tag[:18,tw//2-21:tw//2+21]
        if glyph.shape!=(18,42) or glyph.std()<28:return
        a,b=max(0,cx-49),max(0,cy-11)
        roi=frame[b:min(cy+40,int(h*HUD_CUT)),a:cx+49]
        if roi.shape[0]<18 or roi.shape[1]<42:return
        scores=cv2.matchTemplate(cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY),glyph,cv2.TM_CCOEFF_NORMED)
        _,score,_,(i,j)=cv2.minMaxLoc(scores)
        if score<.51:return
        scores[max(0,j-5):j+6,max(0,i-8):i+9]=-1
        if scores.max()>score-.08:return
        tx,ty=a+i+21-tw//2,b+j
        feet,center,bbox=loc._from_tag(tx,ty,tw,th)
        if (abs(feet[0]-cx)>18 or abs(feet[1]-cy)>12 or
            math.dist(feet,(px,py))>25 or not plausible(st,md,frame.shape,feet)):return
        observed=(st.x-feet[0],st.y-feet[1])
        self.edge85=(t,observed,key,stamp)
        if (not previous or previous[2:]!=(key,stamp) or not 0<t-previous[0]<=.21 or
                math.dist(observed,previous[1])>15):return
        return dict(found=True,source="边缘名牌与站立双帧",score=score,feet=feet,
                    center=center,bbox=bbox,tag_box=(a+i,ty,42,18),facing=None,facing_score=0.)

    def _fresh_tag85(self,frame,loc,st,md,t,projected=None):
        key,(stamp,offset,feet0,old)=self.anchor85
        if not (getattr(st,"ok",False) and getattr(st,"pid",None) is not None and not getattr(st,"on_ladder",True) and
                getattr(st,"scroll_trusted",False) and key==
                (id(md),id(loc),frame.shape,st.pid,st.on_ladder)):
            self.anchor85=None
            return
        age=t-stamp
        if not 0<age<=1.2:return
        tag=getattr(getattr(loc,"tag",None),"gray",None)
        if not isinstance(tag,np.ndarray):return
        th,tw=tag.shape
        if th<56 or tw<64:return
        from 视觉识别.人物定位 import FEET_ABOVE_TAG
        cx,cy=map(round,feet0)
        cy+=FEET_ABOVE_TAG
        live=old[cy:cy+36,cx-21:cx+21]
        if live.shape!=(36,42) or live.std()<28:return
        px,py=round(st.x-offset[0]),round(st.y-offset[1])
        h,w=frame.shape[:2]
        # Include the original search area in the uniqueness test.
        gx,gy=projected if projected is not None else (px,py)
        x0,y0=max(0,min(px,gx)-154),max(0,min(py,gy)-58)
        roi=frame[y0:min(int(h*HUD_CUT),max(gy,py)+106),x0:min(w,max(px,gx)+154)]
        if roi.shape[0]<40 or roi.shape[1]<46:return
        gray=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
        scores=cv2.matchTemplate(gray,live,cv2.TM_CCOEFF_NORMED)
        _,score,_,(i,j)=cv2.minMaxLoc(scores)
        if score<.78:return
        scores[max(0,j-6):j+7,max(0,i-8):i+9]=-1
        if scores.max()>score-.12:return
        glyph=tag[:18,tw//2-21:tw//2+21]
        if glyph.std()<28:return
        sim=cv2.matchTemplate(gray[j:j+18,i:i+42],glyph,cv2.TM_CCOEFF_NORMED)[0,0]
        if not sim>=.69:return
        tx,ty=x0+i+21-tw//2,y0+j
        feet,center,bbox=loc._from_tag(tx,ty,tw,th)
        if (center[1]<0 or abs(feet[0]-gx)>min(115,24+180*age) or abs(feet[1]-gy)>32
                or not plausible(st,md,frame.shape,feet)):return
        if projected is not None and (score<.88 or sim<.82 or math.dist(feet,projected)>14):return
        return dict(found=True,source="镜头与双模板复核" if projected is not None else "双模板复核",score=score,feet=feet,
                    center=center,bbox=bbox,tag_box=(tx+tw//2-21,ty,42,18),facing=None,facing_score=0.)


    def _joint_y85(self,frame,det,loc,st,md,t,base):
        # A weak box only proposes an ROI. Require the current glyph, a
        # second full tag check and agreement in camera space across frames.
        prev=self.joint_y85
        self.joint_y85=None
        pack=getattr(det,'review_y85',None)
        tag=getattr(getattr(loc,'tag',None),'gray',None)
        if (not pack or pack[0] is not frame or not isinstance(tag,np.ndarray)
                or not getattr(st,'ok',False) or getattr(st,'pid',None) is None
                or getattr(st,'on_ladder',True) or not getattr(st,'scroll_trusted',False)
                or base.get('reason') or base.get('predicted') or base.get('climbing')
                or getattr(det,'player_ambiguous70',False)
                or not all(hasattr(md,k) for k in ('world_w','world_h','center_x','center_y'))):
            return
        th,tw=tag.shape
        if not (26<=th<=100 and 50<=tw<=160):return
        h,w=frame.shape[:2]
        key=(id(md),id(loc),id(det),frame.shape,st.pid,getattr(st,'source_epoch85',None))
        boxes=pack[1]
        if len(boxes)>8:return
        hints=[(round(x+bw/2),y+bh,score) for x,y,bw,bh,score,face in boxes
               if score>=.20 and face!='climb']
        if not hints and not boxes and prev and prev[0]==key and 0<t-prev[1]<=.24 and prev[3]:
            # At most one missing body frame. No prediction is emitted.
            hints=[(round(st.x-prev[2][0]),round(st.y-prev[2][1]),0.)]
        if not hints:return
        part=tag[:18,tw//2-21:tw//2+21]
        if part.std()<28:return
        matches=[]
        for cx,fy,score in hints:
            x0,y0=max(0,cx-tw//2-34),max(0,fy-26)
            roi=frame[y0:min(int(h*HUD_CUT),fy+th+36),x0:cx+tw//2+35]
            if roi.shape[0]<th or roi.shape[1]<tw:continue
            gray=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
            scores=cv2.matchTemplate(gray,part,cv2.TM_CCOEFF_NORMED)
            _,peak,_,(u,v)=cv2.minMaxLoc(scores)
            if peak<(.88 if not score else .84):continue
            scores[max(0,v-5):v+6,max(0,u-9):u+10]=-1
            if scores.max()>peak-.08:continue
            left=u+21-tw//2
            if left<0 or left+tw>gray.shape[1] or v+th>gray.shape[0]:continue
            full=cv2.matchTemplate(gray[v:v+th,left:left+tw],tag,cv2.TM_CCOEFF_NORMED)[0,0]
            if not full>=.65:continue
            tx,ty=x0+left,y0+v
            feet,center,bbox=loc._from_tag(tx,ty,tw,th)
            if (center[1]<0 or abs(feet[0]-cx)>18 or abs(feet[1]-fy)>14
                    or not plausible(st,md,frame.shape,feet)):continue
            matches.append((peak,feet,center,bbox,(tx,ty,tw,th),score))
        if not matches:return
        peak,feet,center,bbox,tagbox,score=max(matches,key=lambda x:x[0])
        if any(math.dist(feet,q[1])>12 for q in matches):return
        offset=(st.x-feet[0],st.y-feet[1])
        if base.get('found'):
            if base.get('source')!='YOLO' or math.dist(base['feet'],feet)>14:return
            self.joint_y85=key,t,offset,True
            return dict(base,feet=feet,tag_box=tagbox,anchor_y85='tag')
        self.joint_y85=key,t,offset,bool(score)
        if (prev and prev[0]==key and 0<t-prev[1]<=.25 and prev[3]
                and math.dist(prev[2],offset)<=20+160*(t-prev[1])):
            return dict(found=True,feet=feet,center=center,bbox=bbox,tag_box=tagbox,
                        source='联合名牌复核',score=peak,facing=None,anchor_y85='weak' if score else 'occluded')

    def resolve(self,frame,det,loc,st,md,t,base,yolo):
        tag=getattr(getattr(loc,"tag",None),"gray",None)
        if yolo and (tag is None or tag.shape[0]>=56):
            return self.update(frame,det,loc,st,md,t,base)
        self.hint=None
        self.count=0
        prev=getattr(self,"pair72",None)
        self.pair72=None
        if (not getattr(st,"ok",False) or not getattr(st,"scroll_trusted",True)
            or st.on_ladder or st.pid is None or st.x is None or st.y is None
            or not all(hasattr(md,k) for k in ("world_w","world_h","center_x","center_y"))):
            return base
        if base.get("found"):
            if not plausible(st,md,frame.shape,base["feet"]):
                return dict(found=False,score=0.,reason="名牌与黄点冲突")
            return base
        if base.get("reason") or not isinstance(tag,np.ndarray):return base
        h,w=tag.shape
        if not (26<=h<=68 and 50<=w<=128):return base
        a=(w-46)//2
        part=tag[:21,a:a+46]
        if part.std()<28:return base
        roi=frame[:int(frame.shape[0]*HUD_CUT)]
        if roi.shape[0]<h or roi.shape[1]<w:return base
        scores=cv2.matchTemplate(cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY),part,cv2.TM_CCOEFF_NORMED)
        _,score,_,(x,y)=cv2.minMaxLoc(scores)
        if score<.88:return base
        scores[max(0,y-6):y+7,max(0,x-10):x+11]=-1
        if scores.max()>score-.06:return base
        feet,center,bbox=loc._from_tag(x-a,y,w,h)
        if center[1]<0 or not plausible(st,md,frame.shape,feet):return base
        self.count=1
        key=id(md),id(loc),st.pid,frame.shape
        self.pair72=key,t,feet
        if prev and prev[0]==key and 0<t-prev[1]<=.32 and math.dist(prev[2],feet)<=42:
            return dict(found=True,score=score,source="名牌双帧复核",feet=feet,
                        center=center,bbox=bbox,tag_box=(x-a,y,w,h),facing=None,facing_score=0.)
        return base

    def update(self,frame,det,loc,st,md,t,base):
        self.hint=None
        pack=getattr(det,"candidates71",None)
        tag=getattr(getattr(loc,"tag",None),"gray",None)
        if (base.get("climbing") and getattr(st,"ok",False) and not getattr(st,"on_ladder",True)
                and getattr(st,"pid",None) is not None):
            base=dict(found=False,score=0.,reason="站台黄点与爬梯人物冲突")
        if (not isinstance(pack,tuple) or pack[0] is not frame or not isinstance(tag,np.ndarray)
                or not st.ok or not getattr(st,"scroll_trusted",True) or st.x is None or st.y is None
                or not all(hasattr(md,k) for k in ("world_w","world_h","center_x","center_y"))):
            self.reset()
            return base
        th,tw=tag.shape
        if not (56<=th<=68 and 64<=tw<=106):
            self.reset()
            return base
        key=(id(md),id(loc),frame.shape,st.pid,st.on_ladder)
        if key!=self.key or (self.last and t<=self.last[0]):
            self.reset()
        elif self.last and t-self.last[0]>.35:
            self.last=self.pending=None
        self.key=key
        boxes=pack[1]
        self.count=len(boxes)
        if st.on_ladder or st.pid is None:
            return base
        gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        glyph=tag[:18,tw//2-21:tw//2+21]
        if glyph.std()<28:return base
        h,w=gray.shape
        matches=[]
        for x,y,bw,bh,conf,face in boxes[:8]:
            if conf<.35:continue
            cx,fy=int(x+bw/2),int(y+bh)
            a,b=max(0,cx-54),max(0,fy-28)
            roi=gray[b:min(int(h*HUD_CUT),fy+48),a:cx+54]
            if roi.shape[0]<18 or roi.shape[1]<42:continue
            scores=cv2.matchTemplate(roi,glyph,cv2.TM_CCOEFF_NORMED)
            _,score,_,(i,j)=cv2.minMaxLoc(scores)
            if score<.69:continue
            tx,ty=a+i+21-tw//2,b+j
            feet,center,bbox=loc._from_tag(tx,ty,tw,th)
            if (tx+tw//2-21<0 or tx+tw//2+21>w or center[1]<0 or abs(feet[0]-cx)>32 or abs(feet[1]-fy)>32
                    or not plausible(st,md,frame.shape,feet)):continue
            scores[max(0,j-5):j+6,max(0,i-9):i+10]=-1
            if scores.max()>score-.07:continue
            matches.append((score,feet,center,bbox,(tx,ty,tw,18)))
        matches.sort(key=lambda m:-m[0])
        # 特效盖住人体时，用之前独立确认的姓名和黄点限定搜索。禁止预测自我续期。
        if not matches and self.last and 0<t-self.last[0]<=.25:
            px,py=round(st.x-self.last[1][0]),round(st.y-self.last[1][1])
            a,b=max(0,px-89),max(0,py-48)
            roi=gray[b:min(int(h*HUD_CUT),py+68),a:min(w,px+89)]
            if roi.shape[0]>=18 and roi.shape[1]>=42:
                scores=cv2.matchTemplate(roi,glyph,cv2.TM_CCOEFF_NORMED)
                _,score,_,(i,j)=cv2.minMaxLoc(scores)
                scores[max(0,j-5):j+6,max(0,i-9):i+10]=-1
                tx,ty=a+i+21-tw//2,b+j
                feet,center,bbox=loc._from_tag(tx,ty,tw,th)
                if (score>=.72 and scores.max()<score-.12 and tx>=0 and tx+tw<=w
                        and center[1]>=0 and plausible(st,md,frame.shape,feet)
                        and math.dist((px,py),feet)<=24+200*(t-self.last[0])):
                    matches.append((score,feet,center,bbox,(tx,ty,tw,18)))
        if matches:
            score,feet,center,bbox,tagbox=matches[0]
            if any(score-m[0]<.08 and math.dist(feet,m[1])>16 for m in matches[1:]):
                self.pending=None
                return dict(found=False,reason="同名候选分差不足",score=score)
            offset=(st.x-feet[0],st.y-feet[1])
            def agrees(prev):
                return prev and 0<t-prev[0]<=.25 and math.dist(offset,prev[1])<=24+360*(t-prev[0])
            stable=agrees(self.pending) or agrees(self.last)
            self.pending=(t,offset)
            if stable:
                self.last=(t,offset,feet,gray)
                self.body=None
                self.edge_ref=(t,offset) if min(feet[0],w-feet[0])<170 else None
                # 仅保留已对齐本人脚底的方向，禁止从绳上的其他角色继承朝向。
                faces={d for x,y,bw,bh,conf,d in boxes[:8] if d in ("left","right")
                       and conf>=.5 and abs(x+bw/2-feet[0])<24 and abs(y+bh-feet[1])<24}
                return dict(found=True,source="名牌+黄点复核",score=score,feet=feet,center=center,
                            bbox=bbox,tag_box=(tagbox[0]+tw//2-21,tagbox[1],42,18),facing=next(iter(faces)) if len(faces)==1 else None,candidates71=self.count)
            if base.get("found") and math.dist(base["feet"],feet)>42:
                return dict(found=False,reason="候选位置跳变，等待复核",score=score)
        else:
            self.pending=None
        # 镜头到达地图边沿，经验弹字可能盖住名牌。用最近一次名牌的固定镜头偏移，
        # 只接受连续两帧同侧唯一站立框；新的身体框不得延长名牌有效期。
        ref=self.edge_ref
        if not matches and ref and 0<t-ref[0]<=5.0:
            # 3秒后仅允许连续已有的边缘轨迹，不可重启、不可续期。
            extended=t-ref[0]>3.0
            px,py=st.x-ref[1][0],st.y-ref[1][1]
            aligned=[]
            for x,y,bw,bh,conf,face in boxes:
                feet=(round(x+bw/2),round(y+bh))
                if (face in ("left","right") and conf>=.62 and 20<=bw<=96 and 35<=bh<=104
                        and min(feet[0],w-feet[0])<=144 and abs(feet[0]-px)<=48
                        and abs(feet[1]-py)<=30 and plausible(st,md,frame.shape,feet)):
                    aligned.append((feet,face,conf,(x,y,bw,bh)))
            old,self.body=self.body,None
            if len(aligned)==1:
                feet,face,score,box=aligned[0]
                if extended and (not old or not 0<t-old[0]<=.18 or math.dist(feet,old[1])>24
                        or score<.82 or math.dist(feet,(px,py))>26 or base.get("reason")):
                    return dict(found=False,score=0.,reason="边缘轨迹未连续确认")
                self.body=(t,feet)
                if old and 0<t-old[0]<=.24 and math.dist(feet,old[1])<24+300*(t-old[0]):
                    return dict(found=True,source="边缘双帧复核",score=score,feet=feet,
                                center=(feet[0],round(feet[1]-box[3]/2)),bbox=box,tag_box=None,
                                facing=face,candidates71=self.count)
        else:
            self.body=None
        if base.get("found") and not plausible(st,md,frame.shape,base["feet"]):
            return dict(found=False,reason="人物超出镜头可行区",score=0.)
        if self.last and 0<t-self.last[0]<=.25:
            guess=flow(self.last[3],gray,self.last[2])
            if guess and plausible(st,md,frame.shape,guess):
                self.hint=guess
                if base.get("found") and math.dist(base["feet"],guess)>60:
                    return dict(found=False,reason="遮挡后候选跳变",score=0.)
        return base
