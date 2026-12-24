"""Offline topology editing, with optional passive preview sampling."""
from copy import copy, deepcopy
import time
import tkinter as tk
from tkinter import ttk, messagebox
import 地图与寻路.地图导航规则 as a
import 战斗与巡逻.核心运行 as bot
import 地图与寻路.平台分析 as platform63
import 地图与寻路.路线预览 as rp
from 地图与寻路.寻路层 import NavGraph

COLORS={'普通':'#acc6dc','主平台':'#54e5c0','辅助':'#5bbcff','通行':'#f5c660','禁入':'#e6777a'}

from 地图与寻路.路线编辑中心 import Center, btn

def launch(app,source='full',tab=0):
    if not getattr(getattr(app,'md',None),'platforms',None):
        return messagebox.showinfo('地图编辑中心','请先加载地图',parent=app.root)
    old=getattr(app,'_center85',None)
    if old and old.win.winfo_exists():
        if old.source is not app.md or old.owner!=old.identity():
            old.close()
            if old.win.winfo_exists():return old
        else:
            old.win.deiconify()
            old.win.lift()
            old.selector.current(int(source=='loot'))
            old.change_source()
            old.switch(tab)
            return old
    try:
        editor=Editor(app,source)
        app._center85=editor
        if tab:editor.switch(tab)
        return editor
    except (ValueError, OSError, TypeError, KeyError) as exc:
        messagebox.showerror('读取地图失败',str(exc),parent=app.root)

