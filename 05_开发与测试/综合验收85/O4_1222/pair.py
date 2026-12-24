import sys,time,json,hashlib,threading,tkinter as tk
from pathlib import Path
from types import SimpleNamespace as NS
from concurrent.futures import ThreadPoolExecutor
import numpy as np, cv2
from PIL import ImageTk,Image
sys.path.insert(0,str(Path.cwd()))
from 主窗口与设置.画面预览 import ViewMixin
from 界面组件 import 预览性能 as perf
d=Path(__file__).parent
clock=time.perf_counter
root=tk.Tk();root.withdraw()
def make(cls=ViewMixin):
 v=cls();v.canvas=tk.Canvas(root);v.pip=None;v._painted=None;v._closing=True
 v.latest_lock=threading.Lock();v.latest=None;v.bot_obj=None;v.player_det=True
 v._player_for_preview=lambda f:dict(found=False);v._detector_info=lambda:''
 v._view_opt=dict(visible=True,target='home',size=(960,540),crop=False,plat=False,ladder=False,mobs=False,range=False,topo=False,fps=30)
 return v
def stats(vals):
 return [len(vals)]+np.percentile(vals,[50,95,99,100]).round(4).tolist()
rng=np.random.default_rng(85)
frames=[rng.integers(256,size=(1080,1920,3),dtype=np.uint8) for i in range(4)]
state=NS(box=(20,30,120,90),dot=(70,40),ok=False,grab='offline')
def micro():
 f=frames[0];buf=np.empty_like(f);img=perf.preview_image(f,(960,540))
 c=tk.Canvas(root);photo=ImageTk.PhotoImage(img);idx=c.create_image(0,0,image=photo)
 def new():
  p=ImageTk.PhotoImage(img);c.itemconfigure(idx,image=p);c.photo=p
 def paste():
  photo.paste(img)
 for name,fn in [('copy',f.copy),('copyto',lambda:np.copyto(buf,f)),('resize',lambda:perf.preview_image(f,(960,540))),('new',new),('paste',paste)]:
  if name=='paste':c.itemconfigure(idx,image=photo)
  times=[]
  for i in range(85):
   t=clock();fn();times.append((clock()-t)*1000)
  print(name,stats(times[5:]))
def run(cls=ViewMixin):
 results={}
 with ThreadPoolExecutor(1) as pool:
  for mode,size in [('纯画面',(960,540)),('叠加',(960,540)),('全尺寸',(1920,1080)),('小窗',(420,236))]:
   v=make(cls);opt=v._view_opt;opt['size']=size
   rows={k:[] for k in ['compose','paint','chain']};hashes=[]
   def worker(f):
    start=clock();out=v._compose(dict(opt,rgb85=True,snapshot62=(f,state if mode!='纯画面' else None)))
    return out,(clock()-start)*1000
   for i in range(44):
    f=frames[i%4];t=clock()
    out,dt=pool.submit(worker,f).result(timeout=3)
    v._render_out=out;t1=clock();v._paint();t2=clock()
    assert v._paint_n==i+1
    if i>=4:
     for k,val in zip(rows,[dt,(t2-t1)*1000,(t2-t)*1000]):rows[k].append(val)
    if i>=40:
     pixels=ImageTk.getimage(v._photo).tobytes()
     assert pixels==out['img'].convert('RGBA').tobytes()
     hashes.append(hashlib.sha256(pixels).hexdigest())
   results[mode]={k:stats(x) for k,x in rows.items()};results[mode]['hashes']=hashes
   v.canvas.destroy()
 return results
if __name__=='__main__':
 micro()
 z=run()
 for k,v in z.items():print(k,v['compose'],v['paint'],v['chain'])
 (d/(sys.argv[1]+'.json')).write_text(json.dumps(z,ensure_ascii=False,indent=2),'utf8')
 root.destroy()

