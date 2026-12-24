"""V4 local inspection views. No game calls or input."""
from 配置与维护 import 目录布局 as _layout
import json,time,threading,queue,sqlite3,hashlib
from contextlib import closing
from pathlib import Path
import tkinter as tk
from tkinter import ttk

def coverage(root,items):
    folder=_layout.locate(Path(root)/'mobs/client')
    try:
        index=json.loads((folder/'index.json').read_bytes())
        known={int(k) for k,v in index.items() if k.isdecimal() and v.get('frames')
               and str(v.get('source','')).isdecimal() and (folder/(v['source']+'.zip')).is_file()}
    except (OSError,ValueError,AttributeError,TypeError):
        return {}
    labels={}
    for fn,_,_ in items:
        try:
            d=json.loads((_layout.locate(Path(root)/'地图库')/fn).read_bytes())
            ids={int(m['id']) for m in d.get('mobs',[])}
            labels[fn]=f"怪物 {len(ids)} 种 · CV {len(ids&known)}/{len(ids)}" if ids else "无固定刷怪点"
        except (ValueError,OSError,KeyError,TypeError,AttributeError):
            labels[fn]='待检查'
    return labels

def audit(client,root):
    import 数据与分析.国服数据 as cn_data
    folder=Path(client)/'mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w'
    assets={p.name:p for p in folder.glob('json_*.bundle')}
    if not assets:return '未找到国服资源目录，请在地图设置核对 MXD 客户端位置。'
    with closing(cn_data.connect()) as db:
        saved=dict(db.execute('SELECT bundle,sha256 FROM sources'))
        levels=db.execute('SELECT count(*) FROM levels').fetchone()[0]
    manifest=_layout.locate(Path(root)/'开发溯源/地图更新30/新增地图清单.json')
    if manifest.exists():
        meta=json.loads(manifest.read_bytes())
        saved[Path(meta['client']).name]=meta['sha256']
    changed=[]
    for name in sorted(assets.keys() & saved.keys()):
        h=hashlib.sha256()
        with assets[name].open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):h.update(block)
        if h.hexdigest()!=saved[name]:changed.append(name)
    added=sorted(assets.keys()-saved.keys())
    missing=sorted(saved.keys()-assets.keys())
    rows=[f"本地技能等级记录 {levels} · 客户端 JSON 资源包 {len(assets)}"]
    for title,ls in [('新增包',added),('变化包',changed),('缺失包',missing)]:
        rows.append(f"{title} {len(ls)}")
        rows.extend(ls[:30])
    rows.append('按资源包核对，未验证每项技能或贴图。未改写现有资料库。')
    return chr(10).join(rows)

def inspect_client(app,root,deep=False):
    w=tk.Toplevel(app.root)
    w.title('国服资源核对')
    output=tk.Text(w,width=76,height=22,wrap='word')
    output.pack(fill='both',expand=True)
    client=app.vars['MXD_CLIENT'][0].get() if 'MXD_CLIENT' in app.vars else ''
    client=client.strip() or 'D:/MXD'
    output.insert('end',f'{client} · 正在只读核对资源包…')
    q=queue.Queue()
    def run():
        import 配置与维护.资源核对 as resource61
        try:q.put(resource61.audit(client,root,deep))
        except Exception as exc:q.put(f'核对未完成 {exc}')
    def poll():
        if q.empty():
            w.after(200,poll)
            return
        output.delete('1.0','end')
        output.insert('end',q.get())
        output.config(state='disabled')
    threading.Thread(target=run,daemon=True).start()
    w.after(200,poll)

