"""Astra compact monitor. UI thread reads snapshots only."""
import time
import threading
import tkinter as tk
from tkinter import messagebox
import 连接与构建.远端焦点 as rf
from 界面组件.界面公共组件 import mini_work_area
from 界面组件.迷你侧栏 import MiniSide
from 视觉识别.经验识别 import fmt_num
from PIL import ImageTk
import 界面组件.状态徽标 as badges60

from 界面组件.主题设计 import PALETTE as C
BG,FG,MINT,DIM,LINE,RED=(C[k] for k in ('card','fg','cyan','muted','border','red_t'))
NAMES={rf.UU:'UU 远程',rf.AUTO:'Moonlight'}


def sessions(rows):
    return [(mode,row) for row in rows for mode in NAMES if rf.choose(mode,[row])]


def request(app,row):
    # Revalidate the actual device title, process and handle before suspending input.
    if row not in rf.windows():
        return '会话窗口已变化，请重新选择'
    bot=app.bot_obj
    if bot:
        motion=bot.motion
        if not motion.paused:
            app.toggle_pause()
        if not motion.paused:
            return '暂停未完成，请先手动暂停'
        try:
            if motion.kb.release_all() is False:
                return '松键未确认，保持暂停，请检查连接后重试'
        except Exception as exc:
            return f'松键异常，保持暂停 · {exc}'
        if row not in rf.windows() or bot is not app.bot_obj or not motion.paused:
            return '会话已变化，请重新选择'
    return rf.bring(rf.label(row))


