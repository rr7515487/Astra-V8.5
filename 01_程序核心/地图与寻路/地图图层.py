"""Read-only route and observation overlays in world coordinates."""
from 配置与维护 import 目录布局 as _layout
import tkinter as tk
from tkinter import ttk
from math import hypot
from collections import Counter,deque
from pathlib import Path
import json,time
import 地图与寻路.路线预览 as rp
from 界面组件.界面公共组件 import APP_DIR

def tag_xy(x,y,taken):
    for dx in (0,31,-31,62,-62):
        for dy in (-12,-30,12,30,-48,48):
            a,b=x+dx,y+dy
            if all(abs(a-u)>29 or abs(b-v)>15 for u,v in taken):
                taken.append((a,b))
                return a,b
    return x,y-12

def steps(legs,walk):
    end=0
    for n,(lines,_) in enumerate(legs,1):
        for kind,a,b in lines:
            dist=hypot(a[0]-b[0],a[1]-b[1])
            duration={'跳跃':.62,'下跳':.52,'传送':.35}.get(kind,dist/(max(walk*.7,60) if kind=='绳梯' else max(walk,1)))
            end+=max(.05,getattr(kind,"seconds",duration))
            yield end,n,kind,a,b

class Layers:
    def __init__(self,e,tools,left):
        self.e=e
        self.trace=deque(maxlen=500)
        self.compare=[]
        self.samples=[]
        self.drop_rows_g=[]
        self.chosen=set()
        self.stamp=None
        self.anchor=None
        self.fields={}
        self.tape=[]
        b=ttk.Menubutton(tools,text='图层 ▾',width=7)
        b.pack(side='left')
        m=tk.Menu(b,tearoff=False)
        b.configure(menu=m)
        for key in ('平台编号','绳梯','刷新点','计划路线','实际轨迹','失败位置','历史热力图','可下跳区域（橙色带）'):
            v=self.fields[key]=tk.BooleanVar(e.win,key not in ('历史热力图','可下跳区域（橙色带）'))
            m.add_checkbutton(label=key,variable=v,command=self.change)
        m.add_separator()
        m.add_command(label='保留当前路径做对比',command=self.freeze)
        m.add_command(label='清除对比',command=self.clear)
        m.add_command(label='读取本图最近实测',command=self.history)
        m.add_command(label='下跳窗口与实测落点',command=self.drop_history_g)
        m.add_command(label='清除框选',command=self.unselect)
        roles=ttk.Menubutton(tools,text='批量用途',width=9)
        roles.pack(side='left')
        menu=tk.Menu(roles,tearoff=False)
        roles.configure(menu=menu)
        menu.add_command(label='Shift + 左拖框选平台',state='disabled')
        for role in ('普通','主平台','辅助','通行','禁入'):
            menu.add_command(label=role,command=lambda r=role:self.apply(r))
        bar=ttk.Frame(left)
        bar.pack(side='bottom',fill='x')
        self.caption=ttk.Label(bar,text='模拟时间线 · 拖动查看分段',width=33)
        self.caption.pack(side='left')
        self.speed=ttk.Combobox(bar,values=('0.5','1','2','4'),state='readonly',width=4)
        self.speed.set('1')
        self.speed.pack(side='right')
        self.clock=tk.DoubleVar(e.win,0)
        self.slider=ttk.Scale(bar,from_=0,to=1,variable=self.clock,command=self.seek)
        self.slider.pack(fill='x',expand=True,padx=8)
        self.legend=ttk.Label(left,text='━ 计划    ┄ 对比    ● 刷新点    绿线 实测    红叉 失败    黄色 目标    紫色 接花',foreground='#8fe1d6')
        self.legend.pack(side='bottom',fill='x')
        c=e.canvas
        for trigger,fn in [('ButtonPress-1',self.begin),('B1-Motion',self.move),('ButtonRelease-1',self.end)]:
            c.bind('<Shift-'+trigger+'>',fn)

    def on(self,k):
        return self.fields[k].get()

    def change(self):
        self.e.bg_key=None
        self.e.draw()

    def begin(self,e):
        self.anchor=(e.x,e.y)
        return 'break'

    def move(self,e):
        c=self.e.canvas
        c.delete('marquee')
        if self.anchor:c.create_rectangle(*self.anchor,e.x,e.y,outline='#63eece',dash=(4,2),tags='marquee')
        return 'break'

    def end(self,e):
        if self.anchor:
            x,y=self.anchor
            self.chosen={p.id for p in self.e.md.platforms if (self.e.points['P'+str(p.id)][0]-x)*(self.e.points['P'+str(p.id)][0]-e.x)<=0 and (self.e.points['P'+str(p.id)][1]-y)*(self.e.points['P'+str(p.id)][1]-e.y)<=0}
            self.anchor=None
            self.e.msg.set(f'已框选 {len(self.chosen)} 个平台 · 批量用途可修改')
            self.e.draw()
        return 'break'

    def unselect(self):
        self.chosen.clear()
        self.e.draw()

    def apply(self,role):
        e=self.e
        if not self.chosen:return e.msg.set('请按住 Shift 左拖框选平台中心')
        if e.tab==0 and e.form_pending() and not e.edit_stop():return
        e.remember()
        for i in self.chosen:e.roles[i]=(role,e.roles[i][1])
        e.refresh()
        e.msg.set(f'{len(self.chosen)} 个平台改为{role} · 保存前请先体检')

    def observe(self,stamp,pos):
        if self.stamp!=stamp and pos and getattr(self.e.app,'mode',None)=='bot':
            self.trace.append((stamp,*pos))
            self.stamp=stamp

    def drop_history_g(self):
        from 地图与寻路.下跳验证 import history
        self.drop_rows_g=[]
        root=_layout.locate(Path(APP_DIR)/'运行分析')
        for path in sorted(root.glob('*.json'),reverse=True)[:60]:
            try:
                if str(json.loads(path.read_bytes())['key'][0])!=str(self.e.md.id):continue
                self.drop_rows_g=history(path.with_suffix('.jsonl'))
                if self.drop_rows_g:break
            except (OSError,ValueError,IndexError,KeyError,TypeError):continue
        self.fields['可下跳区域（橙色带）'].set(True)
        self.e.msg.set(f'下跳 · 青色宽窗 / 橙色窄窗 · ✓到达 ×偏离 · 实测 {len(self.drop_rows_g)} 次')
        self.change()

    def history(self):
        self.samples=[]
        root=_layout.locate(Path(APP_DIR)/'运行分析')
        for p in sorted(root.glob('*.json'),reverse=True)[:60]:
            try:
                data=json.loads(p.read_text(encoding='utf8'))
                if data.get('done') and str(data['key'][0])==str(self.e.md.id) and data.get('points85'):
                    self.samples=data['points85']
                    break
            except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):continue
        self.fields['历史热力图'].set(bool(self.samples))
        self.e.msg.set(f'最近实测 · {len(self.samples)} 个采样点' if self.samples else '本图还没有带坐标的实测记录')
        self.e.draw()

    def path(self):
        e=self.e
        if e.special85:return e.special85[0]
        if not e.tab:return e.legs
        if e.tab in (3,4) and e.chain:return e.draft85(e.chain)
        if e.trace:return [(rp.geometry(e.graph,e.trace,e.origin85(e.trace[0].frm)),'模拟')]
        return []

    def freeze(self):
        self.compare=list(self.tape)
        self.e.msg.set('灰色虚线为已保留路径' if self.compare else '没有可对比的路径')
        self.e.draw()

    def clear(self):
        self.compare=[]
        self.e.draw()

    def paint(self,xy):
        e=self.e
        c=e.canvas
        if self.on('可下跳区域（橙色带）'):
            from 地图与寻路.下跳验证 import paint
            paint(e,xy,self.drop_rows_g)
        if not self.on('计划路线'):c.itemconfigure('route85',state='hidden')
        for _,_,k,a,b in self.compare:
            c.create_line(rp.pixels(k,a,b,xy),fill='#a6acbf',dash=(3,5),width=2,arrow='last')
        if self.on('历史热力图'):
            counts=Counter((round(x/35)*35,round(y/35)*35) for _,x,y,_ in self.samples)
            for (x,y),count in counts.most_common(260):
                u,v=xy(x,y)
                r=min(17,3+count**.5)
                c.create_oval(u-r,v-r,u+r,v+r,fill='#f89837',outline='',stipple='gray50')
        if self.on('实际轨迹'):
            previous=None
            for t,x,y in self.trace:
                if previous and 0<t-previous[0]<1.2 and hypot(x-previous[1],y-previous[2])<450:
                    c.create_line(*xy(*previous[1:]),*xy(x,y),fill='#65ea8b',width=2)
                previous=t,x,y
        if self.on('失败位置'):
            for _,x,y,failed in self.samples:
                if failed:c.create_text(*xy(x,y),text='×',fill='#ff5656',font=('Segoe UI',16,'bold'))
        for i in self.chosen:
            x,y=e.points['P'+str(i)]
            c.create_rectangle(x-14,y-6,x+14,y+6,outline='#71ffe6',width=2)
        if e.tab==0 and e.markers:
            goal=e.markers.get((e.index+1)%len(e.rows))
            if goal:
                x,y=goal
                c.create_oval(x-16,y-16,x+16,y+16,outline='#ffd45f',width=2)
        legs=self.path()
        tape=list(steps(legs,e.graph.ph.get('walk',125))) if all('未找到路径' not in s for _,s in legs) else []
        if tape!=self.tape:
            e.stop_path()
            self.tape=tape
            self.clock.set(0)
            self.slider.config(to=tape[-1][0] if tape else 1)
            self.caption.config(text=f'预计移动 {tape[-1][0]:.1f} 秒 · 不含停留' if tape else '无可播放路径')
        if self.tape and self.clock.get()>0:self.seek(self.clock.get())

    def seek(self,raw):
        if not self.tape:return
        t=float(raw)
        idx=next((i for i,item in enumerate(self.tape) if t<=item[0]),len(self.tape)-1)
        end,n,kind,a,b=self.tape[idx]
        start=self.tape[idx-1][0] if idx else 0
        pts=rp.pixels(kind,a,b,self.e.project85)
        p=min(1,max(0,(t-start)/(end-start)))*(len(pts)-1)
        j=min(int(p),len(pts)-2)
        x,y=[u+(v-u)*(p-j) for u,v in zip(pts[j],pts[j+1])]
        c=self.e.canvas
        c.delete('walker')
        c.create_oval(x-5,y-14,x+5,y-4,fill='#ffee91',outline='#131e2b',tags='walker')
        self.caption.config(text=f'模拟 {t:.1f}/{self.tape[-1][0]:.1f}s · 段{n} {kind} {end-start:.1f}s')

    def play(self):
        if not self.tape:return self.e.msg.set('请检查路径连通性')
        if self.clock.get()>=self.tape[-1][0]:self.clock.set(0)
        self.e.button85.configure(text='暂停播放')
        self.last=time.monotonic()
        def tick():
            self.e.play85=None
            if not self.tape:return self.e.stop_path()
            now=time.monotonic()
            final=self.tape[-1][0]
            t=min(final,self.clock.get()+(now-self.last)*float(self.speed.get()))
            self.last=now
            self.clock.set(t)
            self.seek(t)
            if t<final:self.e.play85=self.e.win.after(40,tick)
            else:self.e.button85.configure(text='播放路径')
        tick()
