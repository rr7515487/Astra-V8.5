"""Desktop tools for the existing Tk editor. All widget access stays on Tk's thread."""
from 配置与维护 import 目录布局 as _layout
import time,json,csv,copy,datetime,math,threading,queue,base64,io
from collections import deque,defaultdict
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
from PIL import Image,ImageTk
from 界面组件.桌面状态 import PAGES,State
from 配置与维护.运行会话 import atomic
from 界面组件.界面公共组件 import C,APP_DIR

def busy(a):
    return a.mode=='bot' or bool(getattr(a,'_cd_job',None))

def context(a):
    return [str(a.profile),str(a.plan),str(getattr(a.md,'id',''))]

def snapshot(a):
    return copy.deepcopy(dict(scope=context(a),fields={s[0]:a.vars[s[0]][0].get() for _,specs in PAGES.values() for s in specs if s[0] in a.vars},
        skills=a.skills_by,buffs=a.buffs,route=a.full_patrol_routes.get(context(a)[2],[]),times=a.full_patrol_dwells.get(context(a)[2],[])))

def restore(a,data):
    if busy(a) or context(a)!=data['scope']:raise ValueError('请停止后切回原角色、方案和地图')
    old=snapshot(a)
    def apply(d):
        for k,v in d['fields'].items():
            if k in old['fields']:a.vars[k][0].set(v)
        for k,v in d['skills'].items():a.skills_by[k][:]=copy.deepcopy(v)
        a.buffs[:]=copy.deepcopy(d['buffs'])
        key=d['scope'][2]
        if key:
            a.full_patrol_routes[key]=list(d['route'])
            a.full_patrol_dwells[key]=list(d['times'])
        a._skills_refresh_all();a._buff_refresh();a._full_route_refresh()
    try:apply(data)
    except Exception:
        apply(old);raise
    a.dirty=True

def history(root):
    path=_layout.locate(root/'经验分段.csv')
    groups=defaultdict(lambda:[0.,0,0])
    if path.exists():
        with path.open(encoding='utf-8-sig',newline='') as f:
            for r in csv.reader(f):
                try:
                    dt=datetime.date.fromisoformat(r[0][:10])
                    seconds,gain,n=float(r[5]),int(r[6]),int(r[7])
                    if not math.isfinite(seconds) or seconds<=0:continue
                except (ValueError,IndexError,OverflowError):continue
                for period in (str(dt),dt.strftime('%G年第%V周'),'累计'):
                    v=groups[(period,*r[1:5])];v[0]+=seconds;v[1]+=gain;v[2]+=n
    return [(k,[round(t/60,1),g,round(3600*g/t),n]) for k,(t,g,n) in sorted(groups.items(),reverse=True)]

def events(path):
    rows=deque(maxlen=5000)
    if path.exists():
        with path.open(encoding='utf8',errors='replace') as f:
            for s in f:
                try:
                    item=json.loads(s)
                    if isinstance(item,dict) and 'event' in item:rows.append(item)
                except ValueError:pass
    return list(rows)



def parent_row(p):
    r=ttk.Frame(p);r.pack(fill='x',pady=5);return r

def action(p,title,fn):
    def run():
        try:fn()
        except Exception as exc:messagebox.showerror(title,str(exc),parent=p)
    b=ttk.Button(p,text=title,command=run);b.pack(side='left',padx=3);return b

def background(p,read,done):
    q=queue.SimpleQueue()
    def worker():
        try:q.put((True,read()))
        except Exception as exc:q.put((False,str(exc)))
    def poll():
        if q.empty():p.after(100,poll);return
        ok,v=q.get()
        if ok:done(v)
        else:messagebox.showwarning('读取失败',v,parent=p)
    threading.Thread(target=worker,daemon=True).start()
    p.after(100,poll)

def table(p,cols):
    wrap=ttk.Frame(p);wrap.pack(fill='both',expand=True)
    box=ttk.Treeview(wrap,columns=list(cols),show='headings',selectmode='browse',height=7)
    scroll=ttk.Scrollbar(wrap,command=box.yview)
    box.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y');box.pack(fill='both',expand=True)
    for k,n in cols.items():
        box.heading(k,text=k);box.column(k,width=n,minwidth=35,anchor='center')
    return box