class Editor(Center):
    def __init__(self,app,source='full'):
        self.app=app
        self.source=app.md
        self.md=copy(app.md)
        self.roles=platform63.load(self.md)
        self.rules=a.read(self.md)
        self.original=deepcopy((self.roles,self.rules))
        from 地图与寻路.地图预览 import value,num
        def draft(key):
            fallback=getattr(bot,key)
            return num(value(app,key,fallback),fallback)
        params=bot.physics(self.md,preview=(draft('SPEED_PCT'),draft('JUMP_PCT')),
                           preview_bonus=draft('SPEED_BONUS'))
        self.graph=NavGraph(self.md,params.copy(),bot.EXIT_ABOVE,
                            layer_cost=float(bot.LAYER_COST),tele=bot.teleport_skill())
        self.nodes=a.nodes(self.md)
        self.chain=[]
        self.history=[]
        self.selected=None
        self.record=False
        self.live=None
        self.pos=None
        self.trace=[]
        self.zoom=1
        self.offset=[0,0]
        self.win=w=tk.Toplevel(app.root)
        self.loot_graph=NavGraph(app.md,params,bot.EXIT_ABOVE,
                            layer_cost=float(bot.LAYER_COST),tele=bot.teleport_skill())
        self.setup_center(source)
        side=self.tools
        c=self.canvas
        button=btn
        def label(text):
            ttk.Label(side,text=text).pack(anchor='w',pady=(6,3))
        def row():
            r=ttk.Frame(side)
            r.pack(anchor='w',pady=3)
            return r
        def combo(r,items,width=9):
            box=ttk.Combobox(r,state='readonly',values=items,width=width)
            box.pack(side='left',padx=2)
            if items:box.current(0)
            return box
        side=self.props=ttk.Frame(self.tools)
        self.title=tk.StringVar(w,'平台与绳梯')
        ttk.Label(side,textvariable=self.title).pack(anchor='w')
        r=row()
        self.pick=combo(r,list(self.nodes),6)
        self.pick.bind('<<ComboboxSelected>>',lambda _:self.select(self.pick.get()))
        self.role=combo(r,platform63.ROLES)
        self.pad=ttk.Spinbox(r,from_=0,to=500,width=5)
        self.pad.pack(side='left')
        button(r,'应用属性',self.apply)
        label('平台留边 0–500 px · 单向梯仅允许直上或直下')
        side=self.instructions=ttk.Frame(self.tools)
        label('路线草稿  /  点击起点，再按顺序点选节点')
        r=row()
        self.mode=combo(r,['查看','指定','回正'],7)
        self.mode.bind('<<ComboboxSelected>>',lambda _:self.msg.set(
            '选好动作再点目标节点。回正路线从跌落点开始，终点选返回的战斗平台。'))
        self.kind=combo(r,['自动']+list(a.LABEL.values()))
        r=row()
        button(r,'加入选中点',lambda:self.add(self.pick.get()))
        self.steps=tk.Listbox(side,height=5,width=40,exportselection=False,bg='#101b21',fg='white')
        self.steps.pack(fill='x')
        button(r,'修改动作',self.change_action)
        label('已编排路线  /  同起终点与类型会覆盖')
        r=row()
        self.saved=combo(r,[],14)
        self.saved.bind('<<ComboboxSelected>>',self.load)
        button(r,'写入路线',self.commit)
        button(r,'删除',self.remove)
        side=self.simcontrols=ttk.Frame(self.tools)
        label('模拟起点 → 终点  /  使用当前角色参数')
        r=row()
        self.start=combo(r,list(self.nodes),6)
        self.end=combo(r,[n for n in self.nodes if n.startswith('P')],6)
        button(r,'设起点',lambda:self.start.set(self.pick.get()))
        button(r,'模拟',self.simulate)
        side=self.results=ttk.Frame(self.tools)
        self.report=tk.Listbox(side,width=40,height=5,exportselection=False,bg='#101b21',fg='white')
        self.report.pack(fill='both',expand=True)
        self.status=tk.StringVar(w,'等待读取预览')
        ttk.Label(side,textvariable=self.status,wraplength=310).pack(anchor='w',pady=6)
        label('滚轮缩放 · 右键拖动 · 双击平台选终点')
        label('录制前打开实时预览，手动走一段单向路线')
        c.bind('<Configure>',lambda _:self.draw())
        c.bind('<Button-1>',self.click)
        c.bind('<Double-1>',self.destination)
        c.bind('<B1-Motion>',self.link_preview)
        c.bind('<ButtonRelease-1>',self.link_end)
        c.bind('<Button-3>',self.right_press)
        c.bind('<ButtonRelease-3>',self.right_release)
        c.bind('<B3-Motion>',self.pan)
        c.bind('<MouseWheel>',self.wheel)
        w.bind('<Control-z>',lambda _:self.undo())
        self.sync()
        self.select(self.pick.get())
        self.switch(0)
        self.tick()

    def sync(self):
        self.md.roles63=self.roles
        self.md.avoid50=set(self.data['avoid']) | {i for i,(r,_) in self.roles.items() if r=='禁入'}
        self.md.atlas85=self.rules
        self.md.recover85=self.mode.get()=='回正'

    def select(self,n):
        self.selected=n
        self.pick.set(n)
        typ,i=self.nodes[n]
        self.title.set(n+('   平台用途与两侧留边' if typ=='P' else '   绳梯权限'))
        self.pad.configure(state='normal')
        self.pad.delete(0,'end')
        if typ=='P':
            self.role.configure(values=platform63.ROLES)
            self.role.set(self.roles[i][0])
            self.pad.insert(0,str(self.roles[i][1]))
        else:
            self.role.configure(values=a.PERMS)
            self.role.set(self.rules['ropes'].get(n,'双向'))
            self.pad.configure(state='disabled')
        self.draw()

    def apply(self):
        typ,i=self.nodes[self.selected]
        if typ=='P':
            s=self.pad.get()
            if not s.isdecimal() or len(s)>3 or int(s)>500:
                return self.msg.set('留边请输入 0 到 500 的整数')
            self.remember()
            self.roles[i]=(self.role.get(),int(s))
        else:
            self.remember()
            if self.role.get()=='双向':
                self.rules['ropes'].pop(self.selected,None)
            else:
                self.rules['ropes'][self.selected]=self.role.get()
        self.refresh()
        self.msg.set('属性已加入草稿，请保存设置。通行台阶不作为全图战斗站。')

    def set_chain(self,chain):
        self.remember()
        self.chain=chain
        self.refresh()

    def add(self,n,recorded=False):
        if n not in self.nodes or (self.chain and self.chain[-1][0]==n):return
        if any(p==n for p,k in self.chain):
            return self.msg.set('已有这个节点。折返段请单独录制。')
        k='自动' if recorded else next((key for key,v in a.LABEL.items() if v==self.kind.get()),'自动')
        self.set_chain(self.chain+[(n,k)])
        self.kind.current(0)
        if len(self.chain)==1:self.start.set(n)
        if n.startswith('P'):self.end.set(n)
        self.msg.set('已加入 '+n+'，完成后点「写入路线」，再保存设置')

    def refresh(self):
        self.stop_path()
        self.special85=None
        self.sync()
        self.trace=[]
        self.station_refresh()
        self.steps.delete(0,'end')
        for n,k in self.chain:
            self.steps.insert('end',n+'   '+a.LABEL.get(k,k))
        self.steps.see('end')
        self.saved.configure(values=list(self.rules['routes']))
        if self.saved.get() not in self.rules['routes']:self.saved.set('')
        self.draw()

    def load(self,event=None):
        key=self.saved.get()
        steps=self.rules['routes'][key]
        self.switch(4 if key.startswith('回正') else 3)
        if any(n not in self.nodes for u,v,_ in steps for n in (u,v)):
            return self.msg.set('路线包含旧地图节点，请删除这条路线后重录')
        self.start.set(steps[0][0])
        self.end.set(steps[-1][1])
        self.set_chain([(steps[0][0],'自动')]+[(b,k) for _,b,k in steps])

    def commit(self):
        if self.record:return self.msg.set('请先结束录制')
        if self.mode.get()=='查看' or len(self.chain)<2:
            return self.msg.set('请选择指定或回正，至少加入两个节点')
        steps=[[src,dst,k] for (src,_),(dst,k) in zip(self.chain,self.chain[1:])]
        key=self.mode.get()+' '+steps[0][0]+'→'+steps[-1][1]
        rules=deepcopy(self.rules)
        rules['routes'][key]=steps
        errors=a.check(self.graph,rules)
        if errors:return self.msg.set(errors[0]+'，请检查是否漏选了中间平台或绳梯')
        self.remember()
        self.rules=rules
        self.chain=[]
        self.refresh()
        self.saved.set(key)
        self.msg.set(key+' 已写入草稿，请保存设置')

    def remove(self):
        if self.saved.get() in self.rules['routes']:
            self.remember()
            del self.rules['routes'][self.saved.get()]
            self.chain=[]
            self.refresh()

    def audit(self):
        self.sync()
        errors=a.check(self.graph,self.rules)
        route=[r['p'] for r in self.data['full']]
        stops=[i for i in route if i in self.roles and platform63.station(self.md,i)]
        self.report.delete(0,'end')
        for i in route:
            if i not in stops:errors.append(f'P{i} 已禁入、仅通行或不存在')
        for key,steps in self.rules['routes'].items():
            if not steps or steps[0][0] not in self.nodes or steps[-1][1] not in self.nodes:
                continue
            self.md.recover85=key.startswith('回正')
            path=self.graph.path(self.nodes[steps[0][0]],self.nodes[steps[-1][1]][1],prefer_safe_transfers=True)
            if not path or [a.name(e.to) for e in path]!=[b for _,b,_ in steps]:
                errors.append(key+' 实际规划与草稿不一致')
        self.md.recover85=False
        for i,j in zip(stops,stops[1:]+stops[:1]):
            if self.graph.path(('P',i),j,prefer_safe_transfers=True) is None:
                errors.append(f'P{i} → P{j} 无法到达')
        for item in errors:self.report.insert('end',item)
        self.msg.set(f'已查 {len(stops)} 个手动站点、{len(self.rules["routes"])} 条路线，发现 {len(errors)} 项异常')
        return errors

    def simulate(self):
        self.sync()
        src=self.nodes[self.start.get()]
        dst=self.nodes[self.end.get()][1]
        graph=self.loot_graph if self.mode_key=='loot' and self.mode.get()=='查看' else self.graph
        path=graph.path(src,dst,prefer_safe_transfers=graph is self.graph)
        self.report.delete(0,'end')
        self.stop_path()
        self.special85=None
        self.trace=path or []
        if path:
            lines=rp.geometry(graph,path,self.origin85(src))
            self.special85=([(lines,'模拟')],False)
            self.trace=[]
        self.summary.set('模拟测试')
        self.draw()
        if path is None:return self.msg.set('不可达，请检查平台禁入和绳梯方向')
        for e in path:
            self.report.insert('end',f'{a.name(e.frm)} → {a.name(e.to)}   {a.action(e)}'+('   x='+str(round(e.x)) if e.x is not None else ''))
        self.msg.set(f'模拟完成，共 {len(path)} 步。仅检查地图连通和动作，不发送按键。')
        return path

    def toggle(self):
        if not self.record:
            if self.mode.get()=='查看':self.mode.set('指定')
            self.set_chain([])
            self.last=None
        self.record=not self.record
        self.rec.config(text='结束录制' if self.record else '录制路线')

    def tick(self):
        if self.app.md is not self.source or self.identity()!=self.owner:
            self.record=False
            self.rec.config(state='disabled',text='地图已切换')
            self.msg.set('主窗口已切换地图或方案，旧草稿暂停保存，请切回或重新打开。')
            return
        stamp,st=getattr(self.app,'atlas_sample85',(0,None))
        fresh=(0<=time.monotonic()-stamp<.6 and
               str(getattr(st,'map_id85',self.md.id))==str(self.md.id) and
               getattr(st,'source_epoch85',None) in (None,getattr(self.app,'_source_epoch',0)))
        node=a.capture(st) if fresh else None
        self.pos=(st.x,st.y) if node in self.nodes and st.x is not None and st.y is not None else None
        if hasattr(self,'layers85'):self.layers85.observe(stamp,self.pos)
        if self.record and node and stamp!=self.last:
            self.last=stamp
            self.add(node,True)
        motion=getattr(getattr(self.app,'bot_obj',None),'motion',None)
        t,reason,path=getattr(motion,'atlas_plan85',(0,'',()))
        self.live=path if time.monotonic()-t<2 else ()
        self.status.set(('录制中  ' if self.record else '')+(node or '等待可靠定位')+'  '+
            (reason if time.monotonic()-t<2 else '')+'  '+' → '.join(a.action(e) for e in self.live[:4]))
        current=(self.pos,self.live)
        if current!=getattr(self,'last_render',None) and not self.canvas.find_withtag('dragline'):
            self.last_render=current
            self.draw()
        self.win.after(100 if self.record else 300,self.tick)

    def reset(self):
        self.zoom=1
        self.offset=[0,0]
        self.draw()

    def pan(self,e):
        self.offset[0]+=e.x-self.drag[0]
        self.offset[1]+=e.y-self.drag[1]
        self.drag=e.x,e.y
        self.draw()

    def wheel(self,e):
        old=self.zoom
        self.zoom=max(.5,min(12,old*(1.2 if e.delta>0 else 1/1.2)))
        for i,v in enumerate((e.x-self.canvas.winfo_width()/2,e.y-self.canvas.winfo_height()/2)):
            self.offset[i]=v+(self.offset[i]-v)*self.zoom/old
        self.draw()

    def hit(self,e):
        for item in reversed(self.canvas.find_overlapping(e.x-5,e.y-5,e.x+5,e.y+5)):
            for tag in self.canvas.gettags(item):
                if tag in self.nodes:return tag

    def click(self,e):
        if self.tab==0:return self.route_press(e)
        n=self.hit(e)
        if n:
            self.select(n)
            if self.mode.get()!='查看':self.add(n)

    def link_preview(self,e):
        if self.tab==0:return self.route_move(e)
        if self.mode.get()=='查看' or not self.chain or self.record:return
        self.canvas.delete('dragline')
        if self.chain[-1][0] not in self.points:return
        x,y=self.points[self.chain[-1][0]]
        self.canvas.create_line(x,y,e.x,e.y,arrow='last',fill='#c69aff',width=2,tags='dragline')

    def link_end(self,e):
        if self.tab==0:
            if self.moving and self.moving[2]:self.refresh()
            self.moving=None
            return
        if not self.canvas.find_withtag('dragline'):return
        self.canvas.delete('dragline')
        n=self.hit(e)
        if n:
            self.select(n)
            self.add(n)

    def destination(self,e):
        n=self.hit(e)
        if n and n.startswith('P'):self.end.set(n)

    def draw(self):
        c=self.canvas
        c.delete('all')
        w,h=c.winfo_width(),c.winfo_height()
        ps=self.md.platforms
        x0,x1=min(p.x_min for p in ps),max(p.x_max for p in ps)
        y0,y1=min(p.y for p in ps),max(p.y for p in ps)
        scale=max(.01,min((w-75)/max(1,x1-x0),(h-100)/max(1,y1-y0)))*self.zoom
        def xy(x,y):
            return (w/2+self.offset[0]+(x-(x0+x1)/2)*scale,
                    h/2+self.offset[1]+(y-(y0+y1)/2)*scale)
        self.project85=xy
        self.base_map(w,h,scale,xy)
        from 地图与寻路.地图图层 import tag_xy
        taken=[]
        points={}
        for l in self.md.ladders:
            n='L'+str(l.id)
            points[n]=xy(l.x,(l.y1+l.y2)/2)
            if not self.layers85.on('绳梯'):continue
            mode=self.rules['ropes'].get(n,'双向')
            col='#ffffff' if n==self.selected else '#eb707a' if mode=='禁用' else '#55c9c4'
            c.create_line(*xy(l.x,l.y1),*xy(l.x,l.y2),width=3,fill=col,tags=n)
            c.create_text(*points[n],anchor='w',text=' '+n+' '+mode,fill=col,tags=n)
        for p in ps:
            n='P'+str(p.id)
            col=COLORS[self.roles[p.id][0]]
            x,y=points[n]=xy(p.center_x,p.y)
            if self.tab==0:col='#eed479'
            for seg in p.segments or [dict(x1=p.x_min,x2=p.x_max,y1=p.y,y2=p.y)]:
                c.create_line(*xy(seg['x1'],seg['y1']),*xy(seg['x2'],seg['y2']),fill='#c9d1d4' if self.tab==0 else col,width=2 if self.tab==0 else 5 if n==self.selected else 3,tags=n)
            if self.layers85.on('平台编号'):
                c.create_text(*tag_xy(x,y,taken),text=n,fill='white' if n==self.selected else col,tags=n)
        self.points=points
        self.stops_map(xy)
        if self.special85:
            rp.draw(c,self.special85[0],xy,-1,self.special85[1],tint='#d68bff' if '接花' in self.summary.get() else None)
            paths=[lines for lines,_ in self.special85[0] if lines]
            if paths:
                goal=paths[-2][-1][2] if self.special85[1] and len(paths)>1 else paths[-1][-1][2]
                for label,pos in [('起点',paths[0][0][1]),('目标',goal)]:
                    x,y=xy(*pos)
                    c.create_text(x,y-14,text=label,fill='#fff6ac')
        for path in (self.trace,self.live if not self.special85 and not self.trace and self.tab else []):
            if not path or any(a.name(e.frm) not in points or a.name(e.to) not in points for e in path):
                continue
            graph=self.loot_graph if self.mode_key=='loot' and self.mode.get()=='查看' else self.graph
            lines=rp.geometry(graph,path,self.origin85(path[0].frm))
            rp.draw(c,[(lines,'')],xy,0,False)
        if self.tab in (3,4) and not self.special85 and self.chain:
            draft=self.draft85(self.chain)
            rp.draw(c,draft,xy,-1,False)
            for (u,_),(_,detail) in zip(self.chain,draft):
                if '未找到路径' in detail:
                    x,y=points[u]
                    c.create_text(x,y+16,text='不可达',fill='#ff7373')
        self.layers85.paint(xy)
        if self.pos:
            x,y=xy(*self.pos)
            c.create_oval(x-5,y-5,x+5,y+5,fill='white')
        if not self.tab:return
        c.create_text(12,14,anchor='w',fill='#b2c8d5',text='白点 人物    彩线 移动动作    虚线 回程或传送    红字 不可达')
        for i,(txt,col) in enumerate(COLORS.items()):
            c.create_text(18+i*82,h-15,anchor='w',fill=col,text='━ '+txt)

