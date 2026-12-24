"""会员杂货店识别。所有偏移均相对已识别的面板控件。"""
from 配置与维护 import 目录布局 as _layout
import time, sys, ctypes
from ctypes import wintypes as wt
from pathlib import Path
import cv2
import numpy as np

with np.load(_layout.locate(Path(getattr(sys,'_MEIPASS',Path(__file__).parent.parent))/'ammo_features.npz')) as data:
    T = dict(data)


def _member_visible(frame, x, y, scale, score):
    """只在原模板候选处复核枫叶，不用固定坐标或单独颜色选点。"""
    t = cv2.resize(T['member'], None, fx=scale, fy=scale)
    h, w = t.shape
    top, left = y - h // 2, x - w // 2
    crop = frame[top:top+h, left:left+w]
    if crop.shape[:2] != t.shape:
        return False
    colors = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(colors, (4, 90, 155), (27, 255, 255))
    if not .17 <= cv2.countNonZero(orange) / orange.size <= .52:
        return False
    if score > .79:
        return True
    # 透明侧栏后方亮暗不一，灰度得分可能偏低。保留同一中心、尺度，
    # 分别要求绿/蓝通道形状、平滑轮廓及左侧折叠箭头四重证据。
    def corr(a, b):
        return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])
    if not (corr(crop[:, :, 1], t) > .81 and corr(crop[:, :, 0], t) > .81):
        return False
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    if not corr(cv2.GaussianBlur(gray,(3,3),0), cv2.GaussianBlur(t,(3,3),0)) > .84:
        return False
    cx, rx, ry = x-round(78*scale), round(9*scale), round(11*scale)
    if cx < rx or y < ry:
        return False
    side = frame[y-ry:y+ry, cx-rx:cx+rx]
    cyan = cv2.inRange(cv2.cvtColor(side, cv2.COLOR_BGR2HSV), (80,70,125), (115,255,255))
    rows, cols = np.nonzero(cyan)
    if not .035 <= len(cols) / cyan.size <= .24:
        return False
    upper = cols[rows < ry*.75]
    mid = cols[(rows >= ry*.75) & (rows < ry*1.25)]
    lower = cols[rows >= ry*1.25]
    return (min(map(len, (upper, mid, lower))) >= 2 and
            min(upper.mean(), lower.mean()) > mid.mean()+scale)


def _checked_point(state, action, point):
    target = state.get(action)
    if target is None:
        detail = "当前画面无可确认控件" if not state else "界面已切换，未找到目标控件"
        raise RuntimeError(f"补给复核失败：{detail}，已取消操作")
    if not isinstance(point, (tuple, list)) or len(point) != 2 or any(type(n) is not int for n in point):
        raise RuntimeError("补给复核失败：参考点无效，已取消操作")
    delta = max(abs(a-b) for a,b in zip(target,point))
    if delta > 4:
        raise RuntimeError(f"补给复核失败：控件偏移 {delta} 像素，已取消操作")
    return target


