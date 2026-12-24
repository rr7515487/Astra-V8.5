"""Shared map editor. Route changes stay local until explicit Save."""
from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox
from types import SimpleNamespace
from math import isfinite
from PIL import Image, ImageTk
import cv2
import numpy as np
import 地图与寻路.地图导航规则 as a
import 地图与寻路.平台分析 as platform63
import 地图与寻路.路线预览 as route_preview

TABS=('巡逻路线','平台属性','绳梯管理','指定路线','回正路线','模拟测试')
MINT='#63e6c4'
BG='#101b21'
PANEL='#19282f'

def btn(parent,title,cmd,side='left',accent=False):
    b=ttk.Button(parent,text=title,command=cmd,style='Teal.TButton' if accent else 'TButton',width=max(3,len(title)*2+1))
    b.pack(side=side,padx=2)
    return b

def line(parent):
    r=ttk.Frame(parent)
    r.pack(fill='x',pady=4)
    return r

import 地图与寻路.地图预览 as map_play85

class Center(map_play85.Preview):
    def read_routes(self):
        app=self.app
        ids=getattr(app,'full_patrol_routes',{}).get(self.key,[])
        seconds=getattr(app,'full_patrol_dwells',{}).get(self.key,[])
        full=[dict(p=p,x=None,dwell=seconds[i] if len(seconds)==len(ids) else None) for i,p in enumerate(ids)]
        return deepcopy(dict(guide=getattr(app,'route_guides85',{}).get(self.key,{}),full=full,loot=getattr(app,'route',[]),
                hold=getattr(app,'hold60',{}).get(self.key,{}),
                avoid=set(getattr(app,'avoid50',{}).get(self.key,getattr(self.source,'avoid50',()))),
                smart=bool(app.vars['SMART_PATROL'][0].get()) if 'SMART_PATROL' in getattr(app,'vars',{}) else False,
                density=bool(app.density25.get()) if hasattr(app,'density25') else False))

    def setup_center(self,source):
        w=self.win
        self.key=str(self.md.id)
        self.owner=self.identity()
        self.data=self.read_routes()
        self.baseline=deepcopy(self.data)
        self.future=[]
        self.index=0
        self.tab=0
        self.moving=None
        self.drag_index=None
        self.bg_key=None
        self.markers={}
        self.cache=None
        self.mode_key=source
        self.exact=tk.BooleanVar(w,True)
        self.bounds=tk.BooleanVar(w,False)
        self.smart=tk.BooleanVar(w,self.data['smart'])
        self.density=tk.BooleanVar(w,self.data['density'])
        self.msg=tk.StringVar(w,'左键选点或添加站点，右键编辑，滚轮缩放，右拖平移')
        self.badge=tk.StringVar(w,'已载入')
        self.zoomtext=tk.StringVar(w,'100%')
        self.summary=tk.StringVar(w)
        w.title(f'Astra  {ASTRA_VERSION}    ·    地图编辑中心')
        w.geometry(f'{min(1450,w.winfo_screenwidth()-40)}x{min(890,w.winfo_screenheight()-85)}')
        w.minsize(955,600)
        w.protocol('WM_DELETE_WINDOW',self.close)
        head=ttk.Frame(w,padding=(12,7))
        head.pack(fill='x')
        ttk.Label(head,text=f'Astra   {ASTRA_VERSION}     |     地图编辑中心',font=('Microsoft YaHei UI',13,'bold')).pack(side='left')
        ttk.Label(head,text=f'     {getattr(self.md,"name","")}   ({self.key})',foreground=MINT).pack(side='left')
        btn(head,'保存设置',self.save,'right',True)
        btn(head,'路线体检',self.inspect,'right')
        ttk.Label(head,textvariable=self.badge,foreground=MINT).pack(side='right',padx=12)
        bar=ttk.Frame(w,padding=(10,3))
        bar.pack(fill='x')
        self.tabs=[btn(bar,t,lambda i=i:self.switch(i)) for i,t in enumerate(TABS)]
        self.selector=ttk.Combobox(bar,values=('全图巡逻','巡图拾取'),width=11,state='readonly')
        self.selector.pack(side='right')
        self.selector.current(int(source=='loot'))
        self.selector.bind('<<ComboboxSelected>>',self.change_source)
        ttk.Label(bar,text='编辑对象  ').pack(side='right')
        foot=ttk.Frame(w,padding=(12,6))
        foot.pack(side='bottom',fill='x')
        btn(foot,'▷ 模拟运行',self.run_preview,'right')
        ttk.Label(foot,textvariable=self.summary,foreground=MINT).pack(side='left',padx=4)
        ttk.Label(foot,textvariable=self.msg,wraplength=620).pack(side='left',padx=12)
        self.rail=ttk.Frame(w,padding=(8,8))
        self.rail.pack(side='right',fill='y')
        self.rail.configure(width=348)
        self.rail.pack_propagate(False)
        self.station=ttk.Frame(self.rail)
        self.tools=ttk.Frame(self.rail)
        self.station_panel()
        left=ttk.Frame(w,padding=(10,6))
        left.pack(fill='both',expand=True)
        tools=line(left)
        btn(tools,'＋ 加站',self.append_selected)
        self.rec=btn(tools,'● 录制路线',self.record_click)
        btn(tools,'撤销',self.undo)
        btn(tools,'重做',self.redo)
        btn(tools,'清草稿',lambda:self.set_chain([]))
        btn(tools,'适配',self.reset,'right')
        btn(tools,'＋',lambda:self.magnify(1),'right')
        ttk.Label(tools,textvariable=self.zoomtext,width=6,anchor='center').pack(side='right')
        btn(tools,'－',lambda:self.magnify(-1),'right')
        legend=ttk.Frame(left)
        legend.pack(side='bottom',fill='x',pady=5)
        for title,col in route_preview.COLORS.items():
            ttk.Label(legend,text='━ '+title,foreground=col).pack(side='left',padx=5)
        ttk.Label(legend,text='┄ 回程').pack(side='left')
        ttk.Checkbutton(legend,text='地形边界',variable=self.bounds,command=self.draw).pack(side='right')
        self.controls85(legend,foot)
        self.canvas=tk.Canvas(left,bg=BG,highlightthickness=1,highlightbackground='#31464f')
        from 地图与寻路.地图图层 import Layers
        self.layers85=Layers(self,tools,left)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Control-Button-1>',self.avoid_platform)
        w.bind('<Control-y>',lambda _:self.redo())
        w.bind('<Control-s>',lambda _:self.save())

    def identity(self):
        return tuple(getattr(self.app,k,None) for k in ('plan','profile','plan_name'))

    def station_panel(self):
        s=self.station
        self.caption=tk.StringVar(self.win)
        ttk.Label(s,textvariable=self.caption,font=('Microsoft YaHei UI',12,'bold')).pack(anchor='w')
        r=line(s)
        btn(r,'用当前位置',self.here)
        btn(r,'生成路线',self.generate)
        btn(r,'清空',self.clear_stops)
        self.pidbox=ttk.Combobox(r,state='readonly',width=6,values=[n for n in self.nodes if n.startswith('P')])
        self.pidbox.current(0)
        self.pidbox.pack(side='right')
        self.pidbox.bind('<<ComboboxSelected>>',lambda _:self.msg.set('已选 '+self.pidbox.get()+'，点左上角加站'))
        frame=ttk.Frame(s)
        frame.pack(fill='both',expand=True,pady=5)
        self.listing=l=tk.Listbox(frame,height=5,exportselection=False,bg=BG,fg='#d8edf2',
                          selectbackground='#16665e',selectforeground='white',highlightthickness=0,
                          relief='flat',font=('Consolas',11))
        scroll=ttk.Scrollbar(frame,command=l.yview)
        scroll.pack(side='right',fill='y')
        l.configure(yscrollcommand=scroll.set)
        l.pack(fill='both',expand=True)
        l.bind('<<ListboxSelect>>',self.list_select)
        l.bind('<Button-1>',lambda e:setattr(self,'drag_index',l.nearest(e.y)))
        l.bind('<ButtonRelease-1>',self.drop_list)
        l.bind('<Delete>',lambda _:self.remove_stop())
        l.bind('<Control-Up>',lambda _:self.move(-1))
        l.bind('<Control-Down>',lambda _:self.move(1))
        r=line(s)
        btn(r,'↑ 上移',lambda:self.move(-1))
        btn(r,'↓ 下移',lambda:self.move(1))
        btn(r,'× 删除',self.remove_stop)
        ttk.Separator(s).pack(fill='x',pady=5)
        self.detail=tk.StringVar(self.win)
        ttk.Label(s,textvariable=self.detail,foreground=MINT).pack(anchor='w')
        r=line(s)
        ttk.Label(r,text='站位 X  ').pack(side='left')
        self.xbox=ttk.Entry(r,width=8)
        self.xbox.pack(side='left')
        ttk.Label(r,text='   停留秒  ').pack(side='left')
        self.dwell=ttk.Entry(r,width=8)
        self.dwell.pack(side='left')
        self.exactrow=line(s)
        ttk.Checkbutton(self.exactrow,text='点哪站哪',variable=self.exact).pack(side='left')
        btn(self.exactrow,'回到平台中心',self.center_stop)
        self.fullrow=line(s)
        ttk.Label(self.fullrow,text='留守怪量 ').pack(side='left')
        self.threshold=ttk.Combobox(self.fullrow,width=3,state='readonly',values=list(range(1,9)))
        self.threshold.pack(side='left')
        for title,v in [('怪多优先',self.smart),('按怪量顺序刷',self.density)]:
            ttk.Checkbutton(self.fullrow,text=title,variable=v,command=lambda v=v:self.policy(v)).pack(side='left')
        self.applyrow=line(s)
        btn(self.applyrow,'应用本站',self.edit_stop,accent=True)
        ttk.Label(self.applyrow,text='  停留留空沿用预设').pack(side='left')
        self.nextleg=tk.StringVar(self.win)
        ttk.Label(s,textvariable=self.nextleg,wraplength=308).pack(anchor='w',pady=5)
        self.action85=btn(line(s),'编辑下一段动作',self.next_action)
        self.info85=tk.StringVar(self.win)
        ttk.Label(s,textvariable=self.info85,wraplength=310,foreground=MINT).pack(anchor='w')
        for entry in (self.dwell,self.xbox):
            entry.bind('<Return>',lambda _:self.edit_stop())

    @property
    def rows(self):
        return self.data[self.mode_key]

    def switch(self,i):
        if self.record and i!=self.tab:self.toggle()
        if self.tab==0 and self.form_pending() and not self.edit_stop():return False
        self.tab=i
        for j,b in enumerate(self.tabs):
            b.config(style='Teal.TButton' if i==j else 'TButton')
        self.station.pack_forget()
        self.tools.pack_forget()
        (self.station if i==0 else self.tools).pack(fill='both',expand=True)
        for panel in (self.props,self.instructions,self.simcontrols,self.results):panel.pack_forget()
        if i:
            self.props.pack(fill='x')
            if i in (3,4):self.instructions.pack(fill='x')
            if i==5:self.simcontrols.pack(fill='x')
            self.results.pack(fill='both',expand=True)
            self.summary.set(TABS[i])
        self.mode.set({3:'指定',4:'回正'}.get(i,'查看'))
        if i in (1,2):
            names=[n for n in self.nodes if n.startswith('P' if i==1 else 'L')]
            if names:self.select(self.selected if self.selected in names else names[0])
        self.msg.set(('左键加站，拖站点调巡图站位，右键编辑，右拖平移','选择平台，设置用途和留边后点应用属性',
                      '选择绳梯并设置通行方向','按顺序点选节点，包含途经绳梯','从跌落点开始绘制，最后选返回平台',
                      '选择起点和终点，点模拟寻路。仅计算路径，不发送按键。')[i])
        self.refresh()

    def change_source(self,event=None):
        if self.tab==0 and self.form_pending() and not self.edit_stop():
            self.selector.current(int(self.mode_key=='loot'))
            return
        self.mode_key=('full','loot')[self.selector.current()]
        self.index=0
        self.station_refresh()
        self.switch(0)

    def record_click(self):
        if self.tab not in (3,4):self.switch(3)
        self.toggle()

    def state(self):
        return deepcopy((self.roles,self.rules,self.chain,self.data,self.index,self.mode_key))

    def remember(self):
        self.history.append(self.state())
        self.history=self.history[-80:]
        self.future.clear()

    def restore(self,src,dst):
        verb='撤销' if src is self.history else '重做'
        if not src:return self.msg.set('没有可'+verb+'的操作')
        dst.append(self.state())
        self.roles,self.rules,self.chain,self.data,self.index,self.mode_key=src.pop()
        self.selector.current(int(self.mode_key=='loot'))
        self.select(self.selected)
        self.refresh()
        self.msg.set('已'+verb+' · '+('草稿未保存' if self.dirty() else '与已载入设置一致'))

    def undo(self):
        self.restore(self.history,self.future)

    def redo(self):
        self.restore(self.future,self.history)

    def policy(self,v):
        self.remember()
        if v.get():(self.density if v is self.smart else self.smart).set(False)
        smart,density=self.smart.get(),self.density.get()
        if self.form_pending() and not self.edit_stop():
            self.smart.set(self.data['smart'])
            self.density.set(self.data['density'])
            return
        self.data.update(smart=smart,density=density)
        self.refresh()

    def station_refresh(self):
        self.badge.set('● 未保存' if self.dirty() else ('已保存' if getattr(self,'saved85',False) else '已载入'))
        self.caption.set(('巡逻站点' if self.mode_key=='full' else '巡图站点')+f'    {len(self.rows)}')
        self.smart.set(self.data['smart'])
        self.density.set(self.data['density'])
        self.exactrow.pack_forget()
        self.fullrow.pack_forget()
        (self.exactrow if self.mode_key=='loot' else self.fullrow).pack(fill='x',before=self.applyrow,pady=4)
        self.listing.delete(0,'end')
        for i,r in enumerate(self.rows,1):
            dwell='预设' if r['dwell'] is None else f"{r['dwell']:g} 秒"
            x='' if r.get('x') is None else 'X '+str(r['x'])
            self.listing.insert('end',f" {i:>2}    P{r['p']:<4} {x:10} {dwell}")
        self.index=max(0,min(self.index,len(self.rows)-1))
        if self.rows:
            self.listing.selection_set(self.index)
            self.listing.see(self.index)
        loot=self.mode_key=='loot'
        self.action85.config(text='优化拾取顺序' if loot else '编辑下一段动作',command=self.sort_loot if loot else self.next_action,width=16)
        if not loot:self.info85.set('')
        self.load_stop()

    def list_select(self,event=None):
        cur=self.listing.curselection()
        if cur and cur[0]<len(self.rows):
            if self.form_pending():
                if not self.edit_stop():
                    self.listing.selection_clear(0,'end')
                    self.listing.selection_set(self.index)
                    return
                self.listing.selection_clear(0,'end')
                self.listing.selection_set(cur[0])
            self.index=cur[0]
            self.load_stop()
            self.draw()

    def load_stop(self):
        row=self.rows[self.index] if self.rows else {}
        self.detail.set(f"站点属性   /   P{row['p']}" if row else '点击平台添加站点')
        if row:self.pidbox.set('P'+str(row['p']))
        for entry,k in ((self.xbox,'x'),(self.dwell,'dwell')):
            entry.config(state='normal')
            entry.delete(0,'end')
            if row.get(k)!=None:entry.insert(0,str(row[k]))
        if self.mode_key=='full':
            self.xbox.insert(0,'自动')
            self.xbox.config(state='disabled')
        self.threshold.set(str(self.data['hold'].get(str(row.get('p')),2)))
        self.form_base=self.form_values()

    def form_values(self):
        return self.xbox.get(),self.dwell.get(),self.threshold.get()

    def form_pending(self):
        return bool(self.rows and hasattr(self,'form_base') and self.form_base!=self.form_values())

    def edit_stop(self):
        if not self.rows:return
        r=self.rows[self.index]
        try:
            sec=self.dwell.get().strip()
            sec=float(sec) if sec else None
            if sec!=None and (not isfinite(sec) or sec<0 or self.mode_key=='full' and not .1<=sec<=3600):
                raise ValueError
            x=self.xbox.get().strip() if self.mode_key=='loot' else ''
            x=int(x) if x else None
            p=self.graph.plat.get(r['p'])
            if x!=None and (not p or not p.x_min<=x<=p.x_max):raise ValueError
        except ValueError:
            self.msg.set('请核对站位范围和停留秒数。全图限 0.1–3600 秒，巡图允许 0 秒。')
            return False
        self.remember()
        r.update(x=x,dwell=sec)
        if self.mode_key=='full' and self.form_base[2]!=self.threshold.get():
            self.data['hold'][str(r['p'])]=int(self.threshold.get())
        self.refresh()
        return True

    def center_stop(self):
        self.xbox.delete(0,'end')
        self.edit_stop()

    def append_selected(self):
        if self.tab:
            n=self.pick.get()
            self.switch(0)
            if n.startswith('P'):self.pidbox.set(n)
        self.add_stop(int(self.pidbox.get()[1:]),None)

    def add_stop(self,pid,x):
        if pid not in self.graph.plat:return
        if self.mode_key=='full':
            if pid in self.md.avoid50:return self.msg.set('平台禁入或避让，请先检查平台属性')
            x=None
        self.remember()
        self.rows.append(dict(p=pid,x=x,dwell=None))
        self.index=len(self.rows)-1
        self.refresh()

    def here(self):
        st=self.app._cur_pos('地图编辑中心')
        if st and st.ok and not st.on_ladder and st.platform is not None:
            self.add_stop(st.pid,round(st.x))

    def generate(self):
        if self.form_pending() and not self.edit_stop():return
        if self.mode_key!='full':return self.generate_legacy()
        from 地图与寻路.路线策略 import show
        return show(self)

    def use_plan(self,result):
        if not result['keep'] or self.mode_key!='full':return
        self.remember()
        self.data.update(full=[dict(p=p,x=None,dwell=None) for p in result['route']],
                         smart=False,density=False,
                         guide=dict(route=list(result['route']),guide85=deepcopy(result['hints'])))
        self.index=0
        self.refresh()

    def generate_legacy(self):
        if self.mode_key=='full' and self.rows and not messagebox.askyesno('生成路线','替换当前编辑对象的站点和时间？可撤销。',parent=self.win):return
        import 战斗与巡逻.核心运行 as bot
        full=self.mode_key=='full'
        g=self.graph if full else self.loot_graph
        items=g.auto_patrol() if full else g.auto_patrol(cover_x=int(bot.ATTACK_RANGE_X),cover_y=int(bot.ATTACK_RANGE_Y))
        result=[]
        seen=set()
        for r in items:
            if full and (r['p'] in seen or not platform63.station(self.md,r['p'])):continue
            seen.add(r['p'])
            result.append(dict(p=r['p'],x=None if full else r['x'],dwell=None))
        if not result:return self.msg.set('没有可用出生点，保留原路线')
        if not full:
            from 地图与寻路.地图预览 import preview85
            result=preview85(self,result)
            if result is None:return self.msg.set('已取消生成 · 保留原草稿')
        self.remember()
        if full:self.data['guide']={}
        self.data[self.mode_key]=result
        self.index=0
        self.refresh()
        self.msg.set(f'已生成 {len(result)} 站 · '+('未保存，可一步撤销' if self.dirty() else '与已载入设置一致'))

    def clear_stops(self):
        if self.rows and messagebox.askyesno('清空站点','清空当前编辑对象的站点？',parent=self.win):
            self.remember()
            self.rows.clear()
            self.refresh()

    def remove_stop(self):
        if self.rows:
            self.remember()
            self.rows.pop(self.index)
            self.refresh()

    def drop_list(self,event):
        if self.drag_index is not None:self.reorder(self.drag_index,self.listing.nearest(event.y))
        self.drag_index=None

    def move(self,d):
        self.reorder(self.index,self.index+d)
        return 'break'

    def reorder(self,i,j):
        if i!=j and 0<=i<len(self.rows) and 0<=j<len(self.rows):
            self.remember()
            self.rows.insert(j,self.rows.pop(i))
            self.index=j
            self.refresh()

    def next_action(self):
        if len(self.rows)<2:return self.msg.set('先加入两个不同的平台')
        if self.mode_key=='loot':return self.msg.set('巡图使用原有导航，指定动作仅用于平台巡逻')
        i=self.index
        u,v=self.rows[i]['p'],self.rows[(i+1)%len(self.rows)]['p']
        path=self.graph.path(('P',u),v,prefer_safe_transfers=True)
        if not path:return self.msg.set('本站到下一站没有可编排的路径')
        if self.chain and not messagebox.askyesno('草稿','替换未写入的动作草稿？',parent=self.win):return
        self.switch(3)
        self.start.set(f'P{u}')
        self.end.set(f'P{v}')
        self.set_chain([(f'P{u}','自动')]+[(a.name(e.to),e.kind) for e in path])
        self.msg.set('已带入下一段，选中步骤后选择动作并点修改动作。')

    def change_action(self):
        sel=self.steps.curselection()
        if not sel or sel[0]==0:return self.msg.set('请选择第二个或后续节点，动作表示怎样到达该点')
        i=sel[0]
        k=next((key for key,v in a.LABEL.items() if v==self.kind.get()),'自动')
        self.remember()
        self.chain[i]=(self.chain[i][0],k)
        self.refresh()
        self.steps.selection_set(i)

    def magnify(self,d):
        self.wheel(SimpleNamespace(x=self.canvas.winfo_width()/2,y=self.canvas.winfo_height()/2,delta=d))

    def base_map(self,w,h,scale,xy):
        c=self.canvas
        ox,oy=xy(0,0)
        self.transform=(ox,oy,scale)
        self.zoomtext.set(f'{self.zoom:.0%}')
        if min(w,h)<4:return
        key=(w,h,ox,oy,scale,self.bounds.get(),self.mode_key,self.layers85.on("可下跳区域（橙色带）"),repr(self.rules))
        if key!=self.bg_key:
            m=self.md
            img=np.empty((h,w,3),np.uint8)
            img[:]=(31,25,14)
            img[::20,::20]=(54,48,36)
            if getattr(m,'canvas',None) is not None:
                m.paint_minimap(img,ox,oy,scale)
            if self.bounds.get():
                for p in m.platforms:
                    for s in p.segments:
                        cv2.line(img,tuple(map(round,xy(s['x1'],s['y1']))),tuple(map(round,xy(s['x2'],s['y2']))),(169,180,190),2)
            for mob in (getattr(m,'mobs',[]) if self.layers85.on('刷新点') else []):
                cv2.circle(img,tuple(map(round,xy(mob['x'],mob['y']))),2,(81,225,86),-1)
            if self.layers85.on('可下跳区域（橙色带）'):
                from 地图与寻路.平台转移 import overlay
                overlay(img,self.loot_graph if self.mode_key=='loot' else self.graph,xy,self.rules)
            self.photo=ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB)),master=c)
            self.bg_key=key
        c.create_image(0,0,image=self.photo,anchor='nw')

    def stops_map(self,xy):
        c=self.canvas
        self.markers={}
        if self.tab!=0:return
        if self.mode_key=='full':
            for pid in self.md.avoid50:
                p=self.graph.plat.get(pid)
                if p:
                    x,y=xy(p.center_x,p.surface_y_at(p.center_x))
                    c.create_text(x,y+9,text='×',fill='#ff747b',font=('Segoe UI',14,'bold'))
        ids=[r['p'] for r in self.rows]
        full=self.mode_key=='full'
        signature=(self.mode_key,tuple(ids),str(self.rules),str(self.roles),frozenset(self.data['avoid']))
        if full:
            if self.cache!=signature:
                self.stop_path()
                self.legs=route_preview.plan(self.graph,ids)
                self.cache=signature
            route_preview.draw(c,self.legs,xy,self.index)
        else:self.loot_preview(xy)
        for i,r in enumerate(self.rows):
            p=self.graph.plat.get(r['p'])
            if not p:continue
            x=p.center_x if r.get('x') is None else max(p.x_min,min(r['x'],p.x_max))
            x,y=xy(x,p.surface_y_at(x))
            self.markers[i]=(x,y-13)

        for i,(x,y) in sorted(self.markers.items(),key=lambda item:item[0]==self.index):
            selected=i==self.index
            rad=15 if selected else 12
            c.create_oval(x-rad,y-rad,x+rad,y+rad,fill=MINT if selected else BG,outline=MINT,width=2)
            c.create_text(x,y,text=str(i+1),fill=BG if selected else 'white',font=('Segoe UI',10,'bold'))
        missing=sum('未找到路径' in msg for _,msg in self.legs)
        hint=f'{missing} 段不可达' if missing else ('路线连通' if full and len(ids)>1 else '巡图拾取' if not full else '全图巡逻')
        if full and any(not platform63.station(self.md,p) for p in ids):
            hint='有站点仅通行或禁入'
        self.summary.set(f'{hint}  ·  {len(ids)} 站')
        for i,(_,detail) in enumerate(self.legs):
            if '未找到路径' not in detail:continue
            j=i if full or not self.back85 else max(0,i-1)
            if j in self.markers:
                mx,my=self.markers[j]
                c.create_text(mx+19,my-14,text='不可达',fill='#ff6969')
        if self.index in self.markers and self.rows:
            x,y=self.markers[self.index]
            row=self.rows[self.index]
            text=f"P{row['p']}   第 {self.index+1} 站    "+(f"{row['dwell']:g} 秒" if row['dwell'] is not None else "预设")
            if row.get('x') is not None:text+=f"   X {row['x']}"
            tip=c.create_text(max(6,min(c.winfo_width()-190,x+19)),max(10,min(c.winfo_height()-28,y+21)),text=text,fill='#ebfff9',anchor='nw')
            u,v,r,b=c.bbox(tip)
            rect=c.create_rectangle(u-5,v-3,r+5,b+3,fill=BG,outline='#3f706a')
            c.tag_lower(rect,tip)
        ix=self.index+int(not full and self.back85)
        if ix<len(self.legs):
            self.nextleg.set(('回程   ' if ix==len(self.legs)-1 and (full or self.back85) else '下一段   ')+self.legs[ix][1])
        else:self.nextleg.set('拖动圆点调整站位 X，右键圆点可删除' if not full else '全图按平台巡逻，站位由范围和策略决定')

    def hit_platform(self,e):
        if not hasattr(self,'transform'):return
        ox,oy,s=self.transform
        x=(e.x-ox)/s
        def dist(p):
            q=max(p.x_min,min(x,p.x_max))
            return ((q-x)*s)**2+(oy+p.surface_y_at(q)*s-e.y)**2
        p=min(self.md.platforms,key=dist)
        if dist(p)<=196:return p.id,round(max(p.x_min,min(x,p.x_max)))

    def marker(self,e):
        return next((i for i,(x,y) in self.markers.items() if (e.x-x)**2+(e.y-y)**2<=225),None)

    def route_press(self,e):
        self.moving=None
        if self.form_pending() and not self.edit_stop():return
        i=self.marker(e)
        if i is not None:
            self.index=i
            self.station_refresh()
            self.draw()
            self.moving=(e.x,e.y,False)
        else:
            hit=self.hit_platform(e)
            if hit:self.add_stop(hit[0],hit[1] if self.exact.get() else None)

    def route_move(self,e):
        if self.mode_key!='loot' or not self.moving:return
        x,y,started=self.moving
        hit=self.hit_platform(e)
        if hit and (started or (x-e.x)**2+(y-e.y)**2>16):
            if not started:self.remember()
            self.moving=(x,y,True)
            self.rows[self.index].update(p=hit[0],x=hit[1])
            self.draw()

    def avoid_platform(self,e):
        if self.tab or self.mode_key!='full':return 'break'
        hit=self.hit_platform(e)
        i=self.marker(e)
        pid=self.rows[i]['p'] if i is not None else hit[0] if hit else None
        if pid is None:return 'break'
        if pid not in self.data['avoid'] and any(r['p']==pid for r in self.rows):
            self.msg.set('请先从巡逻站移除此平台，再设置避让')
            return 'break'
        self.remember()
        self.data['avoid'].symmetric_difference_update([pid])
        self.refresh()
        self.msg.set(f'P{pid} '+('已避让' if pid in self.data['avoid'] else '已取消避让'))
        return 'break'

    def right_press(self,e):
        self.drag=self.right_start=(e.x,e.y)

    def right_release(self,e):
        x,y=getattr(self,'right_start',(-99,-99))
        if abs(e.x-x)+abs(e.y-y)>4:return
        i=self.marker(e)
        hit=self.hit_platform(e)
        if i is None and not hit:return
        if self.tab:return
        if i is not None:
            if self.form_pending() and not self.edit_stop():return
            self.index=i
            self.station_refresh()
            self.draw()
        pid=self.rows[i]['p'] if i is not None else hit[0]
        menu=tk.Menu(self.win,tearoff=False)
        if i is not None:
            menu.add_command(label='编辑停留时间',command=lambda:self.dwell.focus_set())
            menu.add_command(label='删除本站',command=self.remove_stop)
        menu.add_command(label=f'P{pid} 平台属性',command=lambda:(self.switch(1),self.select(f'P{pid}')))
        menu.tk_popup(e.x_root,e.y_root)

    def inspect(self):
        if self.switch(5) is False:return []
        errors=self.audit()
        if not errors:self.report.insert('end','✓ 全图站点和编排动作检查通过')
        if self.mode_key=='loot':
            for _,detail in route_preview.trip(self.loot_graph,self.rows,map_play85.home(self.app,self.loot_graph))[0]:
                self.report.insert('end',detail)
                if '未找到路径' in detail:errors.append(detail)
            self.msg.set(f'含巡图站点路径参考，共 {len(errors)} 项异常')
        return errors

    def run_preview(self):
        if self.tab in (3,4) and self.chain:return self.recovery_path([n for n,_ in self.chain],self.chain)
        if self.tab==0 and self.mode_key=='loot' and self.rows:
            if self.form_pending() and not self.edit_stop():return
            self.draw()
            legs=list(self.legs)
            title=self.info85.get().splitlines()[0]
            if self.switch(5) is not False:self.special(legs,self.back85,title)
            return
        if self.tab==0 and self.rows:
            if self.form_pending() and not self.edit_stop():return
            i=self.index
            self.start.set('P'+str(self.rows[i]['p']))
            self.end.set('P'+str(self.rows[(i+1)%len(self.rows)]['p']))
        recovery=self.mode.get()=='回正'
        if self.switch(5) is False:return
        if recovery:self.mode.set('回正')
        self.simulate()

    def dirty(self):
        return bool(self.chain or self.original!=(self.roles,self.rules) or self.baseline!=self.data)

    def transfer(self,data):
        app=self.app
        old=self.baseline
        if self.data['guide']!=old['guide'] or self.data['full']!=old['full']:
            if not hasattr(app,'route_guides85'):app.route_guides85={}
            if data['guide']:app.route_guides85[self.key]=deepcopy(data['guide'])
            else:app.route_guides85.pop(self.key,None)
        if self.data['loot']!=old['loot']:app.route=deepcopy(data['loot'])
        if self.data['full']!=old['full']:
            app.full_patrol_routes[self.key]=[r['p'] for r in data['full']]
            app.full_patrol_dwells[self.key]=[r['dwell'] for r in data['full']]
        if self.data['hold']!=old['hold']:app.hold60[self.key]=deepcopy(data['hold'])
        if self.data['avoid']!=old['avoid']:
            app.avoid50[self.key]=sorted(data['avoid'])
            app.md.avoid50=set(data['avoid'])
        if self.data['smart']!=old['smart']:app.vars['SMART_PATROL'][0].set(data['smart'])
        if self.data['density']!=old['density']:app.density25.set(data['density'])

    def save(self):
        app=self.app
        if app.md is not self.source or self.identity()!=self.owner or self.read_routes()!=self.baseline:
            return self.msg.set('主界面已更换地图、方案或路线，请重新打开编辑中心，未覆盖设置')
        if self.record:return self.msg.set('请先结束录制')
        if self.tab==0 and self.form_pending() and not self.edit_stop():return
        if self.tab in (1,2):
            kind,i=self.nodes[self.selected]
            if kind=='P':
                role,pad=self.roles[i]
                if self.role.get()!=role or self.pad.get()!=str(pad):
                    self.apply()
                    if self.pad.get()!=str(self.roles[i][1]):return
            elif self.role.get()!=self.rules['ropes'].get(self.selected,'双向'):
                self.apply()
        if self.chain and not messagebox.askyesno('未写入路线','当前点选步骤尚未写入路线。只保存其他设置？',parent=self.win):return
        self.sync()
        errors=a.check(self.graph,self.rules)
        if errors:return self.msg.set(errors[0])
        changed=self.original!=(self.roles,self.rules)
        pending=self.data!=self.baseline
        try:
            if changed:a.save(self.md,self.roles,self.rules,self.original)
            if pending:
                try:
                    self.transfer(self.data)
                    if app.save_config(quiet=True) is None:raise ValueError('主配置未保存，已保留草稿')
                except Exception:
                    self.transfer(self.baseline)
                    if changed:a.save(self.md,*self.original,(self.roles,self.rules))
                    raise
        except Exception as exc:
            self.msg.set(f'保存失败 · {exc}')
            return
        self.original=deepcopy((self.roles,self.rules))
        self.baseline=deepcopy(self.data)
        app._preview_signature=None
        for fn in ('_route_refresh','_full_route_refresh','_redraw_topo'):
            if hasattr(app,fn):getattr(app,fn)()
        self.badge.set('已保存' if not self.chain else '还有草稿')
        self.saved85=True
        self.msg.set('已保存 · 本次运行保留原参数，下次启动生效' if getattr(app,'mode',None)=='bot' else '已保存 · 下次启动巡逻生效')
        return True

    def close(self):
        if (self.dirty() or self.form_pending()) and not messagebox.askyesno('地图编辑中心','放弃尚未保存的更改？',parent=self.win):return
        self.stop_path()
        self.win.destroy()