class Panel:
    _draw_chart=MiniSide._draw_chart
    def __init__(self,app):
        self.app=app
        self.work_area=mini_work_area(app.root)
        w=self.win=tk.Toplevel(app.root)
        w.title('Astra · 迷你面板')
        w.overrideredirect(True)
        w.protocol('WM_DELETE_WINDOW',app.hide_mini)
        w.configure(bg=LINE)
        self.pin=bool(app.prefs.get('pin60',True))
        w.attributes('-alpha',min(1,max(.3,app.prefs.get('mini_opacity',100)/100)))
        self.small=bool(app.prefs.get('small60',False))
        self.next_tick=self.next_scan=0
        self.results=()
        self.scanning=False
        self.alarm=''
        self.main=tk.Frame(w,bg=BG,padx=12,pady=8)
        self.main.pack(fill='both',expand=True,padx=1,pady=1)
        def row(parent):
            r=tk.Frame(parent,bg=BG)
            r.pack(fill='x',pady=3)
            return r
        def lab(r,text='',color=FG,size=10,side='left'):
            l=tk.Label(r,text=text,bg=BG,fg=color,font=('Microsoft YaHei UI',size,'bold'),anchor='w')
            l.pack(side=side,padx=2)
            return l
        def btn(r,text,fn,bg=BG,fg=FG):
            b=tk.Button(r,text=text,command=fn,relief='flat',bd=0,bg=bg,fg=fg,
                        activebackground='#355361',activeforeground='white',cursor='hand2',
                        font=('Microsoft YaHei UI',10,'bold'),padx=6,pady=4)
            b.pack(side='right',padx=1)
            return b
        top=self.top=row(self.main)
        self.strip=bool(app.prefs.get('strip85',False))
        self.ribbon=tk.Frame(self.main,bg=BG)
        self.ribbon_label=lab(self.ribbon,'Astra   ·   等待数据',MINT)
        self.ribbon_more=btn(self.ribbon,'更多',self.menu,LINE)
        btn(self.ribbon,'标准',lambda:self.use_strip(False),LINE)
        btn(self.ribbon,'接管',self.take,MINT,BG)
        btn(self.ribbon,'主界面',app.hide_mini,LINE,MINT)
        self.ribbon_stop=btn(self.ribbon,'停止',app.stop_bot,LINE,RED)
        self.ribbon_pause=btn(self.ribbon,'暂停',app.toggle_pause,LINE)
        self.choices={k:tk.BooleanVar(w,app.prefs.get('strip_'+k,True)) for k in ('平台','血蓝','收益','动作','接花','健康')}
        self.fade=tk.BooleanVar(w,app.prefs.get('fade85',False))
        w.bind('<Enter>',lambda e:self.opacity(False))
        w.bind('<Leave>',lambda e:self.opacity(True))
        self.icon=lab(top)
        title=lab(top,'Astra',FG,13)
        self.state=lab(top,'待机',MINT)
        self.expand=btn(top,'',self.toggle)
        self.more=btn(top,'更多',self.menu)
        self.clock=lab(top,'00:00:00',FG,10,'right')
        self.quick=lab(top,'',MINT,12,'right')
        for el in (top,title,self.icon,self.clock,self.state,self.ribbon_label):
            el.bind('<Button-1>',self.down)
            el.bind('<B1-Motion>',self.drag)
            el.bind('<ButtonRelease-1>',self.save_position)
            el.bind('<Button-3>',self.menu)
            el.bind('<Double-Button-1>',lambda e:app.hide_mini())
        self.body=d=tk.Frame(self.main,bg=BG)
        self.identity=lab(row(d))
        self.bars=tk.Canvas(d,width=1,height=69,bg=BG,highlightthickness=0)
        self.bars.pack(fill='x')
        r=row(d)
        self.rates=[]
        for name in ('平均经验','近 5 分钟'):
            cell=tk.Frame(r,bg=BG)
            cell.pack(side='left',fill='x',expand=True)
            lab(row(cell),name,DIM,9)
            self.rates.append(lab(row(cell),'—',MINT,15))
        self.cv=tk.Canvas(d,bg=BG,width=1,height=84,highlightthickness=0)
        self.cv.pack(fill='x',pady=4)
        self.lines={}
        for key in ('当前动作','本层可见','采集状态',*NAMES.values()):
            r=row(d)
            lab(r,key,DIM)
            self.lines[key]=lab(r,'—',FG,10,'right')
        self.flower60=tk.Label(self.main,bg=BG,fg=MINT,font=('Microsoft YaHei UI',10,'bold'),anchor='w')
        self.bottom=r=row(self.main)
        self.arrow=btn(r,'▾',self.pick,MINT,BG)
        btn(r,'远程接管',self.take,MINT,BG)
        self.stop=btn(r,'停止',app.stop_bot,LINE,RED)
        btn(r,'展开主界面',app.hide_mini,LINE,MINT)
        self.pause=btn(r,'暂停',app.toggle_pause,LINE)
        self.map=lab(r)
        w.bind('<Escape>',lambda e:app.hide_mini())
        self.layout()

    def alive(self):
        return bool(self.win.winfo_exists())

    def opacity(self,leaving):
        alpha=min(1,max(.3,self.app.prefs.get('mini_opacity',100)/100))
        if leaving and self.fade.get() and not self.alarm:alpha=max(.3,alpha*.65)
        self.win.attributes('-alpha',alpha)

    def use_strip(self,on):
        self.strip=on
        self.small=False
        self.app.save_ui('strip85',on)
        self.app.save_ui('small60',False)
        self.layout()

    def layout(self):
        self.body.pack_forget()
        self.ribbon.pack_forget()
        if self.strip:
            for w in (self.top,self.bottom,self.flower60):w.pack_forget()
            self.ribbon.pack(fill='x')
            self.next_tick=0
            self.place()
            return
        if not self.top.winfo_manager():self.top.pack(fill='x',pady=3)
        if not self.bottom.winfo_manager():self.bottom.pack(fill='x',pady=3)
        if not self.small:self.body.pack(fill='x',before=self.flower60 if self.flower60.winfo_manager() else self.bottom)
        self.expand.configure(text='标准' if self.small else '极简')
        self.quick.configure(text='')
        self.map.configure(text='')
        self.next_tick=0
        self.place()

    def toggle(self):
        self.small=not self.small
        self.app.save_ui('small60',self.small)
        self.layout()

    def place(self):
        self.win.update_idletasks()
        l,t,r,b=self.work_area
        width=max(self.main.winfo_reqwidth()+4,456 if self.small else 365)
        h=self.main.winfo_reqheight()+2
        if h>b-t and not self.small and not self.strip:
            self.small=True
            self.layout()
            return
        self.size=(min(width,r-l),min(h,b-t))
        pos=self.app.prefs.get('posStrip85' if self.strip else 'pos60'+str(self.small))
        if not isinstance(pos,list) or len(pos)!=2 or not all(type(i)==int for i in pos):
            pos=(r-width-14,t+32)
        self.move(*pos)

    def move(self,x,y):
        l,t,r,b=self.work_area
        w,h=self.size
        x=max(l,min(x,r-w))
        y=max(t,min(y,b-h))
        self.win.geometry(f'{w}x{h}+{x}+{y}')

    def down(self,e):
        self.offset=e.x_root-self.win.winfo_x(),e.y_root-self.win.winfo_y()

    def drag(self,e):
        self.move(e.x_root-self.offset[0],e.y_root-self.offset[1])

    def save_position(self,e):
        x,y=self.win.winfo_x(),self.win.winfo_y()
        l,t,r,b=self.work_area
        w,h=self.size
        x=l if abs(x-l)<16 else r-w if abs(x+w-r)<16 else x
        y=t if abs(y-t)<16 else b-h if abs(y+h-b)<16 else y
        self.move(x,y)
        self.app.save_ui('posStrip85' if self.strip else 'pos60'+str(self.small),[x,y])

    def menu(self,e=None):
        a=self.app
        m=tk.Menu(self.win,tearoff=False)
        m.add_command(label='标准面板' if self.strip else '横向悬浮条',command=lambda:self.use_strip(not self.strip))
        sub=tk.Menu(m,tearoff=False)
        m.add_cascade(label='横条显示项',menu=sub)
        for key,var in self.choices.items():
            sub.add_checkbutton(label=key,variable=var,command=lambda k=key,v=var:a.save_ui('strip_'+k,v.get()))
        m.add_checkbutton(label='移开淡化',variable=self.fade,command=lambda:a.save_ui('fade85',self.fade.get()))
        def pin():
            self.pin=not self.pin
            self.win.attributes('-topmost',self.pin)
            a.save_ui('pin60',self.pin)
        for name,fn in [('返回主界面  Esc',a.hide_mini),('取消置顶' if self.pin else '窗口置顶',pin),
                        ('透明度',lambda:a.open_opacity(self.win)),('经典面板 · 预览与日志',lambda:a.show_mini(True))]:
            m.add_command(label=name,command=fn)
        def settings(label):
            a.hide_mini()
            a.root.after_idle(lambda:a.hub85.open(label))
        m.add_separator()
        for label in ('技能设置','平台巡逻','全图巡逻','接花设置','功能中心'):
            m.add_command(label=label,command=lambda n=label:settings(n))
        m.tk_popup(self.win.winfo_pointerx(),self.win.winfo_pointery())

    def pick(self):
        m=tk.Menu(self.win,tearoff=False,bg=BG,fg=FG,activebackground=LINE,activeforeground=MINT)
        m.add_command(label='自动选择',command=self.take)
        for mode,name in NAMES.items():
            rows=[r for k,r in self.results if k==mode]
            if not rows:m.add_command(label=name+'   未发现会话',state='disabled')
            for r in rows:
                m.add_command(label=name+'  ·  '+r[3][:32],command=lambda target=r:self.take(target))
        anchor=self.ribbon_more if self.strip else self.arrow
        m.tk_popup(anchor.winfo_rootx()-130,anchor.winfo_rooty()+anchor.winfo_height())

    def take(self,row=None):
        try:
            if row is None:
                self.results=sessions(rf.windows())
                if not self.results:
                    return messagebox.showinfo('远程接管','请先打开 UU 或 Moonlight 的远程会话。',parent=self.win)
                if len(self.results)>1:return self.pick()
                row=self.results[0][1]
            note=request(self.app,row)
        except Exception as exc:
            note='接管失败，请检查窗口和暂停状态。'+str(exc)
        self.app.log(note)
        if not note.startswith('已前置'):
            messagebox.showinfo('远程接管',note,parent=self.win)

    def scan(self):
        try:self.results=sessions(rf.windows())
        except Exception:self.results=()
        finally:self.scanning=False

    def tick(self):
        now=time.monotonic()
        if now<self.next_tick:return
        self.next_tick=now+.6
        if not self.scanning and now>=self.next_scan:
            self.scanning=True
            self.next_scan=now+4
            threading.Thread(target=self.scan,daemon=True).start()
        a=self.app
        b=a.bot_obj
        motion=getattr(b,'motion',None)
        paused=bool(motion and motion.paused)
        fresh=a.mode!='idle' and now-getattr(a,'last_arrival',0)<2
        alarm=''
        if motion:
            if getattr(motion,'lie_active',False):alarm='请手动接管'
            elif getattr(motion,'map_lost',False):alarm='地图丢失'
            elif now-getattr(motion,'_boss_alert60',-100)<12:alarm='艾利杰出现'
            elif not fresh and not paused:alarm='画面中断'
        if alarm and alarm!=self.alarm and self.strip:
            self.strip=False
            self.small=False
            self.opacity(False)
            self.layout()
        elif not alarm and self.alarm and a.prefs.get('strip85'):
            self.strip=True
            self.layout()
        elif alarm and alarm!=self.alarm and self.small:
            self.small=False
            self.layout()
        elif not alarm and self.alarm and not self.small and a.prefs.get('small60'):
            self.small=True
            self.layout()
        self.alarm=alarm
        import 战斗与巡逻.增益计时 as buff_clock60
        flower,trip=buff_clock60.status(b,time.time())
        if flower and not self.strip:
            first=not self.flower60.winfo_manager()
            caption=flower if self.small else flower.replace('花 ','神圣祈祷 ',1)
            label=caption+('\n'+trip if trip else '')
            reflow=self.flower60.cget('text').count('\n')!=label.count('\n')
            self.flower60.config(text=label)
            if first:
                self.flower60.pack(fill='x',before=self.bottom,pady=2)
            if first or reflow:self.place()
        elif self.flower60.winfo_manager():
            self.flower60.pack_forget()
            self.place()
        data=getattr(a,'mini_data60',{}) if fresh else {}
        badge=data.get('badge') or '初心者'
        if getattr(self,'badge',None)!=badge:
            self.photo=ImageTk.PhotoImage(badges60.sprite(badge).resize((30,30)),master=self.win)
            self.icon.configure(image=self.photo)
            self.badge=badge
        self.state.config(text='● '+(alarm or ('暂停' if paused else '运行中' if b else '待机')),
                          fg=RED if alarm else '#fac564' if paused else MINT)
        self.clock.config(text=a.s_session.cget('text'))
        self.pause.config(text=('▶' if paused else 'Ⅱ') if self.small else ('继续' if paused else '暂停'),
                          state='normal' if b else 'disabled')
        starting=getattr(a,'_cd_job',None) is not None or bool(getattr(a,'_checking85',None))
        self.stop.config(text='■' if self.small else '停止',state='normal' if b or starting or a.mode=='bot' else 'disabled')
        st=a.latest[1] if fresh and a.latest else None
        pid=getattr(st,'pid',None)
        loc=(data.get('map') or a.map55.cget('text').rstrip(' ▾'))[:11]
        if pid is not None:loc+=f' · P{pid}'
        avg=a.s_exp_avg.cget('text')
        if self.strip:
            def pct(k):
                ratio=data.get(k,(None,None))[0]
                return '—' if ratio is None else format(ratio,'.0%')
            from 界面组件.运行看板 import decision
            state='已暂停' if paused else decision(b,st,fresh,now)[0]
            values={'平台':loc if fresh else '等待画面','血蓝':f"HP {pct('HP')}   MP {pct('MP')}",
                    '收益':avg+'/h' if avg!='—' else '', '动作':state[:13],
                    '接花':'   '.join(x for x in (flower,trip) if x),
                    '健康':a.link55.cget('text') if fresh else '画面未更新'}
            msg='   │   '.join(v for k,v in values.items() if v and self.choices[k].get())
            self.ribbon_label.config(text='Astra   '+msg,wraplength=max(180,self.work_area[2]-self.work_area[0]-400),justify='left')
            self.ribbon_pause.config(text='继续' if paused else '暂停',state='normal' if b else 'disabled')
            self.ribbon_stop.config(state=self.stop.cget('state'))
            self.win.update_idletasks()
            if abs(self.main.winfo_reqwidth()+4-self.size[0])>18 or abs(self.main.winfo_reqheight()+2-self.size[1])>3:self.place()
            return
        if self.small:
            self.map.config(text=loc)
            self.quick.config(text=avg+'/h' if avg!='—' else avg)
        else:
            self.identity.config(text=f"{(data.get('name') or a.profile or '—')[:8]}  {data.get('job') or badge}  Lv.{data.get('level') or '—'}   {loc}")
            c=self.bars
            c.delete('all')
            w=c.winfo_width()
            for i,(k,color) in enumerate(zip(('HP','MP','EXP'),('#ff7478','#61cfff','#ffd35b'))):
                ratio,_=data.get(k,(None,None))
                y=i*22+12
                c.create_text(2,y,text=k,fill=FG,anchor='w')
                c.create_rectangle(40,y-4,w-65,y+4,fill=LINE,outline='')
                if ratio is not None:
                    c.create_rectangle(40,y-4,40+max(0,min(1,ratio))*(w-105),y+4,fill=color,outline='')
                c.create_text(w-2,y,text='—' if ratio is None else ('≈' if k in data.get('_cached85',()) else '')+format(ratio,'.2%' if k=='EXP' else '.0%'),fill=FG,anchor='e')
            for widget,value in zip(self.rates,(avg,fmt_num(a.exp_stats.rate_window(300)))):
                widget.config(text=value+('/h' if value!='—' else ''))
            self._draw_chart()
            action=alarm or a.s_state.cget('text')
            sample=getattr(b,'mini_seen60',None)
            count=str(sample[2])+' 只' if sample and fresh and not paused and sample[1]==pid and now-sample[0]<1 else '—'
            self.lines['当前动作'].config(text=action[:17],fg=RED if alarm else FG)
            info71=getattr(getattr(b,'motion',None),'identity71',None)
            if fresh and not paused and isinstance(info71,tuple) and 0<=now-info71[0]<.7:
                count+=f" · {info71[2]} {info71[1]}框"
            self.lines['本层可见'].config(text=count)
            self.lines['采集状态'].config(text=a.link55.cget('text'),fg=MINT if fresh else DIM)
            for mode,name in NAMES.items():
                n=sum(k==mode for k,_ in self.results)
                self.lines[name].config(text=f'● {n} 个会话窗口' if n else '○ 未发现会话',fg=MINT if n else DIM)
        if self.main.winfo_reqwidth()+2>self.size[0] or self.main.winfo_reqheight()+2>self.size[1]:
            self.place()
