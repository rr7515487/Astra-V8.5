"""Map preview helpers. All operations use editor drafts only."""
from types import SimpleNamespace
from math import isfinite,hypot
import tkinter as tk
from tkinter import ttk,messagebox
import 地图与寻路.路线预览 as rp

def value(a,name,default=None):
    v=getattr(a,'vars',{}).get(name)
    try:return v[0].get() if v else default
    except tk.TclError:return default

def num(x,default=None):
    try:
        n=float(x)
        return n if isfinite(n) else default
    except (TypeError,ValueError):return default

def home(a,g):
    mode=value(a,'MODE','fixed')
    prefix={'grab':'GR_HOME','platform':'PLAT'}.get(mode,'HOME')
    pid=num(value(a,prefix+'_PLATFORM'))
    if pid not in g.plat:return None
    x=num(a.v_home_x.get() if prefix=='HOME' and hasattr(a,'v_home_x') else value(a,prefix+'_X'))
    if prefix=='PLAT' and x is None:
        p=g.plat[pid]
        x=(num(value(a,'PLAT_X_MIN'),p.x_min)+num(value(a,'PLAT_X_MAX'),p.x_max))/2
    return dict(p=int(pid),x=x)

def times(a,rows):
    try:
        low=num(a.v_dwell_min.get(),3) if hasattr(a,'v_dwell_min') else 3
        high=num(a.v_dwell_max.get(),5) if hasattr(a,'v_dwell_max') else 5
    except tk.TclError:return float('nan')
    return sum(max(0,num(r.get('dwell'),(low+high)/2)) for r in rows)

def label(g,row):
    p=g.plat[row['p']]
    return rp.point(p,row.get('x'))

