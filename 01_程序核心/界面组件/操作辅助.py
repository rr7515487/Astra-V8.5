"""Tk V4.5. Editors change drafts only until the main Save action."""
from 配置与维护 import 目录布局 as _layout
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from pathlib import Path
from copy import deepcopy
from contextlib import closing
from collections import Counter,deque
import json,math,sqlite3,time
import 数据与分析.国服数据 as cn_data

def enabled(row):
    return row.get('enabled',True) and bool(row.get('key'))

def level_rows(row):
    if not row.get('cn_id'):return {}
    try:
        with closing(cn_data.connect()) as db:
            return {str(r['lv']):dict(r) for r in db.execute('select * from skill_data where id=? order by lv',(row['cn_id'],))}
    except sqlite3.Error:return {}

def set_level(row,record):
    if row.get('cn_id')!=record['id']:raise ValueError('技能编号不匹配')
    props=cn_data.fields(record)
    props.pop('name',None)
    if row.get('type') in ('control','teleport'):props.pop('type',None)
    if 'type' in props:props['type']='aoe' if props['type']=='群攻' else 'single'
    row.update(props,cn_lv=record['lv'])
    row['ry']=max(row.get('up',0),row.get('down',0))

def release_label85(mode,r):
    import 战斗与巡逻.核心运行 as bot
    if not enabled(r):return '未启用' if r.get('key') else '未设键'
    if mode not in ('platform','fixed') or r.get('type') not in ('single','aoe'):return '点按'
    if mode=='fixed' and r.get('name','').strip() in ('组合技能','游戏组合键'):return '点按'
    try:return '条件长按' if bot.patrol_can_hold(r) else '点按'
    except (ValueError,TypeError):return '待检查'

