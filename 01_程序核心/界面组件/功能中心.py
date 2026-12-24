"""One navigation model. Editors own their data, shortcuts never switch the bot mode."""
import tkinter as tk
from tkinter import ttk, messagebox
from copy import deepcopy
import time
from 界面组件.界面公共组件 import C

SKILLS={'fixed':'定点挂机','platform':'平台巡逻','grab':'抢怪模式'}
GROUPS={
 '技能管理':('定点技能','平台与全图技能','抢怪技能','编辑表格','按键检查','复制到其他模式'),
 '角色方案':('方案管理','新建方案','角色与状态','人物定位'),
 '巡逻策略':('定点挂机','平台巡逻','全图巡逻','抢怪模式','地图编辑中心','当前模式技能'),
 '接花管理':('接花设置','地图选点','使用当前位置','运行状态'),
 '地图资源':('地图库与收藏','地图收藏','地图设置','怪物检测','地图编辑中心'),
 '角色辅助':('通用按键','自动补给','会员补给','增益管理','拾取设置'),
 '运行分析':('经验汇总','性能趋势','事件回放','参数草稿','智能学习'),
 '系统设置':('基础设置','双机连接','进阶设置','快捷键','提示音','查找设置')}
ANALYSIS=('地图收藏','参数草稿','性能趋势','经验汇总','事件回放')
MODES=dict(zip(GROUPS['技能管理'],SKILLS))
EXTRA={'会员补给':('共用·按键喝水','会员补给'),'通用按键':('共用·按键喝水','按键'),
       '提示音':('共用·进阶','提示音'),'人物定位':('共用·人物定位','角色定位')}
DEFAULT=('当前模式技能','方案管理','当前巡逻','接花设置','地图库与收藏','自动补给','经验汇总','基础设置')

def current(a):
    if a.mode=='bot':
        import 战斗与巡逻.核心运行 as bot
        mode,style=bot.MODE,bot.PATROL_STYLE
    else:
        mode=a.vars['MODE'][0].get()
        style=a.vars['PLAT_STYLE'][0].get()
    if mode=='world' or (mode=='platform' and style=='full'):return '全图巡逻'
    return SKILLS.get(mode,'定点挂机')

def skill_mode(page):
    return next((k for k,v in SKILLS.items() if v==page),'platform')

def copy_skills(a,src,dst):
    if src==dst or a.mode=='bot' or getattr(a,'_cd_job',None):return False
    from 主窗口与设置.攻击设置 import merge_preset
    rows=a.skills_by
    merged,count=merge_preset(rows[dst],deepcopy(rows[src]))
    if not count:return False
    rows[dst][:]=merged
    a.dirty=True
    a._skills_refresh_all()
    return True

def key_report(rows):
    keys={}
    issues=[]
    for row in rows:
        if not row.get('enabled',True):continue
        key=str(row.get('key') or '').strip().casefold()
        name=row.get('name') or '未命名技能'
        if not key:issues.append(name+' 未绑定按键')
        else:keys.setdefault(key,[]).append(name)
    issues.extend(k.upper()+' 重复绑定 '+'、'.join(v) for k,v in keys.items() if len(v)>1)
    return '\n'.join(issues) or ('未发现重复或空按键' if keys else '没有启用的技能')