def index_maps(root,files):
    try:names=json.loads((_layout.locate(root/'monster_names.json')).read_text('utf-8-sig'))
    except (OSError,ValueError):names={}
    index={}
    for fn,title in files:
        try:
            path=_layout.locate(root/'地图数据')/fn
            if not path.is_file():path=_layout.locate(root/fn)
            obj=json.loads(path.read_text('utf-8-sig'))
            ids=sorted({str(m['id']) for m in obj.get('mobs',[])})
            desc='  '.join((names.get(i,{}).get('chinese') or names.get(i,{}).get('english') or '')+' '+i for i in ids)
            image=base64.b64decode((obj.get('miniMap') or {}).get('canvas') or '')
            index[fn]=(desc,image)
        except (ValueError,TypeError,AttributeError,KeyError,OSError):continue
    return index

def track(a,step=0):
    if not getattr(a,'md',None):return
    key=context(a)[2];scope=tuple(context(a))
    if getattr(a,'_timeline_scope',None)!=scope:
        a._timeline_scope=scope;a._timeline=[];a._cursor=-1
    route=a.full_patrol_routes.get(key,[])
    hold=a.full_patrol_dwells.get(key,[])
    value=(tuple(route),tuple(hold) if len(hold)==len(route) else (None,)*len(route))
    if not a._timeline or value!=a._timeline[a._cursor]:
        a._timeline=(a._timeline[:a._cursor+1]+[value])[-60:]
        a._cursor=len(a._timeline)-1
    if not step or busy(a):return
    pos=a._cursor+step
    if 0<=pos<len(a._timeline):
        a._cursor=pos;r,h=a._timeline[pos]
        a.full_patrol_routes[key]=list(r);a.full_patrol_dwells[key]=list(h)
        a.dirty=True;a._full_route_refresh()

