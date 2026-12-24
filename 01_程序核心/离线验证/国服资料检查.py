
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tkinter as tk
from tkinter import ttk
from 离线验证.界面回归 import Preview,bot,Mock,patch,sys
import 数据与分析.国服数据 as cn_data,json
root=tk.Tk();root.withdraw()
def walk(w):
 for child in w.winfo_children():
  yield child
  yield from walk(child)
with patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch("socket.socket.connect",side_effect=AssertionError("offline")),patch.object(bot.Keyboard,"_send",side_effect=AssertionError("offline")),patch("配置与维护.数据补写.retry",return_value=0),patch.object(tk.Toplevel,'transient',lambda w,*a:w.withdraw()):
 a=Preview(root)
 a.show_page('平台巡逻');root.update()
 def act():
  w=next(i for i in root.winfo_children() if isinstance(i,tk.Toplevel) and '国服技能库' in i.title())
  try:
   controls=list(walk(w));e=next(i for i in controls if type(i)==ttk.Entry);e.insert(0,'5001003')
   group,lv=[i for i in controls if isinstance(i,ttk.Combobox)]
   group.event_generate('<<ComboboxSelected>>')
   lv.set('Lv.10');lv.event_generate('<<ComboboxSelected>>')
   next(i for i in controls if type(i)==ttk.Button).invoke()
  finally:
   if w.winfo_exists():w.destroy()
 before=a._skills_dump({})
 root.after(100,act)
 a._sk_do('platform',cn_data.picker,a)
 v=a._sk_ed['platform']['vars']
 assert v['rx'].get()=='305',v['rx'].get()
 v['key'].set('a');v['wait'].set(0);v['rx'].set(290)
 a._sk_do('platform',a._skill_add)
 after=json.loads(json.dumps(a._skills_dump({})))
 row=after['PLAT_SKILLS'][-1]
 assert row['cn_id']==5001003 and row['cn_lv']==10 and row['rx']==290 and row['wait']==0
 assert after['SKILLS']==before['SKILLS'] and after['GR_SKILLS']==before['GR_SKILLS']
 a._skills_load(after)
 assert a.skills_by['platform'][-1]==row
 print('PASS: Lv10 305 -> manual 290, key a, wait 0; serialized and reloaded; isolated modes')
 root.destroy()