def skill_table(a,mode):
    from 界面组件.界面公共组件 import KEY_CHOICES,SKILL_TYPES_ZH
    if a.mode=='bot':return messagebox.showinfo('技能表','请先停止挂机。')
    w=tk.Toplevel(a.root);w.title('技能表 · '+{'fixed':'定点','grab':'抢怪','platform':'平台巡逻'}[mode])
    w.transient(a.root);w.grab_set()
    cols=['启用','技能','等级','按键','类型','水平','上','下','身后','至少','冷却秒','等待秒','释放','范围来源']
    grid=ttk.Treeview(w,columns=cols,show='headings',height=8,selectmode='browse')
    for k,width in zip(cols,[44,108,55,80,50,52,42,42,42,45,58,58,60,82]):
        grid.heading(k,text=k);grid.column(k,width=width,minwidth=35,anchor='center')
    grid.pack(fill='both',expand=True,padx=10,pady=8)
    ttk.Label(w,text="条件长按需满足站位和目标条件。无冷却且等待为零，或兼容旧方案的强力攻击、群体攻击，才可能长按。",wraplength=780).pack(anchor="w",padx=12)
    info=ttk.Label(w,wraplength=780);info.pack(anchor='w',padx=12)
    cv=tk.Canvas(w,height=105,bg='#14232a',highlightthickness=0);cv.pack(fill='x',padx=10,pady=6)
    rows=a.skills_by[mode]
    def selected():
        return int(grid.selection()[0]) if grid.selection() else None
    def detail(*_):
        cv.delete('all')
        i=selected()
        if i is None:return
        r=rows[i];db=level_rows(r).get(str(r.get('cn_lv')),{})
        x=float(r.get('rx') or 0);b=float(r.get('back') or 0) if r.get('face',True) else x
        up=float(r.get('up',r.get('ry',0)) or 0);down=float(r.get('down',r.get('ry',0)) or 0)
        s=min(340/max(1,x,b),44/max(1,up,down))
        cv.create_rectangle(390-b*s,50-up*s,390+x*s,50+down*s,fill='#175c5d',outline='#6dffdc')
        cv.create_text(390,50,text='● →',fill='white')
        cv.create_text(8,88,anchor='w',text=f'右向示意    前 {x:g}   后 {b:g}   上 {up:g}   下 {down:g}',fill='white')
        keys=Counter(str(j.get('key')).lower() for j in rows if enabled(j))
        duplicates='、'.join(k for k,v in keys.items() if v>1)
        info.config(text=f"{r.get('name')}   国服 ID {r.get('cn_id','—')}   目标上限 {db.get('mobs') or '—'}   MP {db.get('mp') or '—'}    "+('按键冲突 '+duplicates if duplicates else '单击启用列切换，双击其他列编辑，按键列可直接按键。'))
    def refresh(i=0):
        grid.delete(*grid.get_children())
        for j,r in enumerate(rows):
            auto=level_rows(r).get(str(r.get('cn_lv')))
            values=cn_data.fields(auto) if auto else {}
            dims=[k for k in ('rx','up','down','back') if k in values]
            source='国服' if dims and all(values[k]==r.get(k) for k in dims) else '手动/预设'
            release=release_label85(mode,r)
            grid.insert('', 'end',iid=str(j),values=['✓' if r.get('enabled',True) else '—',r.get('name'),r.get('cn_lv','—'),r.get('key') or '未设',SKILL_TYPES_ZH.get(r.get('type'),'—')]+[r.get(k,'') for k in ('rx','up','down','back','min','cd','wait')]+[release,source])
        if rows:grid.selection_set(str(i));grid.see(str(i))
        detail()
    def commit(i,fn):
        r=deepcopy(rows[i]);fn(r)
        rows[i]=r
        a._sk_do(mode,a._skill_refresh,i)
        a.dirty=True
        refresh(i)
    def reset():
        i=selected()
        if i is None:return
        rec=level_rows(rows[i]).get(str(rows[i].get('cn_lv')))
        if not rec:return messagebox.showinfo('国服参数','当前技能没有对应的国服记录。',parent=w)
        commit(i,lambda r:set_level(r,rec))
    def click(e,double=False):
        item=grid.identify_row(e.y);col=grid.identify_column(e.x)
        if not item or col in ('','#0'):return
        i=int(item);n=int(col[1:])-1
        if n==0:
            if not double:commit(i,lambda r:r.update(enabled=not r.get('enabled',True)))
            return 'break'
        if not double:return
        r=rows[i]
        if n in (1,13):return
        records=level_rows(r)
        if n==2 and not records:return messagebox.showinfo('等级','先从国服技能库绑定技能。',parent=w)
        if n==12 and (mode!='platform' or r.get('type') not in ('aoe','single')):
            return messagebox.showinfo('释放方式','长按只适用于平台巡逻的单体和群攻。',parent=w)
        choices={2:list(records),3:['']+KEY_CHOICES,4:list(SKILL_TYPES_ZH.values()),12:['点按','长按']}
        if n in choices:
            pop=tk.Toplevel(w);pop.title(cols[n]);pop.transient(w);pop.grab_set()
            box=ttk.Combobox(pop,state='readonly',values=choices[n],width=20);box.pack(padx=18,pady=16)
            box.set(str(grid.item(item,'values')[n]))
            def apply(*_):
                v=box.get()
                if v not in choices[n]:return
                def update(t):
                    if n==2:set_level(t,records[v])
                    elif n==3:t['key']=v
                    elif n==4:t['type']=next(k for k,label in SKILL_TYPES_ZH.items() if label==v)
                    elif v=='长按':t.update(wait=0,cd=0)
                    else:t['wait']=t.get('wait') or .7
                commit(i,update);close()
            def close():
                pop.destroy();w.grab_set()
            pop.protocol('WM_DELETE_WINDOW',close)
            if n==3:
                def record(event):
                    k=event.keysym.lower()
                    k={'control_l':'ctrl','control_r':'ctrl','prior':'pageup','next':'pagedown'}.get(k,k.split('_')[0])
                    if k in KEY_CHOICES:box.set(k);return 'break'
                box.bind('<KeyPress>',record)
                ttk.Label(pop,text='空白可清除按键').pack()
            ttk.Button(pop,text='确定',command=apply).pack(pady=6)
            box.focus_set()
        else:
            k=('rx','up','down','back','min','cd','wait')[n-5]
            ask=simpledialog.askinteger if k=='min' else simpledialog.askfloat
            val=ask(cols[n],cols[n],initialvalue=r.get(k,0),minvalue=1 if k in ('rx','min') else 0,maxvalue=99 if k=='min' else 3600,parent=w)
            if val is None or not math.isfinite(val):return
            def change(t):
                t[k]=val
                if k in ('up','down'):t['ry']=max(t.get('up',0),t.get('down',0))
            commit(i,change)
    grid.bind('<<TreeviewSelect>>',detail);grid.bind('<Button-1>',click)
    grid.bind('<Double-1>',lambda e:click(e,True))
    ttk.Button(w,text='恢复本级国服参数',command=reset).pack(side='left',padx=10,pady=8)
    ttk.Button(w,text='完成 · 返回后保存设置',command=w.destroy).pack(side='right',padx=10)
    refresh()
    return w

