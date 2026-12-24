"""Current-frame name verification when guild or body is obscured."""
from 配置与维护 import 目录布局 as _layout
import cv2
import math
from 视觉识别.人物定位 import HUD_CUT

def grounded(st):
    return (st.ok and st.pid is not None and not st.on_ladder and
            getattr(st,'scroll_trusted',True) and st.x is not None and st.y is not None)

class Recovery:
    def __init__(self):
        self.prev=None
        self.since=None
        self.last_reset=-math.inf
        self.last_shot=-math.inf
        self.shots=0

    def stalled(self,t,good):
        if good:
            self.since=None
            return False
        if self.since is None:self.since=t
        if t-self.since<3 or t-self.last_reset<3:return False
        self.last_reset=t
        self.prev=None
        return True

    def check(self,frame,st,md,loc,t):
        prev,self.prev=self.prev,None
        if not grounded(st) or not getattr(loc,'tag',None):return
        h,w=frame.shape[:2]
        tag=loc.tag.gray
        th,tw=tag.shape
        if not (56<=th<=68 and 64<=tw<=106):return
        glyph=tag[:18,tw//2-21:tw//2+21]
        if glyph.std()<28:return
        wx,wy=st.x+md.center_x,st.y+md.center_y
        # Only search feasible camera offsets, excluding chat and HUD.
        x0=max(0,int(wx-max(0,md.world_w-w)-100))
        x1=min(w,int(wx+100))
        y0=max(0,int(wy-max(0,md.world_h-h)-80))
        y1=min(int(h*HUD_CUT),int(wy+110))
        if x1-x0<42 or y1-y0<18:return
        gray=cv2.cvtColor(frame[y0:y1,x0:x1,:3],cv2.COLOR_BGR2GRAY)
        scores=cv2.matchTemplate(gray,glyph,cv2.TM_CCOEFF_NORMED)
        _,score,_,(x,y)=cv2.minMaxLoc(scores)
        if score<.81:return
        scores[max(0,y-6):y+7,max(0,x-10):x+11]=0
        if scores.max()>score-.10:return
        tx,ty=x+x0+21-tw//2,y+y0
        feet,center,bbox=loc._from_tag(tx,ty,tw,th)
        if tx<0 or tx+tw>w or center[1]<0:return
        offset=(st.x-feet[0],st.y-feet[1])
        self.prev=(t,st.pid,offset)
        if not prev or prev[1]!=st.pid or not 0<t-prev[0]<=.35:return
        if math.dist(offset,prev[2])>18+360*(t-prev[0]):return
        return dict(found=True,source='名字与小地图复核',score=score,feet=feet,
                    center=center,bbox=bbox,tag_box=(tx,ty,tw,18),facing=None)

    def snapshot(self,frame,t,root):
        if self.shots>=4 or t-self.last_shot<45:return
        import threading,time
        from pathlib import Path
        self.shots+=1
        self.last_shot=t
        path=_layout.locate(Path(root)/'日志')/'停顿复核'/time.strftime('定位_%Y%m%d_%H%M%S.jpg')
        def save():
            try:
                path.parent.mkdir(parents=True,exist_ok=True)
                cv2.imencode('.jpg',frame)[1].tofile(str(path))
            except (OSError,cv2.error):pass
        threading.Thread(target=save,daemon=True).start()

class Idle:
    def __init__(self):
        self.base=None
    def due(self,st,t,busy):
        if busy or not grounded(st):
            self.base=None
            return False
        if self.base:
            pid,x,start=self.base
            if pid==st.pid and abs(st.x-x)<8 and start<=t:
                if t-start<3:return False
                self.base=(pid,st.x,t)
                return True
        self.base=(st.pid,st.x,t)
        return False
