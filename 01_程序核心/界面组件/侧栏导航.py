"""V6.0 sidebar. All actions delegate to the existing application."""
import tkinter as tk
from tkinter import ttk
from 界面组件.界面公共组件 import C, APP_DIR
import 界面组件.主题设计 as astra_design

GROUPS = {
    '角色管理': ('角色方案','人物定位','技能管理','定点技能','平台与全图技能','抢怪技能','自动补给','增益管理','拾取设置'),
    '地图管理': ('地图库与收藏','地图设置','地图与数据','怪物检测'),
    '巡逻设置': ('定点挂机','平台巡逻','全图巡逻','抢怪模式','接花设置'),
    '数据分析': ('地图收藏','参数草稿','性能趋势','经验汇总','事件回放'),
    '系统设置': ('基础设置','双机连接','按键与补给','进阶设置','快捷键'),
}
PAGES = {
    '快速配置':('快速开始',None),'接花设置':('快速开始','接花'),
    '基础设置':('共用·基本设定',None),'地图设置':('共用·基本设定','地图'),
    '双机连接':('共用·基本设定','双机'),'人物定位':('共用·人物定位',None),
    '怪物检测':('共用·人物定位','怪物检测'),'按键与补给':('共用·按键喝水',None),
    '自动补给':('共用·按键喝水','补给'),'增益管理':('共用·按键喝水','增益'),
    '拾取设置':('共用·捡掉落物',None),'进阶设置':('共用·进阶',None),
    '快捷键':('共用·进阶','热键'), **{n:(n,None) for n in GROUPS['巡逻设置'][:4]}
}
ICONS = {'功能中心':'功能中心','快速配置':'快速开始','角色管理':'共用·人物定位','地图管理':'地图管理',
         '巡逻设置':'平台巡逻','智能学习':'智能学习','数据分析':'数据分析',
         '系统设置':'系统设置','技能管理':'技能管理','自动补给':'自动补给'}
ALIASES = {'会员':'自动补给','子弹':'自动补给','弹药':'自动补给','药水':'自动补给',
           '名牌':'人物定位','职业':'技能管理','录像':'事件回放','测谎':'进阶设置',
           '热键':'快捷键','HP':'自动补给','MP':'自动补给','神圣祈祷':'接花设置','键位':'快捷键','按键映射':'快捷键'}


def active(a):
    page = getattr(a,'_cur_page',None)
    part = getattr(a,'section55',None)
    if part=='技能':return '技能管理'
    if part=='会员补给':return '自动补给'
    return next((n for n,v in PAGES.items() if v==(page,part)),
                next((n for n,v in PAGES.items() if v==(page,None)),'实时画面'))


