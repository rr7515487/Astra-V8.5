"""原尺寸 HUD 等级识别。未知字形保留待识别。"""
import numpy as np
import cv2

DIGITS=np.array([[62,99,99,99,99,99,62],[12,28,12,12,12,12,12],
 [62,99,3,30,48,96,127],[62,99,3,30,3,99,62],[6,14,30,54,102,127,6],
 [127,96,96,126,3,99,62],[62,99,96,126,99,99,62],[127,3,6,12,24,24,24],
 [62,99,99,62,99,99,62],[62,99,99,63,3,99,62]])
GLYPHS=(DIGITS[:,:,None] & (1<<np.arange(6,-1,-1)))!=0


def level(frame):
    if frame is None or min(frame.shape[:2])<120:return None
    b,g,r=cv2.split(frame[-42:,:100,:3])
    orange=(r>180)&(g>70)&(b<110)
    white=(b>150)&(r>190)&(g>180)
    for y in range(10,30):
        cols=np.flatnonzero(orange[y,32:90])
        if not len(cols):continue
        x=int(cols[0])+32
        if orange[y:y+13,x:x+11].sum()<73 or orange[y-1,x:x+11].sum()>3:continue
        line=white[y+3:y+10]
        runs=np.diff(np.r_[False,line[:,x:x+36].any(axis=0),False].astype(int))
        digits=[]
        for a,z in zip(np.where(runs==1)[0],np.where(runs==-1)[0]):
            if a>=34 or orange[y:y+13,x+a:x+z].sum()<3:break
            if not 3<=z-a<=7:return None
            part=line[:,x+a:x+z]
            distance=min((int(np.count_nonzero(GLYPHS[i]!=np.pad(part,((0,0),(k,7-(z-a)-k))))),i)
                         for i in range(10) for k in range(8-(z-a)))
            if distance[0]>4:return None
            digits.append(str(distance[1]))
        value=int(''.join(digits) or '0')
        if 1<=value<=300:return value
    return None


def job(profile,custom):
    if custom.strip():return custom.strip()
    from 数据与分析.职业目录 import infer_name
    exact=infer_name(profile)
    if exact:return exact
    name=str(profile).split('-')[0].strip()
    for key in ('龙骑士','龙骑','勇士','祭司','冰雷','火毒','牧师','骑士','标飞','刀飞','猎人','弓箭手','战士','法师'):
        if name.startswith(key):return '龙骑士' if key=='龙骑' else key
    return '职业待设置'
