import sys,time,json,threading,tkinter as tk,statistics
from types import SimpleNamespace as N
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from 主窗口与设置 import 统计页面 as page
from 配置与维护 import 运行状态 as rt
d=Path(__file__).parent
def make(root,cls=page.StatsMixin):
 a=cls();a.root=root;a.mode='bot';a._source_epoch=9;a.session_start=time.time()-120;a.total_sec=10
 a.bot_obj=N(stats={'rounds':55,'home':3,'loot':4,'recover':7},motion=N(paused=False,manual_takeover=False,nav_preview=(1,),nav_stats='R2'),next_loot=time.time()+60,_full_patrol_route=[1,3,5],_full_patrol_index=1)
 a.engine=threading.current_thread();a._observed_arrival=(a.engine,time.monotonic());a._drops_today=lambda:'离线';a.route_info=tk.StringVar(root)
 for name in ('s_session','s_total','s_counts','s_next','s_buff','lbl_drop_today','s_state','btn_pause'):setattr(a,name,tk.Label(root))
 return a
def run(a,old):
 from time import perf_counter_ns as clk
 def stats(x):
  x.sort();n=len(x);return [n]+[round(x[int((n-1)*i)]/1000,3) for i in [.5,.95,.99,1]]
 def ui():
  if old:
   motion=getattr(a.bot_obj,'motion',None)
   a.route_info.set(("青线 路线   橙点 动作   绿圈 终点   "+getattr(motion,"nav_stats","")) if getattr(motion,'nav_preview',()) else "")
  a._update_stats()
 out={}
 for label,fn in ([('ui',ui)] if old else [('capture',lambda:a._status85.sample(a,page.bot,force=True)),('read',lambda:a._status85.read(a)),('ui',ui)]):
  v=[]
  for i in range(550):
   if not old and label=='ui' and i%10==0:a._status85.sample(a,page.bot,force=True)
   t=clk();fn();elapsed=clk()-t
   if i>=50:v.append(elapsed)
  out[label]=stats(v)
 out['text']=[a.route_info.get()]+[a.__dict__[n].cget('text') for n in ('s_counts','s_next','s_state','btn_pause')]
 return out
if __name__=='__main__':
 root=tk.Tk();root.withdraw()
 page.bot.MODE='platform';page.bot.PATROL_STYLE='full'
 a=make(root);token=rt.begin_run(a)
 x=run(a,sys.argv[1]=='pre')
 print(x);(d/(sys.argv[1]+'.json')).write_text(json.dumps(x,ensure_ascii=False),'utf8')
 root.destroy()