def read(path):
    try:
        obj=json.loads(path.read_text('utf8'))
        return obj if isinstance(obj,dict) else {}
    except (ValueError,OSError):return {}

def write(path,data):
    from 配置与维护.配置存储 import atomic
    atomic(path,json.dumps(data,ensure_ascii=False,allow_nan=False).encode())

def prefs():
    from 界面组件.界面公共组件 import CONFIG_PATH
    return _layout.locate(Path(CONFIG_PATH).parent/'界面45.json')

def mark(kind,item,toggle=False):
    d=read(prefs());items=d.get(kind,[])
    d[kind]=([item] if not toggle or item not in items else [])+[i for i in items if i!=item]
    write(prefs(),d)

def share(plan,profile):
    plan=deepcopy(plan)
    for k in ('TAG_DX TAG_DY BODY_TAG_OFFSET NAMETAG_PATH BODY_PATH BODY_FACING FEATURE_LEFT_PATH FEATURE_RIGHT_PATH PLAYER_BY_YOLO SPEED_PCT JUMP_PCT KEY_JUMP KEY_HP_POT KEY_MP_POT USE_HP_CHECK HP_POT_BELOW MP_POT_BELOW BUFFS').split():
        if k in profile:plan[k]=deepcopy(profile[k])
    for k in ('SKILLS','PLAT_SKILLS','GR_SKILLS'):
        src={s['cn_id']:s for s in profile.get(k,[]) if s.get('cn_id')}
        for row in plan.get(k,[]):
            ref=src.get(row.get('cn_id'))
            if not ref:continue
            if ref.get('key'):row['key']=ref['key']
            if ref.get('cn_lv')!=row.get('cn_lv'):
                r=level_rows(row).get(str(ref.get('cn_lv')))
                if r:set_level(row,r)
    return plan

def groups(a):
    w=tk.Toplevel(a.root);w.title('角色与地图方案')
    g=ttk.Treeview(w,columns=('地图','方案'),selectmode='browse')
    for k in ('地图','方案'):g.heading(k,text=k)
    g.heading('#0',text='角色');g.pack(fill='both',expand=True)
    nodes={};names={}
    from 主窗口与设置.地图设置 import display_map_name
    for name,p in a.plans.items():
        role=p.get('PROFILE') or a.profile
        if role not in nodes:nodes[role]=g.insert('','end',text=role,open=True)
        mid=Path(p.get('MAP_JSON') or '').stem
        child=g.insert(nodes[role],'end',values=((display_map_name(mid) if mid.isdigit() else '') or mid,name))
        names[child]=name
        if name==a.plan:g.selection_set(child);g.see(child)
    def go(*_):
        n=names.get(g.selection()[0]) if g.selection() else None
        if n:w.destroy();a.switch_plan(n)
    g.bind('<Double-1>',go)
    role=a.profile
    flag=tk.BooleanVar(w,value=role in read(prefs()).get('shared',[]));w.flag=flag
    ttk.Checkbutton(w,text=f'{role} · 切换方案时共享定位、移动、药水、增益及同模式同技能等级和按键',variable=flag,command=lambda:mark('shared',role,True)).pack()
    ttk.Button(w,text='切换到选中方案',command=go).pack(side='left')
    ttk.Button(w,text='复制当前方案',command=lambda:(w.destroy(),a.duplicate_plan())).pack(side='right')
    return w

