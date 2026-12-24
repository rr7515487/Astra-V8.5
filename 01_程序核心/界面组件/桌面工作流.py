"""Astra V5 desktop workflow."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
from tkinter import ttk,messagebox
import tkinter as tk
import time,threading,json
import 界面组件.操作辅助 as ease45

def match(crop,files):
    from 地图与寻路.地图数据 import MapData
    scores={}
    for file in files:
        try:
            m=MapData(str(file))
            if m.canvas is None:continue
            h,w=m.canvas.shape[:2]
            if (h,w)==crop.shape[:2]:score=m.minimap_texture_score(crop)
            elif h<=crop.shape[0] and w<=crop.shape[1]:
                pos=m.padded_canvas_origin(crop)
                if pos is None:continue
                x,y=pos
                score=m.minimap_texture_score(crop[y:y+h,x:x+w])
            else:continue
            if score is not None:scores[str(m.id)]=score
        except Exception:continue
    return best(scores)

def best(scores):
    ranked=sorted(scores,key=scores.get,reverse=True)
    if not ranked or scores[ranked[0]]<.76:return None
    if len(ranked)>1 and scores[ranked[0]]-scores[ranked[1]]<.09:return None
    return ranked[0]

def launch(a):
    from 界面组件.界面公共组件 import APP_DIR
    from 视觉识别.小地图识别 import find_minimap_inner_box
    if a.mode=='bot':return
    w=tk.Toplevel(a.root);w.title('快速启动 · 角色与地图')
    roles={n:p.get('PROFILE') or a.profile for n,p in a.plans.items()}
    role=ttk.Combobox(w,values=sorted(set(roles.values())|{a.profile}),state='readonly')
    role.set(a.profile);role.pack(fill='x',padx=15,pady=8)
    plan=ttk.Combobox(w,state='readonly',width=46);plan.pack(fill='x',padx=15)
    info=ttk.Label(w,text='',wraplength=460);info.pack(padx=15,pady=8)
    found=[None]
    def refresh(*_):
        names=[n for n,r in roles.items() if role.get()==r]
        plan.configure(values=names)
        hits=[n for n in names if Path(a.plans[n].get('MAP_JSON') or '').stem==found[0]]
        plan.set(hits[0] if len(hits)==1 else a.plan if a.plan in names else names[0] if names else '')
        detail()
    def detail(*_):
        name=plan.get()
        path=a.plans.get(name,{}).get('MAP_JSON') if name and name!=a.plan else a.vars['MAP_JSON'][0].get()
        info.config(text='方案地图 '+str(path or '未设置')+'    画面识别 '+(found[0] or '未确认，请核对地图'))
    def scan():
        found[0]=None
        with a.latest_lock:frame=a.latest[0] if a.latest else None
        if frame is None or time.monotonic()-getattr(a,'last_arrival',0)>2:
            info.config(text='等待预览，连接后点重新识别');return
        box=find_minimap_inner_box(frame)
        if not box:info.config(text='未找到小地图，请手动选择');return
        x,y,b,h=box;crop=frame[y:y+h,x:x+b].copy()
        files=[Path(APP_DIR)/p['MAP_JSON'] for p in a.plans.values() if p.get('MAP_JSON')]
        files+=list((_layout.locate(Path(APP_DIR)/'地图数据')).glob('[0-9]*.json'))
        files+=list((_layout.locate(Path(APP_DIR)/'地图库')).glob('[0-9]*.json'))
        btn.config(state='disabled');info.config(text='比对本地小地图…')
        def done(mid):
            if not w.winfo_exists():return
            found[0]=mid;refresh();btn.config(state='normal')
        def worker():
            mid=match(crop,dict.fromkeys(files))
            a.ui_q.put(lambda:done(mid))
        threading.Thread(target=worker,daemon=True).start()
    def start():
        if a.mode=='bot':return
        if btn.instate(['disabled']):return messagebox.showinfo('快速启动','请等待小地图比对完成。',parent=w)
        if not found[0] and not messagebox.askyesno('核对地图','小地图尚未确认。已人工核对选中方案和当前地图？',parent=w):return
        if found[0] and plan.get() and plan.get()!=a.plan and Path(a.plans[plan.get()].get('MAP_JSON') or '').stem!=found[0]:
            info.config(text='识别结果与选中方案不符，请核对后重试');return
        if plan.get() and plan.get()!=a.plan:
            if not messagebox.askyesno('应用方案','切换并保存选中的角色方案？',parent=w):return
            a.switch_plan(plan.get())
            if a.plan!=plan.get():return
        if found[0] and str(getattr(a.md,'id',''))!=found[0]:
            info.config(text='地图与画面不一致，请重新识别或选择匹配方案');return
        w.destroy();a.start_bot()
    role.bind('<<ComboboxSelected>>',refresh);plan.bind('<<ComboboxSelected>>',detail)
    bar=ttk.Frame(w);bar.pack(pady=10)
    btn=ttk.Button(bar,text='重新识别',command=scan);btn.pack(side='left')
    ttk.Button(bar,text='修改当前设置',command=lambda:(w.destroy(),a.show_page('快速开始'))).pack(side='left')
    ttk.Button(bar,text='检查并启动',command=start).pack(side='left')
    refresh();scan()
    return w

def point(a,e):
    if not a._full_route_transform or not a.md or not a.md.platforms:return
    x0,y0,wx,wy,sx,sy=a._full_route_transform
    x=wx+(e.x-x0)/sx;y=wy+(e.y-y0)/sy
    def dist(p):
        k=max(p.x_min,min(x,p.x_max))
        return ((x-k)*sx)**2+((y-p.surface_y_at(k))*sy)**2
    p=min(a.md.platforms,key=dist)
    if dist(p)<=144:return p,round(max(p.x_min,min(x,p.x_max)))

def hover(a,e):
    c=a.full_route_canvas;c.delete('hover50')
    hit=point(a,e)
    if not hit:return
    p,x=hit
    marked=p.id in a.full_patrol_routes.get(str(a.md.id),[])
    text=f'P{p.id}  X {x}  '+('巡逻站' if marked else '未选')
    j=getattr(a.bot_obj,'journal',None)
    if j and str(j.b.md.id)==str(a.md.id):
        if not j.lock.acquire(False):return
        try:
            data=j.platforms.get(p.id,{})
            if data:text+=f"  驻留 {data['驻留']:.0f}s  经验 +{data['经验']}"
        finally:j.lock.release()
    c.create_rectangle(0,0,c.winfo_width(),26,fill='#142329',outline='',tags='hover50')
    c.create_text(8,13,text=text,anchor='w',fill='#72ead8' if marked else 'white',tags='hover50')

def drag(a,e,phase):
    c=a.full_route_canvas;c.delete('range50')
    hit=point(a,e)
    if phase=='start':a.drag50=(a.md,hit,e.x,e.y) if hit else None
    old=getattr(a,'drag50',None)
    if not old or old[0] is not a.md or a.mode=='bot':return 'break'
    if phase=='move':
        c.create_line(old[2],old[3],e.x,e.y,fill='#ffb83d',width=4,tags='range50')
    if phase=='end':
        a.drag50=None
        if hit and hit[0].id==old[1][0].id:
            lo,hi=sorted((old[1][1],hit[1]))
            if hi-lo>=30 and messagebox.askyesno('单平台范围',f'切换到单平台巡逻 P{hit[0].id}，X {lo} 至 {hi}？'):
                for key,v in zip(('PLAT_PLATFORM','PLAT_X_MIN','PLAT_X_MAX','PLAT_X'),(hit[0].id,lo,hi,(lo+hi)//2)):
                    a.vars[key][0].set(str(v))
                a._set_mode("platform")
                a.dirty=True
    return 'break'

def bind_map(a):
    c=a.full_route_canvas
    c.bind('<Motion>',lambda e:hover(a,e))
    c.bind('<Leave>',lambda e:c.delete('hover50'))
    for ev,phase in (('<Shift-ButtonPress-1>','start'),('<Shift-B1-Motion>','move'),('<ButtonRelease-1>','end')):
        c.bind(ev,lambda e,p=phase:drag(a,e,p))

def uu(a):
    import 连接与构建.远端焦点 as remote_focus
    try:msg=remote_focus.bring(remote_focus.UU)
    except Exception:msg='UU 窗口不可用，请检查远程连接'
    a.log(msg)

def status(a):
    b=a.bot_obj;j=getattr(b,'journal',None)
    if not j:return '等待运行数据'
    if not j.lock.acquire(False):return '运行数据更新中'
    try:
        pid=j.pid;state=j.prev;times=dict(j.time);ok=j.count.get('到达',0);bad=j.count.get('未到达',0)
    finally:j.lock.release()
    total=sum(times.values()) or 1
    summary='   '.join(f'{k} {times.get(k,0)/total:.0%}' for k in ('攻击','移动','寻路','观察'))
    note=getattr(b,'patrol_note',None)
    reason=note[1]+'\n'+note[2] if note and 0<=time.monotonic()-note[0]<3 else ''
    rate=f'{ok/(ok+bad):.0%}' if ok+bad else '—'
    return f"P{pid or '—'} · {state or '准备中'}    到达率 {rate}    {summary}\n{reason}".strip()

def watch(a):
    w=tk.Toplevel(a.root);w.title('运行状态 · 按采样时间估算')
    w.attributes('-topmost',True)
    lb=ttk.Label(w,padding=12,wraplength=410,justify='left');lb.pack(fill='both',expand=True)
    bar=ttk.Frame(w);bar.pack(pady=5)
    for name,fn in [('暂停 / 继续',a.toggle_pause),('停止',a.stop_bot),('UU 远程',lambda:uu(a)),('透明度',lambda:a.open_opacity(w))]:
        ttk.Button(bar,text=name,command=fn).pack(side='left')
    def tick():
        if not w.winfo_exists():return
        lb.config(text=status(a))
        w.after(500,tick)
    tick()
    return w

def problems(d):
    rows=[]
    for name,r in d.get('edges',{}).items():
        n=r['try_count'];bad=n-r['success']
        if bad>=2 and bad*4>=n:
            reasons=r['reasons']
            why=max(reasons,key=reasons.get) if reasons else '未分类'
            rows.append((bad,f'{name}   失败 {bad}/{n}   常见原因 {why}'))
    lines=[v for _,v in sorted(rows,reverse=True)[:5]]
    q=d.get('quality',{})
    if q.get('最长丢失秒',0)>=1:lines.append(f"最长定位丢失 {q['最长丢失秒']} 秒，检查名牌与小地图。")
    perf=d.get('performance',[])
    expired=sum(r[5] for r in perf)
    if expired:lines.append(f'近期超过 350 ms 的画面 {expired} 帧，建议检查采集与连接。')
    t=d.get('times',{});total=sum(t.values())
    if total>=60 and t.get('观察',0)>.3*total:lines.append(f"观察时间占 {t['观察']/total:.0%}，建议回放查看空场和漏检。")
    return lines

def export(d,path):
    import zipfile
    data={k:d.get(k) for k in ('seconds','times','quality','performance','edges','platforms','launches')}
    data['events']=[{k:e[k] for k in ('t','event','p','seconds','state') if k in e} for e in d.get('events',[]) if e.get('event') in ('到达','未到达','状态','巡逻判断','学习回退','学习采纳')]
    with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('diagnosis.txt','\n'.join(problems(d)) or '未达到告警阈值')
        z.writestr('metrics.json',json.dumps(data,ensure_ascii=False,indent=2))

def diagnostics(a,d=None):
    from 界面组件.界面公共组件 import APP_DIR
    folder=_layout.locate(Path(APP_DIR)/'运行分析')
    j=getattr(a.bot_obj,'journal',None)
    if d is None and j:
        if not j.lock.acquire(False):return
        try:d=j.data()
        finally:j.lock.release()
    if d is None:
        for f in sorted(folder.glob('*.json'),reverse=True):
            item=ease45.read(f)
            if item.get('done') and 'edges' in item:d=item;break
    if not d:return messagebox.showinfo('运行诊断','暂无运行记录')
    w=tk.Toplevel(a.root);w.title('运行诊断 · '+str(d.get('id','')))
    lines=problems(d) or ['未达到告警阈值']
    ttk.Label(w,text='\n'.join(lines),wraplength=560,padding=14).pack()
    def save():
        import uuid
        path=folder/('诊断_'+time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]+'.zip')
        try:folder.mkdir(exist_ok=True);export(d,path)
        except OSError as ex:return messagebox.showerror('导出失败',str(ex),parent=w)
        messagebox.showinfo('已导出',str(path),parent=w)
    ttk.Button(w,text='导出统计与事件摘要 ZIP',command=save).pack(pady=8)
    return w

def health(a):
    import shutil
    from 界面组件.界面公共组件 import APP_DIR
    def tick():
        try:
            now=time.monotonic()
            if now>=getattr(a,'cleanup50',0) and a.mode!='bot':
                a.cleanup50=now+86400
                if ease45.read(ease45.prefs()).get('clean30') is True:
                    count=0
                    for f in expired(APP_DIR,time.time()):
                        f.unlink();count+=1
                    a.log(f'清理过期录影与运行分析 {count} 个文件')
            if shutil.disk_usage(APP_DIR).free<2*1024**3 and not getattr(a,'low50',False):
                a.log('⚠ 项目磁盘可用空间不足 2 GB，请检查录像与日志')
                a.low50=True
            b=a.bot_obj
            if b:
                age=time.monotonic()-getattr(a,'last_arrival',0)
                if age>2 and not getattr(a,'late50',False):a.log('⚠ 超过 2 秒未收到新画面，请检查窗口与双机连接')
                a.late50=age>2
            else:a.late50=False
        except OSError as ex:a.log('磁盘检查失败 '+str(ex))
        a.root.after(5000,tick)
    a.root.after(5000,tick)

def history(a):
    import 主窗口与设置.主窗口 as app, 配置与维护.设置审查 as settings_review85
    return settings_review85.history(a,app.CONFIG_PATH)

def snap(m,e):
    left,top,right,bottom=m.work_area
    x,y=e.x_root-m._dx,e.y_root-m._dy
    endx=right-m.win.winfo_width();endy=bottom-m.win.winfo_height()
    x=left if abs(x-left)<18 else endx if abs(x-endx)<18 else x
    y=top if abs(y-top)<18 else endy if abs(y-endy)<18 else y
    m.win.geometry(f'+{x}+{y}')

def fold(m,alarm):
    w=m.win
    inside=0<=w.winfo_pointerx()-w.winfo_rootx()<w.winfo_width() and 0<=w.winfo_pointery()-w.winfo_rooty()<w.winfo_height()
    if inside or alarm or not m.fold50.get():
        m.leave50=time.monotonic()
        if getattr(m,'height50',0):
            w.geometry(f'{w.winfo_width()}x{m.height50}')
            m.height50=0
    elif time.monotonic()-m.leave50>4 and w.winfo_height()>48:
        m.height50=w.winfo_height()
        w.geometry(f'{w.winfo_width()}x42')

def mini(m,menu):
    m.leave50=time.monotonic()
    m.fold50=tk.BooleanVar(m.win,value=ease45.read(ease45.prefs()).get('fold',False))
    def change():
        ease45.write(ease45.prefs(),dict(ease45.read(ease45.prefs()),fold=m.fold50.get()))
    menu.add_checkbutton(label='离开 4 秒后收起，悬停展开',variable=m.fold50,command=change)

def exclude(a,e):
    hit=point(a,e)
    if hit and a.mode!='bot':
        pid=hit[0].id;mid=str(a.md.id)
        if pid in a.full_patrol_routes.get(mid,[]):
            messagebox.showinfo('避让平台','请先从巡逻站中移除此平台。')
        else:
            ids=set(a.avoid50.get(mid,[]));ids.symmetric_difference_update([pid])
            a.avoid50[mid]=sorted(ids);a.md.avoid50=ids
            a.dirty=True;a._full_route_draw()
    return 'break'

def expired(root,now):
    import re
    root=Path(root).resolve()
    rules={'日志':r'录影_\d{8}_\d{6}(?:_\d+)?\.mp4(?:\.patrol\.json)?',
           '运行分析':r'\d{8}_\d{6}_[a-f0-9]{6}\.(?:txt|json|jsonl)'}
    for name,pattern in rules.items():
        folder=_layout.locate(root/name)
        if not folder.is_dir() or folder.resolve()!=folder:continue
        for f in folder.iterdir():
            if not re.fullmatch(pattern,f.name) or f.is_symlink() or not f.is_file():continue
            if f.resolve().parent==folder and now-f.stat().st_mtime>30*86400:yield f

def retention(a):
    key='clean30'
    enabled=not ease45.read(ease45.prefs()).get(key,False)
    msg='开启后每天自动永久删除本版本超过 30 天的标准录影、配套时间线和运行分析日志。确认开启？' if enabled else '当前已开启，确认关闭自动清理？'
    if messagebox.askyesno('本地保留策略',msg):
        ease45.write(ease45.prefs(),dict(ease45.read(ease45.prefs()),clean30=enabled))
        a.cleanup50=0
        a.log('30 天自动清理已'+('开启' if enabled else '关闭'))
