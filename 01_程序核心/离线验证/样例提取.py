
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from pathlib import Path
import cv2,numpy as np,json
v=cv2.VideoCapture(str(Path.home()/'Documents/Cap 2026-12-18 at 01.00.29.mp4'))
assert v.isOpened()
v.set(0,93000)
f=cv2.cvtColor(v.read()[1],cv2.COLOR_BGR2GRAY)
name=f[708:723,751:785];ladder=f[269:325,1030:1080]
head=f[642:687,904:947]
v.set(1,0)
def match(a,t):return cv2.minMaxLoc(cv2.matchTemplate(a,t,cv2.TM_CCOEFF_NORMED))[1::2]
out=[]
for i in range(int(v.get(7))):
 if not v.grab():break
 if i%6:continue
 frame=v.retrieve()[1]
 s,(x,y)=match(cv2.cvtColor(frame[688:745,326:1590],cv2.COLOR_BGR2GRAY),name)
 if s<.8:continue
 u=x+343
 q,(l,_)=match(cv2.cvtColor(frame[255:350,615:1300],cv2.COLOR_BGR2GRAY),ladder)
 if q<.85:continue
 world=307+u-(l+640)
 left=max(326,u-245)
 roi=cv2.cvtColor(frame[618:710,left:min(1590,u+245)],cv2.COLOR_BGR2GRAY)
 xs=[]
 for t in [head,cv2.flip(head,1)]:
    m=cv2.matchTemplate(roi,t,cv2.TM_CCOEFF_NORMED)
    for b,a in np.argwhere((m>.68)&(m==cv2.dilate(m,np.ones((9,9),np.uint8)))):
        dx=int(a)+left+21-u
        if all(abs(dx-k)>36 for k in xs):xs.append(dx)
 if abs(i/v.get(5)-93)>.5:out.append([round(i/v.get(5)*10),world,xs])

v.release()
root=Path(__file__).resolve().parent.parent.parent.parent/'Astra_离线模拟器'/'P1无双枪'
old=json.loads((root/'手动观测.json').read_text('utf8'))
print('manual samples',len(out),'equal',old==out)
if old!=out:raise ValueError('manual observation mismatch')
with _layout.locate(Path('audit85/samples.jsonl')).open('w',encoding='utf8') as stream:
    for source,rows in [('manual',out),('auto',json.loads((root/'录像观测.json').read_text('utf8')))]:
        for tick,x,dx in rows:
            row=dict(source=source,time_ms=tick*100,x=x,relative_x=dx,action_label=None)
            print(json.dumps(row),file=stream)