def inspect_map(w,fn):
    if not fn:return
    from 界面组件.界面公共组件 import MapData,APP_DIR,mob_name,Image,ImageTk,cv2
    try:
        md=MapData(str(_layout.locate(Path(APP_DIR)/'地图库')/fn))
        img=md.render_topology(.35,show_minimap=True)
        raw=Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB))
        counts=Counter(m['id'] for m in md.mobs)
    except Exception as ex:return messagebox.showerror('地图预览',str(ex),parent=w)
    p=tk.Toplevel(w);p.title(fn)
    ttk.Label(p,text=f'{len(md.platforms)} 个平台 · {len(md.mobs)} 个刷新点    '+'    '.join(f'{mob_name(k) or k} × {v}' for k,v in counts.items()),wraplength=700).pack()
    c=tk.Canvas(p,width=720,height=450,bg='#122128');c.pack(fill='both',expand=True)
    def draw(z):
        c.z=max(.1,min(4,z));c.delete('all')
        c.photo=ImageTk.PhotoImage(raw.resize(tuple(max(1,int(i*c.z)) for i in raw.size)))
        c.create_image(0,0,image=c.photo,anchor='nw');c.configure(scrollregion=c.bbox('all'))
    draw(min(720/raw.width,450/raw.height))
    c.bind('<MouseWheel>',lambda e:draw(c.z*(1.2 if e.delta>0 else 1/1.2)))
    c.bind('<Button-1>',lambda e:c.scan_mark(e.x,e.y))
    c.bind('<B1-Motion>',lambda e:c.scan_dragto(e.x,e.y,gain=1))
    ttk.Label(p,text='滚轮缩放 · 左键拖动画面').pack()
    return p

def preflight(a,start=False):
    if hasattr(a,'q_checks'):
        from 配置与维护.启动检查 import review
        return review(a,start)
    mode=a.vars['MODE'][0].get()
    rows=a.skills_by.get(mode,[])
    keys=Counter(s['key'].lower() for s in rows if enabled(s))
    errors=[];notes=[]
    if not a.md:errors.append('尚未载入地图')
    if not any(enabled(s) and s.get('type')!='teleport' for s in rows):errors.append('没有启用且已绑定按键的攻击技能')
    for k,v in keys.items():
        if v>1:notes.append('重复按键 '+k)
    if not start:
        notes.extend('未绑定 '+s.get('name','') for s in rows if s.get('enabled',True) and not s.get('key'))
    msg='\n'.join(errors+notes) or '地图已载入，技能按键检查通过。启动时另行检查连接与平台。'
    if start and not errors:return not notes or messagebox.askyesno('仍要启动？',msg)
    messagebox.showinfo('地图与技能检查',msg)
    return False

def snapshot(a):
    fields='DYNAMIC_SKILLS40 SMART_PATROL DENSITY_ORDER PLAT_PLATFORM PLAT_X_MIN PLAT_X_MAX PLAT_X HOME_PLATFORM PATROL_SKIP_EMPTY_TIMED'.split()
    mid=str(a.md.id) if a.md else ''
    return deepcopy(dict(skills=a.skills_by,avoid=getattr(a,'avoid50',{}).get(mid,[]),route=a.full_patrol_routes.get(mid,[]),
        dwell=a.full_patrol_dwells.get(mid,[]),loot=a.route,
        fields={k:a.vars[k][0].get() for k in fields if k in a.vars}))

def scope(a):
    from hashlib import sha256
    key=json.dumps([a.profile,a.plan,a.vars['MAP_JSON'][0].get(),str(a.md.id) if a.md else ''])
    return _layout.locate(prefs().parent/'草稿45')/(sha256(key.encode()).hexdigest()+'.json')

def track(a,saved=False):
    path=scope(a);data=snapshot(a)
    if saved or path!=getattr(a,'draft45',None):
        a.draft45=path;a.prev45=data;a.undo45=deque(maxlen=20);a.redo85=deque(maxlen=20)
        if saved:path.unlink(missing_ok=True)
        elif path.exists():a.log('有未恢复的技能与路线草稿，打开更多工具选择恢复。')
    elif data!=a.prev45:
        write(path,data)
        if hasattr(a,'tree55'):a.tree55.draft_changed(a.prev45,data)
        a.redo85.clear()
        a.undo45.append(a.prev45);a.prev45=data

