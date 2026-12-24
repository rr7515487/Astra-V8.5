"""Strategy chooser for the full-map draft. Never saves or starts a run."""
import tkinter as tk
from tkinter import ttk,messagebox
from 地图与寻路.路线收益 import Model,OPTIONS

def show(editor):
    win=tk.Toplevel(editor.win)
    win.title('智能生成路线 · 全图巡逻')
    win.transient(editor.win)
    body=ttk.Frame(win,padding=14)
    body.pack(fill='both',expand=True)
    option=tk.StringVar(win,'收益优先')
    combo=ttk.Combobox(body,textvariable=option,values=OPTIONS,state='readonly')
    combo.pack(fill='x')
    fields=[]
    for name,value in [('预计刷新周期（秒）','10'),('每次击杀或群攻耗时（秒）','0.75'),('辅助平台最低出生点数','2')]:
        row=ttk.Frame(body)
        row.pack(fill='x',pady=3)
        ttk.Label(row,text=name).pack(side='left')
        v=tk.StringVar(win,value)
        fields.append(v)
        ttk.Entry(row,textvariable=v,width=9).pack(side='right')
    flags=[]
    for text in ('合并群攻可覆盖的平台','跳过低收益辅助平台','按刷新周期比较'):
        v=tk.BooleanVar(win,True)
        flags.append(v)
        ttk.Checkbutton(body,text=text,variable=v).pack(anchor='w')
    ttk.Label(body,text='合并和跳过仅用于收益优先、自定义。全覆盖、最少移动和最少爬梯保留全部站点。').pack(anchor='w')
    out=tk.Text(body,width=76,height=15,wrap='word',bg='#101b21',fg='#c6ece6',padx=8,pady=8)
    out.pack(fill='both',expand=True,pady=6)
    row=ttk.Frame(body)
    row.pack(fill='x')
    def write(text):
        out.config(state='normal')
        out.delete('1.0','end')
        out.insert('end',text)
        out.config(state='disabled')
    def reset(*_):
        apply.config(state='disabled')
        write('点「模拟对比」计算顺序巡逻。只估算相同经验权重的击杀量，不含接花、受击或寻路失败。')
    def compare():
        reset()
        try:
            editor.sync()
            model=Model(editor.graph,getattr(editor.app,'skills_by',{}).get('platform',[]))
            r=model.plan(option.get(),float(fields[0].get()),float(fields[1].get()),int(fields[2].get()),
                         merge=flags[0].get(),skip=flags[1].get(),predict=flags[2].get())
        except (ValueError,TypeError,OverflowError,KeyError) as exc:
            write('无法生成，请核对地图和参数。'+str(exc))
            return
        old,new=r['before'],r['after']
        def route(ids):return ' → '.join('P'+str(i) for i in ids)
        lines=['主平台  '+route(sorted(model.main))+'    技能  '+('群攻' if model.aoe else '单体或保守估计'),
               '原自动路线  '+route(r['base']),'候选路线  '+route(r['route']),
               '模拟击杀/时  %.0f → %.0f    移动占比  %.1f%% → %.1f%%'%(old['rate'],new['rate'],100*old['move'],100*new['move']),
               '仅模拟顺序巡逻。应用将替换当前全图站点和停留时间，关闭怪多优先及按怪量顺序刷。','']
        for pid,h in r['hints'].items():
            lines.append(f"P{pid}   入口 {h['entry']}   {'向右' if h['direction']==1 else '向左'}   {len(h['zones'])} 个巡查点   出口 {h['exit']}")
        lines.append('可应用至草稿，保存后生效。' if r['keep'] else '模拟出现退步，已拦截，保留原草稿。')
        write('\n'.join(lines))
        if r['keep']:apply.config(state='normal',command=lambda:accept(r))
    def recorded():
        from tkinter import filedialog
        from 数据与分析.录像分析 import recorded_plan85
        path=filedialog.askopenfilename(parent=win,title='选择同地图手动录像',filetypes=[('内置录像','*.mp4')])
        if not path:return
        reset()
        try:
            editor.sync()
            r=recorded_plan85(path,editor.graph)
        except Exception as exc:
            write('无法生成手动路线 · '+str(exc))
            return
        title=f"地图 {editor.graph.md.id} · 地形匹配 {r['agreement']:.1%}，请核对地图"
        stations=[' → '.join('P'+str(p) for p in r['route'])]
        stations.extend(f"P{p}  入口 {h['entry']}  出口 {h['exit']}" for p,h in r['hints'].items())
        write(chr(10).join([title,*stations,'按首次停留顺序，每台保留一次。已检查返程。','应用后使用顺序巡逻，站点停留恢复预设。保存后生效。']))
        apply.config(state='normal',command=lambda:accept(r))
    def accept(result):
        if messagebox.askyesno('写入全图草稿','替换全图站点和停留时间并切换为顺序巡逻？可撤销，保存后生效。',parent=win):
            editor.use_plan(result)
            win.destroy()
    ttk.Button(row,text='模拟对比',command=compare).pack(side='left')
    ttk.Button(row,text='原版生成',command=lambda:(win.destroy(),editor.generate_legacy())).pack(side='left',padx=5)
    ttk.Button(row,text='导入手动录像',command=recorded).pack(side='left')
    apply=ttk.Button(row,text='应用到草稿',style='Teal.TButton')
    apply.pack(side='right')
    for v in [option,*fields,*flags]:v.trace_add('write',reset)
    reset()
    win.update_idletasks()
    def grab(event):
        if event.widget==win and win.winfo_viewable():win.grab_set()
    if win.winfo_viewable():win.grab_set()
    else:win.bind('<Map>',grab)
    return win