def floating(app):
    from PIL import Image,ImageTk
    w=getattr(app,'live40',None)
    if w and w.winfo_exists():
        w.deiconify()
        w.lift()
        return
    w=app.live40=tk.Toplevel(app.root)
    w.title('Astra · 只读画面')
    w.geometry('620x360')
    w.attributes('-topmost',True)
    bar=ttk.Frame(w);bar.pack(fill='x')
    pin=tk.BooleanVar(w,value=True)
    ttk.Checkbutton(bar,text='置顶',variable=pin,command=lambda:w.attributes('-topmost',pin.get())).pack(side='left')
    ttk.Label(bar,text='透明度').pack(side='left')
    ttk.Scale(bar,from_=.35,to=1,value=1,command=lambda v:w.attributes('-alpha',float(v))).pack(side='left')
    view=ttk.Label(w,anchor='center')
    view.pack(fill='both',expand=True)
    last=None
    def draw():
        nonlocal last
        with app.latest_lock:
            pair=app.latest
            frame=pair[0] if pair else None
            stamp=getattr(app,'last_arrival',0)
        if frame is None or not stamp or time.monotonic()-stamp>1:
            view.configure(image='',text='等待新画面')
            last=None
        elif stamp!=last:
            im=Image.fromarray(frame[:,:,2::-1])
            im.thumbnail((max(80,w.winfo_width()),max(45,w.winfo_height())))
            view.img=ImageTk.PhotoImage(im,master=w)
            view.configure(image=view.img,text='')
            last=stamp
        w.after(66,draw)
    w.after(100,draw)

def heat(parent,d,history=()):
    w=tk.Toplevel(parent)
    w.title('平台收益 · 可归属经验')
    rows=sorted(d.get('platforms',{}).items(),key=lambda kv:-kv[1]['经验'])
    c=tk.Canvas(w,width=610,height=360,bg='#101d25')
    sb=ttk.Scrollbar(w,command=c.yview)
    sb.pack(side='right',fill='y')
    c.config(yscrollcommand=sb.set,scrollregion=(0,0,610,max(360,len(rows)*29+55)))
    c.pack(fill='both',expand=True)
    c.create_text(15,16,text='平台        经验贡献                                      经验 / 分        驻留秒' if rows else '暂无平台数据，请先选取一份运行报告',fill='white',anchor='w')
    rates=[]
    for rec in reversed(history):
        if not rec.get('done') or rec.get('key')!=d.get('key'):continue
        duration=sum(v for k,v in rec.get('times',{}).items() if k not in ('暂停或中断','只看不按'))
        if duration>=60:
            rates.append(sum(p['经验'] for p in rec.get('platforms',{}).values())*3600/duration)
    if rates:
        y=65+len(rows)*29
        c.config(scrollregion=(0,0,610,max(360,y+165)))
        c.create_text(15,y,text=f'同方案可归属经验 / 小时   最近 {len(rates)} 次完整运行   最新 {rates[-1]:,.0f}',anchor='w',fill='white')
        points=[(25+i*550/max(1,len(rates)-1),y+140-110*v/max(1,max(rates))) for i,v in enumerate(rates)]
        if len(points)>1:c.create_line(*points,fill='#57d9cf',width=2)
        for x,cy in points:c.create_oval(x-3,cy-3,x+3,cy+3,fill='#f5c675')
    peak=max([1]+[r['经验'] for _,r in rows])
    for i,(pid,r) in enumerate(rows):
        y=45+i*29
        xp=r['经验']
        sec=r['驻留']
        c.create_rectangle(78,y-10,78+210*xp/peak,y+10,fill='#16877e',width=0)
        for x,t in [(16,f'P{pid}'),(300,xp),(410,round(xp*60/sec) if sec>=10 else '样本少'),(520,round(sec,1))]:
            c.create_text(x,y,text=t,anchor='w',fill='white')

def background_check(app,root):
    client=app.vars['MXD_CLIENT'][0].get() if 'MXD_CLIENT' in app.vars else ''
    client=client.strip() or 'D:/MXD'
    if not Path(client).is_dir() or app.mode=='bot':return
    result=queue.Queue()
    def work():
        try:
            text=audit(client,root)
            result.put(' · '.join(line for line in text.splitlines() if line.startswith(('新增包','变化包','缺失包'))))
        except Exception as exc:result.put(f'未完成 {exc}')
    def poll():
        if result.empty():app.root.after(500,poll)
        else:app.log('国服资源核对 · '+result.get()+'（更多 → 核对国服资源更新）')
    threading.Thread(target=work,daemon=True).start()
    app.root.after(500,poll)
