"""Read-only local HUD sampling. No game commands or configuration writes."""
import re
import time
import threading
import logging
import cv2
import numpy as np
import 界面组件.状态显示 as astra_hud


def clean_map_title(value):
    # Only repair the numbered East Rocky Mountain series. Never infer from the route.
    import unicodedata
    text = unicodedata.normalize('NFKC', value)
    match = re.fullmatch(r'(东部岩山[IVXivx]+)[一-鿿]{1,2}', text)
    if not match:
        return value
    from 地图与寻路.地图名称 import _official_names, _load
    def key(name):
        return ''.join(unicodedata.normalize('NFKC', name).split()).casefold()
    candidate = match[1].upper()
    found = False
    for row in _official_names().values():
        if not isinstance(row, (list, tuple)) or len(row)<2 or not isinstance(row[1], str):
            continue
        if '东部岩山' not in row[1]:
            continue
        if key(row[1]) == key(text):
            return value
        found |= key(row[1]) == key(candidate)
    if found and not any(key(alias)==key(text) for alias in _load().values() if isinstance(alias,str)):
        return candidate
    return value


class Reader:
    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        self.ocr = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)

    def text(self, crop, limit=.88, factor=4):
        if not crop.size:
            return ''
        enlarged = cv2.resize(crop, None, fx=factor, fy=factor)
        result, _ = self.ocr(enlarged, use_det=False, use_cls=False)
        if result and result[0][1] >= limit:
            return result[0][0].replace(' ', '')
        return ''

    def read(self, f):
        if f is None or min(f.shape[:2]) < 240:
            return {}
        H,W = f.shape[:2]
        b,g,r = cv2.split(f[-65:,:180])
        orange = ((r>170)&(g>65)&(b<110)).astype('uint8')
        boxes = [cv2.boundingRect(c) for c in cv2.findContours(orange,0,2)[0]]
        badge = next(((x,y,w,h) for x,y,w,h in boxes if 30<x<115 and 8<=h<=28
                      and 0.7<w/h<3 and abs(65-y-1.85*h)<5),None)
        if not badge:
            return {}
        x,y,w,h = badge
        scale = min((W/1366,W/1280,W/1024,W/800,1.), key=lambda s:abs(x-49*s)+abs(h-13*s))
        if abs(x-49*scale)>4:
            return {}
        def roi(left,top,width,height,trim=True):
            a,b,c,d = (round(z*scale/1.28) for z in (left,top,width,height))
            block = f[b:b+d,a:a+c]
            if trim and block.size:
                cols = np.flatnonzero((block.min(2)>135).any(0))
                if len(cols):
                    block = block[:,:cols[-1]+5]
            return block

        level = astra_hud.level(f)
        if not level:
            digits = self.text(cv2.cvtColor(np.where(b[y:y+h,x:x+w]>135,0,255).astype('uint8'),cv2.COLOR_GRAY2BGR),.92,5)
            if digits.isdigit() and digits.isascii() and 1<=int(digits)<=300:
                level = int(digits)
        out = {'level':level}
        # Locate the start of the red track when the HUD shifts horizontally.
        low = f[-round(19*scale):-round(7*scale)]
        red = cv2.inRange(low,(0,0,120),(100,85,255))
        runs = np.flatnonzero(red.mean(0)>90)
        runs = runs[(runs>W*.22)&(runs<W*.53)]
        offset = round(runs[0]*1.28/scale)-596 if len(runs) else 0
        if abs(offset)<4:
            offset = 0
        # Use each coloured track's own start. Their spacing changes with the HUD.
        blue=cv2.inRange(low,(125,45,0),(255,225,98))
        blues=np.flatnonzero(blue.mean(0)>90)
        blues=blues[(blues>W*.32)&(blues<W*.70)]
        start=int(runs[0]) if len(runs) else None
        second=next((int(x) for x in blues if start is not None and 115*scale<x-start<221*scale),None)
        for key,left in [('HP',623+offset),('MP',841+offset)]:
            if second is not None:
                anchor=start if key=='HP' else second
                left=round(anchor*1.28/scale)+(24 if key=='HP' else 27)
            value = self.text(roi(left,-47,166 if second is not None else 180,18))
            pair = re.fullmatch(r'\[?(\d{1,7})/(\d{1,7})\]?',value)
            if pair:
                n,total = map(int,pair.groups())
                if 0<=n<=total and total:
                    out[key] = (n/total,f'{n}/{total}  {n/total:.1%}')
        exp = re.fullmatch(r'(\d{1,14})[\[|](\d{1,3}(?:\.\d{1,2})?)%\]?',self.text(roi(1070+offset,-47,171,18)))
        if exp and float(exp[2])<=100:
            out['EXP'] = (float(exp[2])/100,f'{exp[1]}  {exp[2]}%')
        from 视觉识别.经验识别 import ExpReader
        if not hasattr(self,'native85'):self.native85=ExpReader()
        native=self.native85.read(f)
        if native.ok and native.exp is not None:
            out['EXP']=(native.pct/100,f'{native.exp}  {native.pct:.2f}%')
        elif second is not None and abs((second-start)-170*scale)>6*scale:
            # A cropped suffix can itself look like a valid number.
            out.pop('EXP',None)
        for key,y,height in [('job',-43,17),('name',-26,18)]:
            value = self.text(roi(136,y,150,height))
            if re.fullmatch(r'[\w·]{1,14}',value):
                out[key] = value
        title = roi(60,55,174,21,False)
        readings = [self.text(title,.76,k) for k in (3,4,5)]
        for value in readings:
            if readings.count(value)>=2 and re.fullmatch(r'[\w·\-()（）:：]{2,20}',value):
                out['map'] = clean_map_title(value)
                break
        return out