class Preview:
    def controls85(self,legend,foot):
        self.cover85=tk.BooleanVar(self.win,False)
        self.play85=None
        self.special85=None
        self.legs=[]
        self.back85=False
        self.button85=ttk.Button(foot,text='播放路径',width=9,command=self.play_path)
        self.button85.pack(side='right')
        ttk.Button(legend,text='接花预览',command=self.flower_path,width=9).pack(side='right')
        ttk.Checkbutton(legend,text='拾取范围',variable=self.cover85,command=self.draw).pack(side='right')

    def stop_path(self):
        if self.play85 is not None:
            self.win.after_cancel(self.play85)
            self.play85=None
        self.canvas.delete('walker')
        self.button85.config(text='播放路径')

    def play_path(self):
        if self.play85 is not None:return self.stop_path()
        if self.tab==0 and self.form_pending() and not self.edit_stop():return
        if self.tab and self.special85 is None:
            if self.tab in (3,4) and self.chain:
                self.recovery_path([n for n,_ in self.chain],self.chain)
            else:self.simulate()
        lines=self.special85[0] if self.tab and self.special85 else self.legs if not self.tab else []
        if any('未找到路径' in s for _,s in lines):return self.msg.set('存在不可达段，请先检查路线')
        if not self.layers85.tape:return self.msg.set('没有可播放的移动段')
        return self.layers85.play()

    def loot_preview(self,xy):
        a=self.app
        g=self.loot_graph
        h=home(a,g)
        key=('loot',tuple((r['p'],r.get('x')) for r in self.rows),str(h),
             str(getattr(g.md,'atlas85',None)),frozenset(getattr(g.md,'avoid50',())))
        if self.cache!=key:
            self.stop_path()
            self.legs,self.cost85=rp.trip(g,self.rows,h)
            self.cache=key
        self.back85=bool(h)
        radius=max(0,min(500,num(value(a,'PET_REACH'),150))) if self.cover85.get() else 0
        if radius:
            for row in self.rows:
                p=g.plat.get(row['p'])
                if p:
                    x,_=label(g,row)
                    self.canvas.create_line(*xy(*rp.point(p,x-radius)),*xy(*rp.point(p,x+radius)),fill='#387965',width=12,tags='coverage')
        rp.draw(self.canvas,self.legs,xy,self.index+int(bool(h)),bool(h),radius)
        if h and self.rows:
            x,y=xy(*label(g,h))
            self.canvas.create_text(x,y+13,text='挂机点',fill='#fff0a9')
        self.info85.set(self.estimate(h,radius))

    def estimate(self,h,radius):
        if not self.rows:return '添加站点后估算耗时'
        if not all(map(isfinite,self.cost85)):return '有不可达站点，耗时未知'
        ride=sum(self.cost85)
        wait=times(self.app,self.rows)
        if not isfinite(wait):return '请检查预设停留时间'
        back=self.cost85[-1] if h and self.cost85 else 0
        graph=self.loot_graph
        walk=sum(abs(u[0]-v[0]) for lines,_ in self.legs for k,u,v in lines if k=='平走')/max(1,graph.ph['walk'])
        climb=sum(abs(u[1]-v[1]) for lines,_ in self.legs for k,u,v in lines if k=='绳梯')/max(60,graph.ph['walk']*.7)
        desc=f'按表预估 {ride+wait:.1f} 秒 · 平走 {walk:.1f} · 爬梯 {climb:.1f} · 跳跃等 {max(0,ride-walk-climb):.1f} · 停留 {wait:.1f}'
        desc+=f'\n含回程 {back:.1f} 秒' if h else '\n未设有效挂机点，未计往返'
        from 战斗与巡逻.巡图拾取 import budget
        cap=budget(num(value(self.app,'LOOT_MAX_SEC'),60),value(self.app,'LOOT_AUTO_TIME85',True),ride+wait)
        desc+=f' · 限时 {cap:g} 秒' if cap else ' · 不限时'
        if radius:desc+=f' · 绿色为经过区和站点 ±{radius:g}px'
        if value(self.app,'LOOT_MODE','pet')!='pet':desc+=' · 非宠物模式仅供参考'
        return desc

    def sort_loot(self):
        if self.mode_key!='loot':return
        if self.form_pending() and not self.edit_stop():return
        h=home(self.app,self.loot_graph)
        try:rows,old,new=rp.optimize(self.loot_graph,self.rows,h)
        except ValueError as exc:return self.msg.set(str(exc))
        if new>=old:return self.msg.set('没有找到耗时更短的顺序，保留原草稿')
        orig=f'{old:.1f} 秒' if isfinite(old) else '存在不可达段'
        note='包含挂机点往返' if h else '未设有效挂机点，仅比较站间移动'
        if not messagebox.askyesno('优化拾取顺序',f'{note}。预计移动 {orig} → {new:.1f} 秒。\n只重排草稿，保留坐标和停留时间。智能跟随保留表序，动态规划可重排，严格按表不跳站。继续？',parent=self.win):return self.msg.set('已取消排序 · 保留原草稿')
        selected=self.rows[self.index]
        self.remember()
        self.data['loot']=rows
        self.index=next(i for i,r in enumerate(rows) if r is selected)
        self.refresh()
        self.msg.set('已优化拾取顺序，可撤销，保存后生效')

    def special(self,legs,back,title):
        self.stop_path()
        self.trace=[]
        self.special85=(legs,back)
        self.report.delete(0,'end')
        for _,detail in legs:self.report.insert('end',detail)
        self.summary.set(title)
        self.msg.set('未找到路径，请检查平台与绳梯' if any('未找到路径' in s for _,s in legs) else '仅预览，不发送按键')
        self.draw()

    def flower_path(self):
        import 视觉识别.神圣祈祷识别 as holy_symbol,战斗与巡逻.核心运行 as bot
        a=self.app
        pt=getattr(a,'flower_point',None)
        if not isinstance(pt,dict) or num(pt.get('x')) is None or (pt.get('rope') and num(pt.get('y')) is None) or not holy_symbol.valid(self.md,pt):return self.msg.set('请先在接花设置中记录本图的祭司位置')
        h=home(a,self.graph)
        if self.tab==0 and self.form_pending() and not self.edit_stop():return
        if self.tab==0 and self.rows:h=self.rows[self.index]
        elif self.tab==5 and self.start.get().startswith('P') and (not h or self.start.get()!='P'+str(h['p'])):
            h=dict(p=int(self.start.get()[1:]))
        if not h or h['p'] not in self.graph.plat:return self.msg.set('请选择有效起点平台')
        if self.switch(5) is False:return
        self.start.set('P'+str(h['p']))
        self.md.flower85=True
        try:
            level=holy_symbol.level(int(num(value(a,'FLOWER_LEVEL'),0)),num(value(a,'FLOWER_DURATION'),0))
            zone=holy_symbol.zone(self.md,pt,level) if value(a,'FLOWER_RANGE',False) else None
            goal=pt
            lock=value(a,'MODE')=='platform' and value(a,'PLAT_STYLE')!='full' and not value(a,'FLOWER_CROSS62',False)
            if lock and h['p']!=num(value(a,'PLAT_PLATFORM')):return self.msg.set('单平台限制，请选巡逻平台为起点')
            if zone:
                x,y=label(self.graph,h)
                st=SimpleNamespace(ok=True,on_ladder=False,platform=self.graph.plat[h['p']],pid=h['p'],x=x,y=y)
                goal=zone.nearest(self.md,st,self.graph,bot.WALK_SAFE_MARGIN,only_pid=h['p'] if lock else None) or pt
            if goal.get('rope'):return self.msg.set('祭司在绳梯上，未找到范围内可安全往返的平台，请检查接花等级和范围')
            if lock and goal['p']!=h['p']:return self.msg.set('目标超出单平台限制')
            self.end.set('P'+str(goal['p']))
            legs,_=rp.trip(self.graph,[goal],h,True)
            self.special(legs,True,f"接花往返 · P{goal['p']} X {goal['x']}")
        finally:self.md.flower85=False

    def draft85(self,chain):
        import 地图与寻路.地图导航规则 as atlas85
        legs=[]
        pos=self.origin85(self.nodes[chain[0][0]])
        for (n,_),(m,kind) in zip(chain,chain[1:]):
            src,dst=self.nodes[n],self.nodes[m]
            edge=next((e for e in self.graph.edges.get(src,[]) if e.to==dst and atlas85.allowed(e,self.rules)
                       and (kind=='自动' or e.kind==kind)
                       and not (dst[0]=='P' and dst[1] in self.md.avoid50)),None)
            if edge is None:
                legs.append(([],n+' → '+m+' 未找到路径'))
                pos=self.origin85(dst)
            else:
                lines=rp.geometry(self.graph,[edge],pos)
                if lines:pos=lines[-1][-1]
                legs.append((lines,n+' → '+m+' '+atlas85.action(edge)))
        return legs

    def recovery_path(self,names,chain=None):
        if len(names)<2:return self.msg.set('回正预览至少需要两个节点')
        if not all(n in self.nodes for n in names):return self.msg.set('请确认回正平台属于当前地图')
        typ='指定' if chain and self.tab==3 else '回正'
        if self.switch(5) is False:return
        self.mode.set(typ)
        self.sync()
        if chain:legs=self.draft85(chain)
        else:legs=rp.trip(self.graph,[dict(p=self.nodes[n][1]) for n in names],safe=True)[0]
        self.special(legs,False,typ+'路线')

    def origin85(self,src):
        if src[0]=='P':return rp.point(self.graph.plat[src[1]])
        rope=self.graph.lad[src[1]]
        return rope.x,(rope.y1+rope.y2)/2