def restore(a,undo=False):
    if a.mode=='bot':return
    if undo or scope(a)!=getattr(a,'draft45',None):track(a)
    redo=undo=='redo'
    src,dst=(a.redo85,a.undo45) if redo else (a.undo45,a.redo85)
    d=(src[-1] if src else {}) if undo else read(a.draft45)
    if not d or d==a.prev45:return messagebox.showinfo('草稿','没有可恢复的改动。')
    try:
        d.setdefault('avoid',a.prev45['avoid'])
        if not isinstance(d['avoid'],list) or not all(type(i) is int for i in d['avoid']):raise ValueError()
        if d.keys()!=a.prev45.keys() or d['fields'].keys()!=a.prev45['fields'].keys():raise ValueError()
        if d['skills'].keys()!=a.skills_by.keys() or not all(isinstance(v,list) and all(isinstance(r,dict) for r in v) for v in [*d['skills'].values(),d['loot']]):raise ValueError()
        if not all(isinstance(v,list) for v in [d['route'],d['dwell']]):raise ValueError()
    except (ValueError,TypeError,AttributeError):
        return messagebox.showerror('草稿','草稿格式不匹配')
    if not undo and not messagebox.askyesno('恢复草稿','替换当前技能、巡逻和拾取路线？保存设置后生效。'):return
    if undo:
        src.pop()
        dst.append(a.prev45)
    else:
        a.redo85.clear()
        a.undo45.append(a.prev45)
    mid=str(a.md.id) if a.md else ''
    a.skills_by=deepcopy(d['skills']);a.skills=a.skills_by['fixed']
    if mid:
        a.avoid50[mid]=list(d['avoid']);a.md.avoid50=set(d['avoid'])
    if mid:a.full_patrol_routes[mid]=list(d['route']);a.full_patrol_dwells[mid]=list(d['dwell'])
    a.route=deepcopy(d['loot'])
    for k,v in d['fields'].items():a.vars[k][0].set(v)
    a._skills_refresh_all();a._full_route_refresh();a._route_refresh()
    a.dirty=True;a.prev45=snapshot(a);write(a.draft45,a.prev45)

def simplify(a,on):
    for name,b in a.nav_btns.items():
        if name in ('共用·进阶','抢怪模式','共用·捡掉落物'):
            if on:b.grid_remove()
            else:b.grid()
    a.simple45=on

def install(a):
    import 数据与分析.复盘工具 as review40
    def tick():
        try:
            if a.mode!='bot':track(a)
        except (tk.TclError,ValueError,AttributeError):pass
        except OSError as ex:
            a.log('草稿写入失败，稍后重试 '+str(ex))
            a.root.after(15000,tick)
            return
        a.root.after(1800,tick)
    tick()
    import 界面组件.桌面工作流 as desktop50
    desktop50.health(a)
    simplify(a,read(prefs()).get('simple',False))
    def context(e):
        menu=tk.Menu(a.canvas,tearoff=0)
        if a.mode!='bot':
            menu.add_command(label='框选名牌',command=lambda:a.begin_crop('nametag'))
            menu.add_command(label='用脚下平台作巡逻站',command=lambda:a._full_route_add(here=True))
            menu.add_command(label='用当前位置作平台站位',command=lambda:a._plat_use_here('x'))
        menu.add_command(label='实时画面浮窗',command=lambda:review40.floating(a))
        menu.tk_popup(e.x_root,e.y_root)
    a.canvas.bind('<Button-3>',context,add='+')
    def undo(e):
        if e.widget.winfo_class() not in ('Entry','TEntry','Text','TCombobox','TSpinbox') and e.widget.winfo_toplevel()==a.root:
            restore(a,'redo' if e.keysym.lower()=='y' else True);return 'break'
    a.root.bind('<Control-z>',undo,add='+')
    a.root.bind('<Control-y>',undo,add='+')

def commands(a,m):
    import 界面组件.桌面工作流 as desktop50
    m.add_command(label='快速启动 · 角色与地图',command=lambda:desktop50.launch(a))
    m.add_command(label='30 天清理 · 开启或关闭',command=lambda:desktop50.retention(a))
    m.add_command(label='配置历史与对比',command=lambda:desktop50.history(a))
    m.add_command(label='运行诊断与导出',command=lambda:desktop50.diagnostics(a))
    m.add_command(label='实时运行状态',command=lambda:desktop50.watch(a))
    m.add_command(label='前置 UU 远程',command=lambda:desktop50.uu(a))
    m.add_command(label='角色与地图方案',command=lambda:groups(a))
    m.add_command(label='地图与技能检查',command=lambda:preflight(a))
    m.add_command(label='恢复技能与路线草稿',command=lambda:restore(a))
    m.add_command(label='撤销上次草稿改动  Ctrl+Z',command=lambda:restore(a,True))
    m.add_command(label='重做草稿改动  Ctrl+Y',command=lambda:restore(a,'redo'))
    m.add_separator()

def summary(a,d):
    if not d or a.mode=='bot':return
    from 界面组件.界面公共组件 import APP_DIR
    from 离线验证.运行评分 import show
    return show(a,d,APP_DIR)