def _collapsed_entry(frame):
    # 透明背景改变灰度相关性，独立校验蓝色右箭头和相邻黄色喇叭。
    h,w=frame.shape[:2]
    y0=int(h*.28)
    hsv=cv2.cvtColor(frame[y0:int(h*.72),:min(w,180)],cv2.COLOR_BGR2HSV)
    mask=cv2.inRange(hsv,(80,75,120),(115,255,255))
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask)
    hits=[]
    for k,(x,y,b,a,n) in enumerate(stats[1:],1):
        if not (9<=a<=17 and .35*a<=b<=.88*a and .25*a*b<=n<=.72*a*b):continue
        rows,cols=np.nonzero(labels[y:y+a,x:x+b]==k)
        mid=cols[(rows>=.38*a)&(rows<.63*a)]
        if not len(mid) or mid.mean()<.57*(b-1):continue
        if max(cols[rows<a*.24].mean(),cols[rows>=a*.76].mean())>mid.mean()-.30*b:continue
        cx,cy=int(x+b//2),int(y+a//2)
        r=int(round(16*a/12))
        left=cx-round(30*a/12)
        if left<r or cy<r or cy+r>len(mask):continue
        horn=hsv[cy-r:cy+r,left-r:left+r]
        yellow=cv2.inRange(horn,(17,110,145),(38,255,255))
        if not .09<(yellow>0).mean()<.37:continue
        if (horn[:,:,1]<55).mean()<.12:continue
        hits.append((cx,cy+y0))
    return hits[0] if len(hits)==1 else None


def inspect(frame,progress=False):
    if frame is None or frame.ndim != 3 or frame.shape[2] != 3 or not frame.size:
        return {}
    g=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
    h,w=g.shape
    def find(key,area,scales):
        x,y,u,v=map(round,area)
        x,y=max(x,0),max(y,0)
        roi=g[y:v,x:u]
        best=(0,0,0,1)
        for s in scales:
            t=cv2.resize(T[key],None,fx=s,fy=s)
            a,b=t.shape
            if a>roi.shape[0] or b>roi.shape[1]: continue
            _,score,_,(i,j)=cv2.minMaxLoc(cv2.matchTemplate(roi,t,cv2.TM_CCOEFF_NORMED))
            if score>best[0]: best=(score,x+i+b//2,y+j+a//2,s)
        return best
    scales=(1,1.09,1.08,1.1,1.05,1.125,1.15,.95,.9,1.2)
    # 先在居中商店标题区定位；自定义位置、缩放或弱匹配回退全图。
    score,x,y,s=find('exit',(w*.5-145,h*.5-215,w*.5+75,h*.5-65),scales) if w>=520 and h>=460 else (0,0,0,1)
    if score<.82:
        score,x,y,s=find('exit',(0,0,w,h*.7),scales)
    if score>.68:
        def near(name,i,j,dy=7):
            a,b=T[name].shape
            return find(name,(x+(i-b/2-8)*s,y+(j-a/2-dy)*s,
                              x+(i+b/2+8)*s,y+(j+a/2+dy)*s),scales)
        if near('sell',210,0)[0]<.68: return {}
        base={'exit':(x,y)}
        _,i,j,_=near('active',99,75)
        red=frame[j-6:j+6,i-14:i+14].mean((0,1))
        if red[2]-red[0]<22:
            z,i,j,_=near('tab',99,75)
            return dict(base,tab=(i,j)) if z>.72 else {}
        if near('active',99,75)[0]<.55: return {}
        z,i,j,_=near('charge',213,183,81)
        prompt=near('prompt',37,115)[0]>.73
        buttons=near('confirm',110,167)[0]>.72
        if prompt!=buttons:return {}
        if prompt:
            return {'confirm':(i,j)} if z>.74 else {}
        if z>.76: base['charge']=(i,j)
        # 只定位消耗栏最右侧的小箭头，避免滚轮被游戏忽略。
        arrows={}
        for key,offset in (("up",100),("down",266)):
            ax,ay=round(x+238*s),round(y+offset*s)
            r=round(5*s)
            patch=frame[ay-r:ay+r+1,ax-r:ax+r+1].astype(float)
            if patch.shape[:2]!=(2*r+1,2*r+1):continue
            if (patch[:,:,0]-patch[:,:,2]>35).mean()>=.28:
                arrows[key]=(ax,ay)
        if not arrows:
            return {}
        # 当游戏手形遮住一个箭头，必须从另一端、滑槽和滑块共同确认。
        obscured=len(arrows)==1
        for key,offset in (("up",100),("down",266)):
            arrows.setdefault(key,(round(x+238*s),round(y+offset*s)))
        ax=arrows["up"][0]
        top=arrows["up"][1]+round(7*s)
        bottom=arrows["down"][1]-round(6*s)
        bar=frame[top:bottom,ax-3:ax+3].astype(float)
        thumb=np.where((bar[:,:,0]-bar[:,:,2]).mean(1)>40)[0]
        if obscured:
            if len(thumb)<5 or len(bar)<50:return {}
            neutral=(bar.max(axis=2)-bar.min(axis=2)<25)&(bar.min(axis=2)>180)
            if neutral.mean()<.35:return {}
        if len(thumb)>3:
            for key,dist in [('up',thumb[0]),('down',len(bar)-1-thumb[-1])]:
                if dist>max(4,round(5*s)):base[key]=arrows[key]
        if progress:
            icons=frame[top:bottom,round(x+46*s):round(x+130*s)]
            base['_list']=cv2.resize(cv2.cvtColor(icons,cv2.COLOR_BGR2GRAY),(56,100),interpolation=cv2.INTER_AREA)
            base['_thumb']=int(thumb[0]) if len(thumb)>3 else None
            base['_score']=round(z,2)
            base['_scale']=float(s)
        return base
    z,i,j,s=find('store',(0,h*.35,w*.8,h),scales)
    if z>.73:
        a,k,l,_=find('open',(i+77*s,j-20*s,i+157*s,j+20*s),scales)
        if a>.74 and find('vip',(i-90*s,j-340*s,i+40*s,j-280*s),scales)[0]>.7:
            return {'open':(k,l)}
        return {}
    area=(0,h*.2,w*.26,h*.8)
    z,i,j,s=find('member',area,scales)
    member=_member_visible(frame,i,j,s,z)
    e,ex,ey,_=find('expand',area,scales)
    if e>.79:
        return {} if member else {'expand':(ex,ey)}
    if member:return {'member':(i,j)}
    arrow=_collapsed_entry(frame)
    if arrow:return {'expand':arrow}
    # 浅色侧栏需要枫叶、蘑菇和收起箭头同时在位。
    if 'pale_leaf' in T:
        score,x,y,s=find('pale_leaf',area,scales)
        if score>.72:
            for key,dx in [('side_mush',51),('side_arrow',86)]:
                r=round(T[key].shape[0]*s/2)+4
                cx=x-round(dx*s)
                if cx<r or find(key,(cx-r,y-r,cx+r,y+r),(s,))[0]<.72:return {}
            r=round(14*s)
            hsv=cv2.cvtColor(frame[y-r:y+r,x-r:x+r],cv2.COLOR_BGR2HSV)
            if (cv2.inRange(hsv,(4,40,155),(28,255,255))>0).mean()>.22:
                return {'member':(x,y)}
    return {}


def cursor_path(start,end):
    """三次曲线，末端收敛到像素中心。"""
    import math,random
    x,y=start
    dx,dy=end[0]-x,end[1]-y
    length=math.hypot(dx,dy)
    if not length:return
    duration=min(.64,.09+length/2400)
    steps=max(8,math.ceil(duration*100),math.ceil(length/20))
    bend=random.uniform(-1,1)*min(44,length*.09)
    nx,ny=-dy/length,dx/length
    c1,c2=bend,bend*random.uniform(.3,.85)
    jitter=0.
    for i in range(1,steps+1):
        u=i/steps
        t=1-(1-u)**2
        jitter=.7*jitter+.3*random.uniform(-1,1)
        offset=3*t*(1-t)*((1-t)*c1+t*c2)+4*t*(1-t)*jitter*min(1.4,length/100)
        yield duration*u,(round(x+dx*t+nx*offset),round(y+dy*t+ny*offset))


def move_cursor(user,hwnd,end,abort):
    cur=wt.POINT()
    def position():
        if not user.GetCursorPos(ctypes.byref(cur)):
            raise RuntimeError("无法读取鼠标位置")
        return cur.x,cur.y
    previous=position()
    start=time.monotonic()
    for at,point in cursor_path(previous,end):
        time.sleep(max(0,start+at-time.monotonic()))
        if abort() or user.GetForegroundWindow()!=hwnd or position()!=previous:
            raise RuntimeError("鼠标被接管、暂停或游戏失焦，已取消点击")
        if point!=previous and not user.SetCursorPos(*point):
            raise RuntimeError("无法移动鼠标")
        previous=point


def perform(grabber,kb,action,point,abort=lambda:False):
    user=ctypes.windll.user32
    hwnd=grabber.resolve()
    if not hwnd or user.GetForegroundWindow()!=hwnd: raise RuntimeError('游戏窗口需要在游戏机前台')
    frame=grabber.grab()
    if frame is None:
        raise RuntimeError('补给复核失败：未取得新画面，已取消操作')
    state=inspect(frame)
    if action in ("member","expand") and not state:
        for _ in range(2):
            if abort() or user.GetForegroundWindow()!=hwnd or grabber.resolve()!=hwnd:
                raise RuntimeError("游戏焦点变化")
            time.sleep(.09)
            state=inspect(grabber.grab())
            if state: break
    target=_checked_point(state,action,point)
    rect=wt.RECT()
    if not user.GetClientRect(hwnd,ctypes.byref(rect)): raise RuntimeError('无法读取窗口')
    h,w=frame.shape[:2]
    p=wt.POINT(round(target[0]*rect.right/w),round(target[1]*rect.bottom/h))
    if not user.ClientToScreen(hwnd,ctypes.byref(p)) or user.WindowFromPoint(p)!=hwnd or abort():
        raise RuntimeError('游戏被遮挡或暂停')
    if user.GetForegroundWindow()!=hwnd: raise RuntimeError('焦点变化')
    if action=='confirm':
        kb.tap('enter',.06)
        return
    move_cursor(user,hwnd,(p.x,p.y),abort)
    time.sleep(.035)
    check=wt.POINT(round(target[0]*rect.right/w),round(target[1]*rect.bottom/h))
    if (not user.ClientToScreen(hwnd,ctypes.byref(check)) or (check.x,check.y)!=(p.x,p.y)
            or user.WindowFromPoint(p)!=hwnd):
        raise RuntimeError("游戏窗口移动或被遮挡，取消点击")
    cur=wt.POINT()
    if abort() or not user.GetCursorPos(ctypes.byref(cur)) or (cur.x,cur.y)!=(p.x,p.y) or user.GetForegroundWindow()!=hwnd:
        raise RuntimeError('鼠标被移动或失焦')
    try:
        user.mouse_event(2,0,0,0,0)
        time.sleep(.055)
    finally: user.mouse_event(4,0,0,0,0)
    if action in ("down","up","charge"):
        # 移到右侧空白，避免遮住下一帧的箭头、滑块或充值选项。
        park=wt.POINT(p.x+round(64*rect.right/w),p.y)
        if (user.GetForegroundWindow()==hwnd and user.WindowFromPoint(park)==hwnd
                and user.GetCursorPos(ctypes.byref(cur)) and (cur.x,cur.y)==(p.x,p.y) and not abort()):
            move_cursor(user,hwnd,(park.x,park.y),abort)