class Tools:
    def __init__(self,a,root):
        self.a=a;self.root=Path(root);self.store=State(self.root)
        self.path=_layout.locate(self.root/'工作台草稿.json')
        try:self.records=json.loads(self.path.read_text('utf8'))['records'][-30:]
        except (OSError,ValueError,TypeError,KeyError):self.records=[]
        self.last=None;self.tick=0
    def record(self,force=False):
        if busy(self.a):return
        data=snapshot(self.a)
        if data==self.last:return
        if not force and not getattr(self.a,'dirty',False):self.last=data;return
        records=(self.records+[[time.strftime('%m-%d %H:%M:%S'),data]])[-30:]
        atomic(self.path,{'records':records})
        self.records=records;self.last=data
    def poll(self):
        if getattr(self.a,'_closing',False):return
        try:self.record()
        except tk.TclError:pass
        except Exception as exc:
            if getattr(self,'error',None)!=str(exc):
                self.error=str(exc);self.a.log('草稿保存失败 '+str(exc))
        self.a.root.after(4000,self.poll)
    def show(self,page=0):
        if getattr(self,'win',None) and self.win.winfo_exists():
            self.win.lift();self.book.select(page);self.refresh();return
        win=self.win=tk.Toplevel(self.a.root);win.title('Astra  /  地图与数据');from 界面组件.通用控件 import tool_window
        tool_window(win,(960, 620),(760, 480),escape=True)
        self.book=ttk.Notebook(win);self.book.pack(fill='both',expand=True,padx=10,pady=10)
        self.pages=[]
        for title,fn in [('地图收藏',self.maps),('参数草稿',self.drafts),('性能趋势',self.trends),('经验汇总',self.stats),('事件回放',self.replay)]:
            p=ttk.Frame(self.book,padding=12);self.book.add(p,text=title);self.pages.append([p,fn,None])
        self.book.select(page);self.book.bind('<<NotebookTabChanged>>',lambda e:self.refresh());self.refresh()
    def refresh(self):
        row=self.pages[self.book.index('current')]
        if row[2] is None:row[2]=row[1](row[0]) or (lambda:None)
        row[2]()
    def maps(self,p):
        a=self.a;store=self.store
        q=tk.StringVar();only=tk.BooleanVar();r=parent_row(p)
        ttk.Label(r,text='地图名、怪物或 ID').pack(side='left')
        ttk.Entry(r,textvariable=q).pack(side='left',fill='x',expand=True,padx=10)
        ttk.Checkbutton(r,text='只看收藏',variable=only).pack(side='left')
        ops=parent_row(p);detail=ttk.Frame(p,width=270);detail.pack(side='right',fill='y',padx=10);detail.pack_propagate(False)
        photo=ttk.Label(detail);photo.pack(pady=12)
        desc=ttk.Label(detail,wraplength=260);desc.pack(anchor='w')
        box=table(p,{'地图':310,'怪物':265});idx={};files=list(a._local_maps())
        def draw(*_):
            sel=box.selection()
            box.delete(*box.get_children());stars=store.data.get('stars',[]);rec=store.data.get('recent',[])
            for fn,title in sorted(files,key=lambda t:(t[0] not in stars,rec.index(t[0]) if t[0] in rec else 99)):
                mobs=idx.get(fn,('',None))[0]
                if only.get() and fn not in stars or q.get().casefold().strip() not in (title+fn+mobs).casefold():continue
                box.insert('','end',iid=fn,values=(('★ ' if fn in stars else '')+title,mobs))
            rows=box.get_children()
            if rows:box.selection_set(sel[0] if sel and sel[0] in rows else rows[0])
            else:desc.configure(text='没有匹配的地图');photo.configure(image='')
        def selected(*_):
            if not box.selection():return
            fn=box.selection()[0];mobs,png=idx.get(fn,('正在读取…',None))
            desc.configure(text=fn[:-5]+'\n\n'+(mobs or '暂无怪物资料'));photo.configure(image='')
            if png:
                try:
                    im=Image.open(io.BytesIO(png));im.thumbnail((250,250));photo.img=ImageTk.PhotoImage(im,master=p);photo.configure(image=photo.img)
                except OSError:pass
        def choose(star=False):
            if not box.selection():return
            fn=box.selection()[0]
            if star:store.favorite(fn)
            elif not busy(a):
                a._select_map_file(fn)
                if str(getattr(a.md,'id',''))==str(int(fn[:-5])):store.recent(fn)
            else:raise ValueError('请先停止运行')
            draw()
        box.bind('<<TreeviewSelect>>',selected)
        action(ops,'切换并保存',choose);action(ops,'收藏 / 取消',lambda:choose(True))
        q.trace_add('write',draw);only.trace_add('write',draw)
        background(p,lambda:index_maps(self.root,files),lambda data:(idx.update(data),draw()))
        return draw
    def drafts(self,p):
        a=self.a;r=parent_row(p);rows=[]
        ttk.Label(p,text='仅当前角色、方案与地图。恢复后请核对并保存设置。').pack(anchor='w',pady=5)
        diff=tk.Text(p,height=8,bg=C['plot'],fg=C['fg'],wrap='word');diff.pack(side='bottom',fill='x')
        box=table(p,{'保存时间':150,'角色 / 方案 / 地图':420,'站点':80})
        def draw():
            self.record(True);rows[:]=[r for r in reversed(self.records) if r[1]['scope']==context(a)]
            box.delete(*box.get_children())
            for i,(t,d) in enumerate(rows):box.insert('','end',iid=str(i),values=(t,' / '.join(d['scope']),len(d['route'])))
            if rows:box.selection_set(str(min(1,len(rows)-1)))
        def compare(*_):
            diff.config(state='normal');diff.delete('1.0','end')
            if box.selection():
                data=rows[int(box.selection()[0])][1];cur=snapshot(a)
                lines=[f"{k}    {cur['fields'].get(k)} → {v}" for k,v in data['fields'].items() if cur['fields'].get(k)!=v]
                for k,title in [('skills','技能'),('buffs','定时增益'),('route','站点'),('times','停留')]:
                    if cur[k]!=data[k]:lines.append(title+'  '+str(data[k]))
                diff.insert('end','\n'.join(lines) or '与当前设置一致')
            diff.config(state='disabled')
        def load():
            if not box.selection():return
            data=rows[int(box.selection()[0])][1]
            self.record(True);restore(a,data);draw()
        def group(k,save):
            if busy(a):raise ValueError('请停止运行后再操作')
            self.record(True)
            if save:self.store.capture(a,k)
            else:self.store.restore(a,k)
            draw()
        box.bind('<<TreeviewSelect>>',compare)
        action(r,'保存草稿',draw);action(r,'应用选中草稿',load)
        for k,t in [('map','地图参数'),('runtime','运行参数')]:
            action(r,'保存'+t,lambda k=k:group(k,True));action(r,'恢复'+t,lambda k=k:group(k,False))
        return draw
    def trends(self,p):
        r=parent_row(p);choice=ttk.Combobox(r,state='readonly',values=('采集 FPS','识别 FPS','抓图 ms','YOLO ms','模板匹配 ms','进程 CPU %','整卡 GPU %','内存 MB','双机 RTT ms','界面 ms'))
        choice.current(0);choice.pack(side='left');desc=ttk.Label(r);desc.pack(side='right')
        cv=tk.Canvas(p,bg=C['plot'],highlightthickness=0);cv.pack(fill='both',expand=True)
        def draw(*_):
            cv.delete('all')
            rows=list(getattr(getattr(self.a,'resources',None),'history',[]))
            vals=[s.get(choice.get()) for s in rows];valid=[x for x in vals if x is not None]
            if not valid:desc.configure(text='等待采样或设备不支持');return
            lo,hi=min(valid),max(valid)
            desc.configure(text=f"{rows[0]['时间']} — {rows[-1]['时间']}    最小 {lo:g}    平均 {sum(valid)/len(valid):.1f}    最高 {hi:g}")
            w,h=cv.winfo_width()-75,cv.winfo_height()-50
            if w<1 or h<1:return
            for j in range(5):
                y=20+h*j/4;cv.create_line(60,y,w+60,y,fill=C['side'])
                cv.create_text(52,y,text=f"{hi-(hi-lo)*j/4:.1f}",anchor='e',fill=C['muted'])
            prev=None
            for i,v in enumerate(vals):
                if v is None:prev=None;continue
                pt=(60+i*w/max(1,len(vals)-1),20+h*(hi-v)/max(.001,hi-lo))
                if prev:cv.create_line(*prev,*pt,width=2,fill='#55dabc')
                prev=pt
        def tick():
            if p.winfo_ismapped():draw()
            p.after(1200,tick)
        choice.bind('<<ComboboxSelected>>',draw);tick();return draw
    def stats(self,p):
        r=parent_row(p);period=ttk.Combobox(r,state='readonly',values=('每日','每周','累计'),width=9);period.current(0);period.pack(side='left')
        q=tk.StringVar();ttk.Label(r,text='   搜索').pack(side='left');ttk.Entry(r,textvariable=q).pack(side='left',padx=8)
        box=table(p,{'周期':116,'角色':75,'地图':89,'方案':125,'模式':75,'分钟':56,'经验':75,'经验/时':86,'回平台':64});records=[]
        def draw(*_):
            box.delete(*box.get_children())
            for k,v in records:
                if (2 if k[0]=='累计' else 1 if '周' in k[0] else 0)==period.current() and q.get().casefold() in ' '.join(k).casefold():box.insert('','end',values=(*k,*v))
        def loaded(rows):records[:]=rows;draw()
        def load():background(p,lambda:history(self.root),loaded)
        action(r,'刷新',load);period.bind('<<ComboboxSelected>>',draw);q.trace_add('write',draw)
        return load
    def replay(self,p):
        r=parent_row(p);ids=ttk.Combobox(r,state='readonly',width=28);ids.pack(side='left')
        data=[];job=None;generation=0;folder=_layout.locate(self.root/'运行分析')
        slider=tk.Scale(p,orient='horizontal',from_=0,to=0);slider.pack(side='bottom',fill='x')
        box=table(p,{'秒':75,'事件':145,'平台':60,'内容':530})
        def stop():
            nonlocal job
            if job:p.after_cancel(job);job=None
        def seek(i):
            if not data:return
            i=int(i);box.selection_set(str(i));box.see(str(i))
        slider.config(command=seek)
        def tick():
            nonlocal job
            job=None
            if not data or not p.winfo_ismapped():return
            i=slider.get()+1
            if i<len(data):slider.set(i);seek(i);job=p.after(450,tick)
        def play():
            stop()
            if slider.get()>=len(data)-1:slider.set(0)
            tick()
        def load(*_):
            nonlocal generation
            stop();generation+=1;token=generation
            def loaded(rows):
                if token!=generation:return
                data[:]=rows;box.delete(*box.get_children())
                for i,it in enumerate(data):
                    detail='  '.join(f'{k}={v}' for k,v in it.items() if k not in ('p','t','event'))
                    box.insert('','end',iid=str(i),values=(it.get('t',''),it.get('event',''),it.get('p') or '—',detail))
                slider.config(to=max(0,len(data)-1));slider.set(0);seek(0)
            if ids.current()==0:
                j=getattr(getattr(self.a,'bot_obj',None),'journal',None)
                if j:
                    if not j.lock.acquire(False):return
                    try:rows=list(j.events)
                    finally:j.lock.release()
                    loaded(rows)
                else:loaded([])
            else:
                path=folder/ids.get();background(p,lambda:events(path),loaded)
        def refresh():
            names=['本次运行']+sorted([f.name for f in folder.glob('????????_??????_??????.jsonl')],reverse=True)[:60]
            old=ids.get();ids['values']=names;ids.current(names.index(old) if old in names else int(len(names)>1 and not getattr(self.a,'bot_obj',None)));load()
        ids.bind('<<ComboboxSelected>>',load)
        action(r,'刷新',refresh);action(r,'逐条播放',play);action(r,'暂停',stop)
        ttk.Label(r,text='仅浏览记录，不触发操作').pack(side='right')
        return refresh