class Hub:
    def __init__(self,a):
        self.a=a
        parent=a.page_tip.master
        self.bar=tk.Frame(parent,bg=C['page'])
        self.box=ttk.Combobox(self.bar,state='readonly',width=10,values=tuple(GROUPS))
        self.box.pack(side='left',padx=(0,5))
        self.box.bind('<<ComboboxSelected>>',lambda _:self.open(self.box.get()))
        self.tools=tk.Frame(self.bar,bg=C['page'])
        self.tools.pack(side='left',fill='x',expand=True)
        self.tools.bind('<Configure>',self.resize)
        self.note=ttk.Label(parent,foreground=C['cyan'])
        self.timer=None
        self.buttons=[]
        self.groups85={}
        self.active=None
        self.mode='platform'
        self.copy_menu=None

    def resize(self,e=None):
        width=e.width if e else max(320,self.tools.winfo_width())
        x=row=0
        for b in self.buttons:
            w=b.winfo_reqwidth()+3
            if x and x+w>width:row+=1;x=0
            b.place(x=x,y=row*(b.winfo_reqheight()+3))
            x+=w
        if self.buttons:self.tools.configure(height=(row+1)*(self.buttons[0].winfo_reqheight()+3))

    def flower(self):
        import 战斗与巡逻.增益计时 as buff_clock60
        text,action=buff_clock60.status(getattr(self.a,'bot_obj',None),time.time())
        self.note.config(text='神圣祈祷  '+(text or '暂无运行数据')+'    '+action)
        self.timer=self.bar.after(1000,self.flower)

    def render(self,group,label):
        if self.active==(group,label):return
        if self.timer is not None:
            self.bar.after_cancel(self.timer)
            self.timer=None
        self.note.pack_forget()
        if group is None:
            self.bar.pack_forget()
            self.active=None
            return
        self.box.set(group)
        self.active=(group,label)
        self.bar.pack(before=self.a.page_tip,fill='x',padx=14,pady=(0,5))
        if group in ('技能管理','接花管理','巡逻策略'):
            self.note.pack(before=self.a.page_tip,fill='x',padx=16)
            if group=='接花管理':self.flower()
            elif group=='技能管理':
                self.note.config(text='平台与全图共用技能表。修改单项后点「修改选取」，再保存设置。' if self.mode=='platform' else SKILLS[self.mode]+'独立技能表 · 修改单项后点「修改选取」，再保存设置。')
            else:self.note.config(text='切换页面仅查看设置。要切换运行模式，请在对应页面启用。')
        if group not in self.groups85:
            self.groups85[group]=[ttk.Button(self.tools,text=name,width=max(7,len(name)*2+2),
                                              command=lambda n=name:self.open(n)) for name in GROUPS[group]]
        buttons=self.groups85[group]
        if self.buttons is not buttons:
            for button in self.buttons:button.place_forget()
            self.buttons=buttons
        for name,button in zip(GROUPS[group],buttons):
            style='Teal.TButton' if name==label else 'TButton'
            if button.cget('style')!=style:button.configure(style=style)
        self.resize()

    def sync(self,page,section=None):
        from 界面组件.侧栏导航 import PAGES
        if page in SKILLS.values() and section=='技能':
            self.mode=skill_mode(page)
            return self.render('技能管理',list(MODES)[list(SKILLS).index(self.mode)])
        for group,names in GROUPS.items():
            for name in names:
                if EXTRA.get(name,PAGES.get(name))==(page,section):
                    return self.render(group,name)
        fallback={'共用·人物定位':'人物定位','共用·按键喝水':'通用按键'}
        if page in fallback:return self.open_group_label(fallback[page])
        self.render(None,None)

    def open_group_label(self,label):
        for group,names in GROUPS.items():
            if label in names:return self.render(group,label)

    def open(self,name):
        from 界面组件.界面框架55 import goto
        from 界面组件.侧栏导航 import PAGES
        a=self.a
        if name in GROUPS:
            name=DEFAULT[list(GROUPS).index(name)]
            if self.active:self.box.set(self.active[0])
        if name=='当前巡逻':name=current(a)
        if name in ('技能设置','当前模式技能'):
            return goto(a,SKILLS[skill_mode(current(a))],'技能')
        if name in MODES:return goto(a,SKILLS[MODES[name]],'技能')
        if name in EXTRA or name in PAGES:return goto(a,*EXTRA.get(name,PAGES.get(name)))
        if name in ANALYSIS:return a.tools24.show(ANALYSIS.index(name))
        if name=='地图编辑中心':
            from 地图与寻路.地图编辑器 import launch
            return launch(a,source='loot' if a._cur_page=='共用·捡掉落物' else 'full')
        if name=='按键检查':
            return messagebox.showinfo('技能按键检查',key_report(a.skills_by[self.mode]),parent=a.root)
        if name=='编辑表格':
            import 界面组件.操作辅助 as ease45
            return ease45.skill_table(a,self.mode)
        if name=='复制到其他模式':
            if self.copy_menu is not None:self.copy_menu.destroy()
            menu=self.copy_menu=tk.Menu(self.bar,tearoff=False)
            for title,mode in MODES.items():
                if mode!=self.mode:menu.add_command(label=title,command=lambda m=mode:self.copy(m))
            menu.tk_popup(self.bar.winfo_pointerx(),self.bar.winfo_pointery())
            return
        if name=='新建方案':
            import 配置与维护.方案管理 as plans60
            return plans60.create(a)
        if name=='方案管理':
            import 配置与维护.方案管理 as plans60
            return plans60.show(a,True)
        if name=='角色与状态':
            if not a.tree55.drawer:a.tree55.details()
            return
        if name=='地图选点':return a.pick_flower_on_map()
        if name=='使用当前位置':return a.set_flower_point()
        if name=='运行状态':
            import 战斗与巡逻.增益计时 as buff_clock60
            values=buff_clock60.status(getattr(a,'bot_obj',None),time.time())
            return messagebox.showinfo('接花状态','\n'.join(filter(None,values)) or '暂无接花数据',parent=a.root)
        if name=='查找设置':return a.tree55.focus()
        return a.tree55.actions[name]()

    def copy(self,dst):
        a=self.a
        if a.mode=='bot' or getattr(a,'_cd_job',None):
            return messagebox.showinfo('技能复制','请先停止运行和冷却测试。',parent=a.root)
        if messagebox.askyesno('复制技能','仅追加缺少的技能，保留目标已有设置。继续？',parent=a.root):
            if copy_skills(a,self.mode,dst):self.open(next(k for k,v in MODES.items() if v==dst))
            else:messagebox.showinfo('技能复制','没有可追加的技能。',parent=a.root)

    def menu(self):
        menu=tk.Menu(self.a.root,tearoff=False)
        for group,labels in GROUPS.items():
            sub=tk.Menu(menu,tearoff=False)
            for name in labels:
                if name in ('编辑表格','按键检查','复制到其他模式'):continue
                sub.add_command(label=name,command=lambda n=name:self.open(n))
            menu.add_cascade(label=group,menu=sub)
        old=getattr(self,'last_menu',None)
        if old is not None:old.destroy()
        self.last_menu=menu
        menu.tk_popup(self.a.root.winfo_pointerx(),self.a.root.winfo_pointery())