class Monitor:
    def __init__(self):
        self.reader = self.task = self.source = None
        self.result = (None,0,{})
        self.retry = 0

    def poll(self,frame,source,stamp):
        now = time.monotonic()
        if frame is None or now-stamp>2:
            source = None
        if self.source != source:
            self.result = (None,0,{})
            self.source = source
            self.ticket = object()
        if source is None:
            return {}
        if now>=self.retry and stamp>self.result[1] and not (self.task and self.task.is_alive()):
            self.task = threading.Thread(target=self.sample,args=(frame,stamp,self.ticket),daemon=True)
            self.task.start()
        token,when,data = self.result
        return data if token is self.ticket and now-when<2 else {}

    def sample(self,frame,stamp,ticket):
        try:
            if self.reader is None:
                self.reader = Reader()
            data = self.reader.read(frame)
            data["_stamp60"]=stamp
            prev,_,old=self.result
            if (prev is ticket and data.get('level') and data.get('level')==old.get('level')
                    and data.get('name')==old.get('name') and data.get('map')==old.get('map')):
                for k in ('HP','MP','EXP'):
                    when=old.get('_read'+k,old.get('_stamp60',0))
                    if k not in data and k in old and 0<stamp-when<=1.3:
                        data[k]=old[k]
                        data['_read'+k]=when
                        data.setdefault('_cached85',[]).append(k)
        except Exception:
            logging.exception('角色状态读取失败')
            self.retry = time.monotonic()+10
            data = {}
        if self.ticket is ticket:
            self.result = (ticket,stamp,data)


def draw(data,configured,role,portrait,location,bars,*,scale=1.):
    from PIL import Image, ImageTk
    role.config(text="{}   {}   Lv.{}".format(data.get('name') or '未知角色',data.get('job') or '职业未知',data.get('level') or '—'))
    current = data.get('map')
    mismatch = data.get("checked60",current and configured and current != configured)
    location.config(text=(f'⚠ 当前 {current}  /  配置 {configured}' if mismatch else '当前地图  '+(current or '未知')),
                    fg='#ffad58' if mismatch else '#95c8cc',wraplength=max(210,bars.winfo_width()-10))
    import 界面组件.状态徽标 as badges60
    job=badges60.resolve(data.get("badge")).name if data.get("badge") else None
    if job and getattr(portrait,"icon60",None)!=job:
        photo=ImageTk.PhotoImage(badges60.sprite(job),master=portrait)
        portrait.config(image=photo,width=44,text="")
        portrait.photo=photo
        portrait.icon60=job
    bars.delete('all')
    width = bars.winfo_width()
    start = round(35*scale)
    end = max(start+4,width-round(114*scale))
    for i,(key,color) in enumerate([('HP','#F48289'),('MP','#80BBFF'),('EXP','#6BDDB1')]):
        y = round((11+i*21)*scale)
        ratio,value = data.get(key,(0,'未知'))
        if key in data.get('_cached85',()):value='≈'+value
        from tkinter import Canvas
        if isinstance(bars,Canvas):
            length=bars.tk.call('font','measure','Consolas 9',str(value))
            end=max(start+4,width-max(round(62*scale),int(length)+10))
        bars.create_text(2,y,text=key,fill='#F6F6FA',anchor='w',font=('Consolas',9,'bold'))
        bars.create_rectangle(start,y-4,end,y+4,fill='#41444D',outline='')
        if ratio:
            bars.create_rectangle(start,y-4,start+max(0,min(1,ratio))*(end-start),y+4,fill=color,outline='')
        bars.create_text(width-1,y,text=value,fill='#F6F6FA',anchor='e',font=('Consolas',9))