def coverage85(g,rows,radius):
    spans={}
    for r in rows:
        p=g.plat.get(r['p'])
        if not p:continue
        x=rp.point(p,r.get('x'))[0]
        spans.setdefault(p.id,[]).append((max(p.x_min,x-radius),min(p.x_max,x+radius)))
    total=0
    for intervals in spans.values():
        end=float('-inf')
        for left,right in sorted(intervals):
            total+=max(0,right-max(left,end))
            end=max(end,right)
    return round(total)

def preview85(e,result):
    a,g=e.app,e.loot_graph
    h=home(a,g)
    radius=max(0,min(500,num(value(a,'PET_REACH'),150)))
    pet=value(a,'LOOT_MODE','pet')=='pet'
    def summary(rows):
        wait=times(a,rows) if pet else 0
        cost=sum(rp.trip(g,rows,h)[1])+wait
        t=f'{cost:.1f} 秒' if isfinite(cost) else '不可达或耗时未知'
        text=f'{len(rows)} 站 · {len(set(r["p"] for r in rows))} 个平台 · {t}'
        if pet:text+=f' · 停留 {wait:.1f} 秒 · 覆盖约 {coverage85(g,rows,radius)} px'
        return text
    ordered=result
    if 2<=len(result)<=32:
        try:ordered=rp.optimize(g,result,h)[0]
        except ValueError:pass
    info='当前草稿  '+summary(e.rows)+'\n原始生成  '+summary(result)
    if ordered!=result:info+='\n优化排序  '+summary(ordered)
    info+='\n\n'+('已含挂机点往返。' if h else '未计挂机点往返。')
    info+=('覆盖按同平台宠物半径合并估算。' if pet else '步行拾取仅估算站间移动。')
    info+='\n生成后原站位和停留将替换，保存前可一步撤销。'
    if ordered!=result:
        choice=messagebox.askyesnocancel('生成巡图拾取路线',info+'\n\n是 · 优化排序    否 · 原始生成    取消 · 保留草稿',parent=e.win)
        return None if choice is None else (ordered if choice else result)
    return result if messagebox.askyesno('生成巡图拾取路线',info+'\n采用生成结果？',parent=e.win) else None