class Sidebar:
    def __init__(self,a,side,ctl,sb,menu):
        from 界面组件.界面框架55 import goto,monitor
        from 界面组件.管理中心 import open_center
        self.a,self.side,self.sb,self.menu = a,side,sb,menu
        self.drawer = self.compact = False
        self.padding = None
        self.scale85 = max(1.,side.winfo_fpixels("1i")/96)
        style=ttk.Style(side)
        style.configure('Tree.NavOn.TButton',background=C['selected'],foreground=C['cyan'])
        style.map('Tree.NavOn.TButton',background=[('active',C['btn_hi']),('!disabled',C['selected'])],foreground=[('!disabled',C['cyan'])])
        side.bind('<Configure>',self.fit,add='+')
        self.opened = {'巡逻设置'}
        self.pins = ['技能管理','自动补给']
        self.modified = set()
        self.buttons = a.nav55 = {}
        self.rows,self.stars,self.dots,self.heads = {},{},{},{}
        self.actions = {n:lambda p=p,s=s:goto(a,p,s) for n,(p,s) in PAGES.items()}
        self.actions.update({'地图库与收藏':a.open_map_library,
            '地图与数据':lambda:a.tools24.show(),'智能学习':lambda:open_center(a,APP_DIR),
            '教程中心':a.open_readme,
            '实时画面':a.show_home,'方案与详细状态':self.details,'录屏':a.btn_rec.invoke})
        for n in GROUPS['数据分析']:
            self.actions[n] = lambda n=n:a.hub85.open(n)
        for w in (a.nav,sb,a.side_canvas,a.btn_home,ctl):
            w.pack_forget()
        a.sidebar55=side
        self.ctl=ctl
        a.btn_loot_now.grid_forget()
        ctl.columnconfigure(1,weight=0,uniform='')
        a.btn_rec.grid_configure(columnspan=2)
        menu.add_command(label='立即补漏巡图',command=a.btn_loot_now.invoke)
        menu.add_command(label='默认 / 专注模式',command=lambda:monitor(a,not getattr(a,'monitor55',False)))
        self.top=tk.Frame(side,bg=C['side'])
        self.top.pack(fill='x',padx=9,pady=(10,7))
        self.fold=ttk.Button(self.top,text='«',width=3,command=self.toggle)
        self.fold.pack(side='right')
        self.query=tk.StringVar(master=side)
        self.search=ttk.Entry(self.top,textvariable=self.query,width=10)
        self.search.pack(side='left',fill='x',expand=True)
        self.hint=tk.Label(self.search,text='搜索功能   Ctrl K',fg=C['muted'],bg=C['card'],cursor='xterm')
        self.search.bind('<Configure>',self.fit_hint85,add='+')
        self.hint.bind('<Button-1>',self.focus)
        self.search.bind('<FocusIn>',lambda e:self.hint.place_forget())
        self.search.bind('<FocusOut>',lambda e:self.placeholder())
        self.placeholder()
        self.search.bind('<Escape>',lambda e:self.clear())
        self.search.bind('<Return>',lambda e:self.choose())
        self.search.bind('<Down>',lambda e:self.move())
        for key in ('<Control-k>','<Control-K>'):
            a.root.bind(key,self.focus,add='+')
        self.bottom=tk.Frame(side,bg=C['side'])
        self.bottom.pack(side='bottom',fill='x',padx=6,pady=4)
        mode=a.mode55=ttk.Combobox(self.bottom,state='readonly',values=['默认模式','专注模式','迷你模式'],width=10)
        mode.current(0)
        def change(*_):
            if mode.current()==2:
                mode.current(int(getattr(a,'monitor55',False)))
                a.show_mini()
            else:
                monitor(a,mode.current()==1)
        mode.bind('<<ComboboxSelected>>',change)
        a.drawer55=ttk.Button(self.bottom,text='方案与详细状态',command=self.details)
        a.drawer55.pack(fill='x',pady=1)
        mode.pack(fill='x',pady=1)
        self.main=tk.Frame(side,bg=C['side'])
        self.canvas=cv=tk.Canvas(self.main,bg=C['side'],bd=0,highlightthickness=0,width=1,yscrollincrement=12)
        scroll=ttk.Scrollbar(self.main,command=cv.yview)
        def scrollset(lo,hi):
            scroll.set(lo,hi)
            if float(lo)<=0 and float(hi)>=1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side='right',fill='y',before=cv)
        cv.config(yscrollcommand=scrollset)
        cv.pack(side='left',fill='both',expand=True)
        self.tree=t=tk.Frame(cv,bg=C['side'])
        item=cv.create_window(0,0,anchor='nw',window=t)
        cv.bind('<Configure>',lambda e:cv.itemconfigure(item,width=e.width))
        t.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')))
        def wheel(e):
            w=e.widget
            while isinstance(w,tk.Misc):
                if w is cv:
                    cv.yview_scroll(-3 if e.delta>0 else 3,'units')
                    return 'break'
                w=w.master
        a.root.bind('<MouseWheel>',wheel,add='+')
        self.results=tk.Listbox(side,exportselection=False,bg=C['side'],fg=C['fg'],selectbackground=C['selected'],highlightthickness=0,bd=0)
        self.results.bind('<ButtonRelease-1>',lambda e:self.choose())
        self.results.bind('<Return>',lambda e:self.choose())
        self.results.bind('<Escape>',lambda e:self.clear())
        from 界面组件.功能中心 import Hub, MODES
        a.hub85=Hub(a)
        self.actions['功能中心']=a.hub85.menu
        self.actions['技能管理']=lambda:a.hub85.open('当前模式技能')
        self.actions['角色方案']=lambda:a.hub85.open('方案管理')
        for key in MODES:self.actions[key]=lambda n=key:a.hub85.open(n)
        self.row('功能中心',t)
        self.row('快速配置',t)
        self.fav=tk.Frame(t,bg=C['side'])
        self.fav.pack(fill='x')
        self.separator(t)
        for name in ('角色管理','地图管理','巡逻设置','智能学习','数据分析','系统设置'):
            self.row(name,t)
            if name in GROUPS:
                group=tk.Frame(t,bg=C['side'])
                self.heads[name]=group
                for child in GROUPS[name]:
                    self.row(child,group,True)
        self.separator(t)
        self.row('教程中心',t)
        self.actions['更多工具']=self.more
        self.row('更多工具',t)
        self.query.trace_add('write',self.filter)
        self.favorites()
        self.layout()

    def fit(self,event=None):
        if event and event.widget is not self.side:return
        narrow=self.compact and not self.drawer
        height=self.side.winfo_height()
        pad=max(3 if narrow else 2,min(8,(height-545)//36))
        if pad==self.padding:return
        self.padding=pad
        style=ttk.Style(self.side)
        for base in ('Nav','NavOn'):
            style.configure('Tree.'+base+'.TButton',padding=(2 if narrow else 7,pad),anchor='center' if narrow else 'w')

    def separator(self,t):
        tk.Frame(t,height=1,bg=C['border']).pack(fill='x',padx=9,pady=5)

    def row(self,name,parent,child=False,pin=False):
        box=tk.Frame(parent,bg=C['side'])
        box.pack(fill='x',padx=5,pady=(0,1))
        if child or pin:
            star=tk.Button(box,text='★' if pin else '☆',fg=C['orange_t'],bg=C['side'],cursor='hand2',
                           width=2,bd=0,relief='flat',padx=0,pady=1,takefocus=True,
                           highlightcolor=C['cyan'],highlightbackground=C['side'],activebackground=C['selected'],
                           activeforeground=C['orange_t'],command=lambda:self.pin(name))
            star.pack(side='right')
            star.bind('<Return>',lambda e:star.invoke())
            if not pin:self.stars[name]=star
        dot=tk.Label(box,text='',bg=C['side'],fg=C['orange_t'],width=1)
        dot.pack(side='right')
        icon=ICONS.get(name)
        if icon and icon not in self.a.nav_images:
            self.a.nav_images[icon]=astra_design.symbol(self.a.root,icon)
        b=ttk.Button(box,text=('  └  ' if child else '  ')+name,style='Nav.TButton',
            image=self.a.nav_images[icon] if icon and not child else '',compound='left',
            command=lambda:self.click(name))
        b.pack(fill='x',expand=True)
        if not child and not pin:
            self._hint85(b,name)
        if not pin:
            self.rows[name]=box
            self.buttons[name]=b
            self.dots[name]=dot
        else:
            self.pinbuttons[name]=(b,dot)

    def _hint85(self,button,text):
        def hide(event=None):
            tip=getattr(button,'_tip85',None)
            if tip is not None:
                tip.destroy()
                button._tip85=None
        def show(event):
            if not self.compact or self.drawer:return
            hide()
            tip=button._tip85=tk.Toplevel(button,takefocus=False)
            tip.overrideredirect(True)
            tk.Label(tip,text=text,bg=C['btn_hi'],fg=C['fg'],padx=8,pady=4).pack()
            x=button.winfo_rootx()+button.winfo_width()+4
            tip.geometry(f"+{x}+{button.winfo_rooty()}")
        button.bind('<Enter>',show,add='+')
        for seq in ('<Leave>','<Unmap>','<ButtonPress-1>'):
            button.bind(seq,hide,add='+')

    def more(self):
        b=self.buttons['更多工具']
        self.menu.tk_popup(b.winfo_rootx()+b.winfo_width(),b.winfo_rooty())

    def save(self):
        if hasattr(self.a,'level'):
            self.a.save_ui('navigation55',dict(groups=sorted(self.opened),pins=self.pins[:],compact=self.compact))

    def restore(self,prefs):
        state=prefs.get('navigation55',{})
        if not isinstance(state,dict):return
        if isinstance(state.get('groups'),list):
            self.opened={n for n in GROUPS if n in state['groups']}
        if isinstance(state.get('pins'),list):
            self.pins=list(dict.fromkeys(n for n in state['pins'] if isinstance(n,str) and n in self.stars))
        self.compact=state.get('compact') is True
        self.layout()
        self.favorites()

    def favorites(self):
        for w in self.fav.winfo_children():w.destroy()
        self.pinbuttons={}
        self.separator(self.fav)
        tk.Label(self.fav,text='  常用收藏',font='AstraSmall',pady=4,bg=C['side'],fg=C['muted'],anchor='w').pack(fill='x')
        for n in self.pins:self.row(n,self.fav,pin=True)
        for n,b in self.stars.items():
            b.config(text='★' if n in self.pins else '☆',fg=C['orange_t'] if n in self.pins else C['muted'])
        self.paint()

    def pin(self,name):
        if name in self.pins:self.pins.remove(name)
        else:self.pins.append(name)
        self.favorites()
        self.save()

    def layout(self):
        a=self.a
        narrow=self.compact and not self.drawer
        self.side.config(width=round(min(1.36,self.scale85)*(260 if self.drawer else 68 if narrow else (210 if self.scale85>1.6 else 188))))
        self.fold.config(text='›' if narrow else '«', width=2)
        self.top.pack_configure(padx=6, pady=(7,5))
        self.fold.pack_configure(side='top' if narrow else 'right',fill='x' if narrow else 'none')
        self.padding=None
        self.fit()
        for w in (self.search,self.bottom,self.main,self.ctl,a.btn_home,self.sb,a.side_canvas,self.results):
            w.pack_forget()
        if not narrow:
            self.search.pack(side='left',fill='x',expand=True)
            self.bottom.pack(side='bottom',fill='x',padx=6,pady=4)
            self.ctl.pack(side='bottom',fill='x',padx=6)
        a.drawer55.config(text='‹ 返回导航' if self.drawer else '方案与详细状态')
        if self.drawer:
            self.sb.pack(side='right',fill='y')
            a.side_canvas.pack(fill='both',expand=True)
            return
        a.btn_home.config(text='' if narrow else '  实时画面')
        a.btn_home.pack(fill='x',padx=5,pady=2)
        if self.query.get().strip():
            self.results.pack(fill='both',expand=True)
        else:self.main.pack(fill='both',expand=True)
        if narrow:self.fav.pack_forget()
        else:self.fav.pack(after=self.rows['快速配置'],fill='x')
        for n,box in self.rows.items():
            if n in self.stars:continue
            suffix=(' ⌄' if n in self.opened else ' ›') if n in GROUPS else ''
            self.buttons[n].config(text=('' if n in ICONS else ('?' if n=='教程中心' else '⋯')) if narrow else '  '+n+suffix)
            if narrow:self.dots[n].pack_forget()
            else:self.dots[n].pack(side='right',before=self.buttons[n])
        for n,group in self.heads.items():
            if n in self.opened and not narrow:group.pack(after=self.rows[n],fill='x')
            else:group.pack_forget()
        self.paint()

    def toggle(self):
        self.compact=not self.compact if not self.drawer else False
        self.drawer=False
        self.query.set('')
        self.layout()
        self.save()

    def details(self):
        self.query.set('')
        self.drawer=not self.drawer
        self.layout()

    def click(self,n):
        if n in GROUPS:
            if self.compact or n not in self.opened:self.opened.add(n)
            else:self.opened.remove(n)
            self.compact=False
            self.layout()
            self.save()
            if n in self.opened:
                self.tree.update_idletasks()
                if self.heads[n].winfo_y()+self.heads[n].winfo_height()>self.canvas.canvasy(self.canvas.winfo_height()):
                    self.canvas.yview_moveto(self.rows[n].winfo_y()/max(1,self.tree.winfo_height()))
        else:
            self.actions[n]()
            self.paint()

    def draft_changed(self,old,new):
        if any(old[k]!=new[k] for k in ('route','dwell','avoid')):
            self.modified.add('全图巡逻')
        if old['loot']!=new['loot']:self.modified.add('拾取设置')
        for key,title in [('fixed','定点技能'),('grab','抢怪技能'),('platform','平台与全图技能')]:
            if old['skills'].get(key)!=new['skills'].get(key):
                self.modified.update((title,'技能管理'))
        if self.modified:self.a.dirty=True

    def paint(self):
        current=active(self.a)
        button=getattr(self.a,'save85',None)
        if button is not None:
            state='保存设置 ●' if getattr(self.a,'dirty',False) else ('已存·待停机' if getattr(self.a,'_deferred80',False) else '保存设置')
            if getattr(self.a,'_apply_error85',None) and not getattr(self.a,'dirty',False):
                state='重试生效'
            if button.cget('text')!=state:button.configure(text=state)
        if not getattr(self.a,'dirty',False):self.modified.clear()
        for n,b in self.buttons.items():
            selected=n==current or current in GROUPS.get(n,())
            style='Tree.NavOn.TButton' if selected else 'Tree.Nav.TButton'
            if b.cget('style')!=style:b.config(style=style)
            flag=n in self.modified or bool(self.modified.intersection(GROUPS.get(n,())))
            mark='●' if flag else ''
            if self.dots[n].cget('text')!=mark:self.dots[n].config(text=mark)
            if n in self.pinbuttons:
                p,d=self.pinbuttons[n]
                p.config(style=style)
                d.config(text=mark)

    def fit_hint85(self, event):
        from tkinter import font
        font85 = font.Font(root=self.side, font=self.hint.cget('font'))
        choices = ('搜索功能   Ctrl K','搜索  Ctrl K','Ctrl K')
        text = next((t for t in choices if font85.measure(t)+14 <= event.width),'搜索')
        self.hint.configure(text=text)

    def placeholder(self):
        if not self.query.get() and self.search.focus_get()!=self.search:
            self.hint.place(x=4,rely=.5,anchor='w')

    def focus(self,event=None):
        if getattr(self.a,'monitor55',False):
            from 界面组件.界面框架55 import monitor
            monitor(self.a,False)
        self.drawer=self.compact=False
        self.layout()
        self.search.focus_set()
        self.search.selection_range(0,'end')
        self.hint.place_forget()
        return 'break'

    def clear(self):
        self.query.set('')
        self.a.btn_home.focus_set()
        self.placeholder()

    def filter(self,*_):
        q=self.query.get().strip().casefold()
        self.hint.place_forget()
        self.results.delete(0,'end')
        self.matches=[]
        if not q:
            self.__dict__.pop("_search_widgets85",None)
        if q:
            seen=set()
            def add(title,fn):
                key=title.rsplit(' · ',1)[-1] if title.endswith(' · 地图编辑中心') else title
                if key in seen:return
                seen.add(key)
                self.matches.append(fn)
                self.results.insert('end',title)
            if q in ('boss','boss提醒','首领','艾利杰'):
                add('怪物检测 · BOSS 提醒',lambda:self.click('怪物检测'))
            if q in ('语音','语音提醒','人声','人声提醒','中文人声提醒'):
                import 界面组件.语音提醒 as voice_alert62
                add('中文人声提醒',lambda:voice_alert62.panel(self.a))
            if q in ('巡图拾取','巡图捡物','巡图','巡图路线'):
                add('地图编辑中心 · 巡图拾取',self.a.open_route_map)
            if q in ('子弹','弹药','会员','会员补给'):
                from 界面组件.界面框架55 import goto
                add('会员补给 · 火枪 / 标飞',lambda:goto(self.a,'共用·按键喝水','会员补给'))
            names=[n for n in self.actions if q in n.casefold()]
            names.extend(n for k,n in ALIASES.items() if q in k.casefold() and n not in names)
            for n in names:add(n,lambda n=n:self.click(n))
            from 界面组件.功能中心 import GROUPS as centers
            for title,labels in centers.items():
                if q in title and title not in self.actions:
                    add(title+' · 中心',lambda n=title:self.a.hub85.open(n))
                for label in labels:
                    if q in label and label not in self.actions and label not in ('编辑表格','按键检查','复制到其他模式'):
                        add(title+' · '+label,lambda n=label:self.a.hub85.open(n))
            for n in GROUPS:
                if q in n:add(n,lambda n=n:self.expand(n))
            for page,items in getattr(self.a,'jump_targets',{}).items():
                for title,target in items:
                    if q in title.casefold():
                        add(page.split('·')[-1]+' · '+title,lambda p=page,t=target:self.a._goto_control(p,t))
            if len(q)>=2:
                if not hasattr(self,"_search_widgets85"):
                    self._search_widgets85={p:tuple(self.searchable(box)) for p,box in self.a.pages.items()}
                for page,widgets in self._search_widgets85.items():
                    for child in widgets:
                        if not child.winfo_exists():continue
                        title=str(child.cget('text')).strip()
                        if q in title.casefold() and len(title)<60:
                            add(page.split('·')[-1]+' · '+title,lambda p=page,t=child:self.a._goto_control(p,t))
            if not self.matches:self.results.insert('end','  未找到功能 · Esc 返回')
            else:self.results.selection_set(0)
        if q:
            self.main.pack_forget()
            self.results.pack(fill='both',expand=True)
        else:
            self.results.pack_forget()
            if not self.drawer:self.main.pack(fill='both',expand=True)
        self.placeholder()

    def searchable(self,container):
        for child in container.winfo_children():
            if isinstance(child,(ttk.LabelFrame,ttk.Checkbutton,ttk.Label)) and (child.winfo_manager() or hasattr(child,"fold_parent")):
                yield child
            if isinstance(child,(ttk.Frame,tk.Frame,ttk.LabelFrame,tk.LabelFrame)):
                yield from self.searchable(child)

    def expand(self,n):
        self.opened.discard(n)
        self.click(n)

    def move(self):
        if getattr(self,'matches',None):self.results.focus_set()
        return 'break'

    def choose(self):
        if getattr(self,'matches',None):
            fn=self.matches[(self.results.curselection() or [0])[0]]
            self.clear()
            fn()
        return 'break'
