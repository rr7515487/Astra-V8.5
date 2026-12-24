"""Native off-screen CLI check through the normal Windows startup entry.
Does not attach the game, call os input, save settings, or contact a service."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
import tempfile
from pathlib import Path
from unittest.mock import Mock,patch
import sys
import tkinter as tk
from tkinter import ttk
import 战斗与巡逻.核心运行 as bot

def _widgets40(widget):
    for child in widget.winfo_children():
        yield child
        yield from _widgets40(child)

def run(app_class):
    import 界面组件.管理中心 as astra_center
    from 配置与维护.本地维护 import health
    class Sample(app_class):
        def _load_config(self):
            self._apply_loaded({"PROFILE":"示例角色","RUN_MODE":"本机","MAP_JSON":"地图数据/101030112.json",
                                "REMOTE_HOST":"","NAMETAG_PATH":"","YOLO_MODEL":"","PLAYER_BY_YOLO":False})
        def no(self,*args,**kw):pass
        init_panel=refresh_windows=start_preview=_start_hotkeys=_tick=_reload_templates=_run_mode_changed=save_config=no
    def blocked(*args,**kw):raise AssertionError("离线检查禁止发输入、连线或启动外部程序")
    with tempfile.TemporaryDirectory() as tmp,patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),\
            patch("socket.socket.connect",side_effect=blocked),patch("socket.socket.connect_ex",side_effect=blocked),\
            patch.object(bot.Keyboard,"_send",side_effect=blocked),patch("配置与维护.数据补写.retry",return_value=0),\
            patch("界面组件.桌面工具.Tools.poll",return_value=None),patch.object(sys.modules[app_class.__module__],"ensure_defaults",return_value=None),\
            patch("subprocess.Popen",side_effect=blocked),patch("tkinter.messagebox.showerror",side_effect=blocked):
        root=tk.Tk()
        root.withdraw()
        root.attributes("-alpha",0)
        errors=[]
        root.report_callback_exception=lambda t,v,tb:errors.append(repr(v))
        try:
            e=Sample(root)
            import 界面组件.预览性能 as perf62
            import numpy as np
            from PIL import ImageTk
            probe = np.full((48,64,3),(11,22,33),dtype=np.uint8)
            photo = ImageTk.PhotoImage(perf62.preview_image(probe,(128,96)),master=root)
            assert tuple(map(int,root.tk.splitlist(root.tk.call(str(photo),"get",20,20))))==(33,22,11)
            e.prefs = getattr(e,"prefs",{})
            perf62.open_panel(e)
            e._perf62.withdraw()
            root.update()
            e._perf62.destroy()
            import 界面组件.语音提醒 as voice_alert62
            voice_alert62.panel(e)
            e._voices62.withdraw()
            root.update_idletasks()
            assert all(voice_alert62.key(k) in e.vars for k in voice_alert62.OPTIONS)
            e._voices62.destroy()
            import 界面组件.界面框架55 as ui55
            if '--guide-shots' in sys.argv:
                from 界面组件.教程截图 import capture
                capture(e)
                assert not errors,errors
                return
            import 界面组件.教程中心 as guide55,re
            original_init=tk.Toplevel.__init__
            def hidden(win,*args,**kwargs):
                original_init(win,*args,**kwargs)
                win.withdraw()
            with patch.object(tk.Toplevel,'__init__',hidden),patch('webbrowser.open',side_effect=blocked),patch.object(tk.Toplevel,'deiconify',lambda w:None):
                button=next(w for w in _widgets40(root) if isinstance(w,ttk.Button) and w.cget('text')=='本页教程')
                # Execute the registered Tcl callback without taking desktop focus.
                callback=re.search(r'\[([^ ]+)',root.bind('<F1>')).group(1)
                root.tk.call(callback,'F1')
                assert e.guide55.current==0
                label=next(w for w in e.guide55.body.winfo_children() if isinstance(w,tk.Label))
                root.tk.call(re.search(r'\[([^ ]+)',label.bind('<Button-1>')).group(1),'click')
                zoom=next(w for w in e.guide55.win.winfo_children() if isinstance(w,tk.Toplevel))
                assert zoom.winfo_children()[0].photo.width()==1366
                zoom.destroy()
                assert set(e.pages)==set(guide55.PAGES),list(e.pages)
                for name in e.pages:
                    e.show_page(name)
                    button.invoke()
                    g=e.guide55
                    assert int(guide55.ROWS[g.current][2])==guide55.PAGES[name],name
                ui55.goto(e,'共用·按键喝水','增益')
                e.open_readme()
                assert e.guide55 is g and g.current==16
                for i,row in enumerate(guide55.ROWS):
                    g.filter(i)
                    assert g.photo and row[0] in g.body.get('1.0','end'),row[0]
                g.search.insert(0,'子弹')
                assert g.current==15
                g.search.insert('end','xyz')
                g.filter()
                assert g.current is None
                with patch.object(guide55,'ART',Path(tmp)):
                    g.clear()
                    assert '无法加载' in g.body.get('1.0','end')
                g.win.destroy()
                e.open_readme()
                assert e.guide55 is not g
                e.guide55.win.destroy()
                assert not errors,errors
            e.show_home()
            import 界面组件.收益界面 as yield_ui60
            with patch.object(tk.Toplevel,'__init__',hidden):
                yield_ui60.smoke(e,root)
                import 配置与维护.方案管理 as plans60
                with patch.object(e,'plans',{'甲':{},'乙':{'PROFILE':'龙骑'}}), patch.object(e,'plan','甲'), patch.object(e,'prefs',{},create=True), patch.object(e,'stars',set(),create=True), patch.object(e,'save_ui'), patch.object(e,'switch_plan') as switched:
                    win=plans60.show(e)
                    items=list(_widgets40(win))
                    next(x for x in items if isinstance(x,ttk.Entry) and not isinstance(x,ttk.Combobox)).insert(0,'龙骑')
                    assert len(next(x for x in items if isinstance(x,ttk.Treeview)).get_children())==1
                    def click60(label):
                        next(x for x in items if isinstance(x,ttk.Button) and x.cget('text')==label).invoke()
                    click60('收藏')
                    assert e.stars=={'乙'}
                    with patch.object(e,'mode','bot'):
                        click60('使用选中方案')
                        switched.assert_not_called()
                    click60('使用选中方案')
                    switched.assert_called_once_with('乙')
                    win.destroy()
            ui55.monitor(e,True);root.update()
            assert len(e.home_split.panes())==1
            ui55.monitor(e,False);root.update()
            assert len(e.home_split.panes())==2
            for key in ('诊断事件','路线记录','运行日志'):e.tabs55[key].invoke()
            e.drawer55.invoke();e.drawer55.invoke()
            e.logtoggle60.invoke()
            assert len(e.home_split.panes())==1
            e.logtoggle60.invoke()
            assert len(e.home_split.panes())==2
            for name,tab in e.tabs60.items():
                tab.invoke()
                root.update()
                assert e.current60==name
            e.select60('巡逻路线')
            mid=str(e.md.id)
            pid=e.md.platforms[0].id
            e.full_patrol_routes[mid]=[pid]
            e.policy60('smart')
            e._full_route_refresh(0)
            e.change60(3)
            import json
            cfg=json.loads(json.dumps(e.collect_config()))
            assert cfg['SMART_HOLD60'][mid][str(pid)]==3 and cfg['SMART_PATROL']
            e.change60(9)
            assert e.hold60[mid][str(pid)]==3
            e._apply_loaded(cfg)
            assert e.saved60[mid][str(pid)]==3
            e.policy60('density')
            assert e.density25.get() and not e.vars['SMART_PATROL'][0].get()
            e.policy60('timed')
            e._load_config()
            tree=e.tree55
            from 界面组件.侧栏导航 import PAGES,GROUPS
            assert root.bind('<Control-k>')
            for title,(page,part) in PAGES.items():
                e.nav55[title].invoke();root.update()
                assert (e._cur_page,e.section55)==(page,part),title
            with patch('界面组件.操作辅助.skill_table') as table:
                for title,mode in zip(('定点技能','平台与全图技能','抢怪技能'),('fixed','platform','grab')):
                    e.nav55[title].invoke()
                    root.update()
                    page = {'fixed':'定点挂机','platform':'平台巡逻','grab':'抢怪模式'}[mode]
                    assert (e._cur_page, e.section55, e.hub85.mode) == (page, '技能', mode)
                    table.reset_mock()
                    next(b for b in e.hub85.buttons if b.cget('text') == '编辑表格').invoke()
                    table.assert_called_once_with(e,mode)
            with patch.object(e.tools24,'show') as tools:
                for i,title in enumerate(GROUPS['数据分析']):
                    e.nav55[title].invoke()
                    tools.assert_called_with(i)
            tree.query.set('____')
            assert not tree.matches
            tree.clear()
            tree.expand('巡逻设置')
            e.nav55['全图巡逻'].invoke();root.update()
            assert e._cur_page=='全图巡逻'
            tree.expand('系统设置')
            e.nav55['人物定位'].invoke();root.update()
            assert e._cur_page=='共用·人物定位'
            tree.toggle();root.update()
            assert tree.compact
            tree.focus()
            tree.query.set('子弹')
            tree.choose();root.update()
            assert e._cur_page=='共用·按键喝水' and e.section55=='会员补给'
            assert '会员补给' in dict(e.jump_targets[e._cur_page])
            tree.pin('人物定位')
            tree.restore({'navigation55':dict(groups=['角色管理'],pins=tree.pins[:])})
            assert '人物定位' in tree.pinbuttons
            tree.pinbuttons['人物定位'][0].invoke();root.update()
            assert e._cur_page=='共用·人物定位'
            e._mark_setting55();tree.paint()
            assert tree.dots['人物定位'].cget('text')=='●'
            e.dirty=False;tree.paint()
            assert not tree.dots['人物定位'].cget('text')
            for title in ('增益管理','自动补给','快速配置','拾取设置'):
                e.nav55[title].invoke();root.update()
            e.show_home()
            e.prefs={'size55':[1366,768],'monitor55':True}
            ui55.restore_layout(e);root.update()
            assert e.monitor55
            e.show_page('快速开始');root.update()
            assert not e.monitor55
            e.show_home()
            count=0
            for _ in range(2):
                for n in e.pages:
                    e.show_page(n);root.update()
                    e.show_home();root.update()
                    count+=1
            # Verify the real control, configuration writer and runtime, isolated from user settings.
            import json
            import 数据与分析.复盘工具 as review40
            old=bot.DYNAMIC_SKILLS40
            dest=_layout.locate(Path(tmp)/'config.json')
            with patch.object(sys.modules[app_class.__module__],'CONFIG_PATH',str(dest)):
                switches=[w for w in _widgets40(root) if isinstance(w,ttk.Checkbutton) and str(w.cget('text')).startswith('动态选技能')]
                assert len(switches)==1
                e.vars['DYNAMIC_SKILLS40'][0].set(False)
                flags60=('COMBAT_BARS60','BOSS_ALERT60','FLOWER_DIGITS60')
                for flag in flags60:
                    var=e.vars[flag][0]
                    var.set(True)
                    next(w for w in _widgets40(root) if isinstance(w,ttk.Checkbutton) and str(w.cget('variable'))==str(var)).invoke()
                    assert not var.get()
                switches[0].invoke()
                assert app_class.save_config(e,quiet=True) and bot.DYNAMIC_SKILLS40
                saved=json.loads(dest.read_text(encoding='utf-8-sig'))
                for flag in flags60:
                    assert saved[flag] is False and not getattr(bot,flag),flag
                    e.vars[flag][0].set(True)
                assert saved['DYNAMIC_SKILLS40'] is True
                e.vars['DYNAMIC_SKILLS40'][0].set(False)
                from 配置与维护.配置存储 import read
                # Load the isolated file through the normal loader.
                import 配置与维护.配置存储 as astra_store
                with patch("地图与寻路.地图库.migrate_root",return_value=0):
                    app_class._load_config(e)
                for flag in flags60:
                    assert not e.vars[flag][0].get(),flag
                    e.vars[flag][0].set(True)
                assert read(dest)['DYNAMIC_SKILLS40'] is True
                assert e.vars['DYNAMIC_SKILLS40'][0].get()
                switches[0].invoke()
                assert app_class.save_config(e,quiet=True) and not bot.DYNAMIC_SKILLS40
                assert all(getattr(bot,k) for k in flags60)
                bot.DYNAMIC_SKILLS40=old
            menu=e.more_tools.nametowidget(e.more_tools.cget('menu'))
            menu.invoke('实时画面浮窗')
            root.update()
            e.live40.destroy()
            import 界面组件.操作辅助 as ease45
            with patch.object(ease45,'prefs',return_value=Path(tmp)/'prefs.json'):
                ease45.track(e,True)
                for mode in e.skills_by:
                    w=ease45.skill_table(e,mode)
                    root.update();w.destroy()
                ease45.groups(e).destroy()
                import 界面组件.桌面工作流 as desktop50
                desktop50.launch(e).destroy()
                desktop50.watch(e).destroy()
                desktop50.diagnostics(e,{'id':'test','times':{}}).destroy()
                from 界面组件.迷你界面 import MiniBar
                from 界面组件.迷你侧栏 import MiniSide
                import 配置与维护.配置存储 as store50
                hist=_layout.locate(Path(tmp)/'history'/'config.json')
                store50.save(hist,{'MODE':'fixed'})
                store50.save(hist,{'MODE':'platform'})
                with patch('界面组件.界面公共组件.CONFIG_PATH',str(hist)):
                    desktop50.history(e).destroy()
                e.prefs={}
                import 界面组件.迷你面板 as mini60
                with patch.object(tk.Toplevel,'__init__',hidden),patch.object(e,'save_ui',side_effect=e.prefs.__setitem__):
                    panel=mini60.Panel(e)
                    panel.next_scan=float('inf')
                    panel.tick()
                    root.update_idletasks()
                    panel.place()
                    height=panel.size[1]
                    panel.toggle()
                    panel.tick()
                    assert panel.small and panel.size[1]<height
                    fake60=Mock(flower=True,flower_retry=0,flower_seen=True,_clock60=None,_eta60=None,
                                _flower_trip60=False,mini_seen60=None,motion=Mock(paused=True,lie_active=True,map_lost=False,_boss_alert60=-100))
                    fake60.flower_left.return_value=17
                    with patch.object(e,'bot_obj',fake60):
                        with patch.object(fake60.motion,'lie_active',False):
                            panel.next_tick=0
                            panel.tick()
                            assert panel.small and '0:17' in panel.flower60.cget('text')
                        panel.next_tick=0
                        panel.tick()
                        assert not panel.small and "0:17" in panel.flower60.cget("text")
                    panel.next_tick=0
                    panel.tick()
                    assert panel.small
                    panel.win.destroy()
                for cls in (MiniBar,MiniSide):
                    m=cls(e)
                    m.win.update_idletasks()
                    desktop50.fold(m,True)
                    m.win.destroy()
                from types import SimpleNamespace
                from unittest.mock import patch as simulate
                if e.md and e.md.platforms:
                    platform=max(e.md.platforms,key=lambda p:p.x_max-p.x_min)
                    event=SimpleNamespace(x=5,y=5)
                    with simulate.object(desktop50,'point',side_effect=[(platform,10),(platform,90)]),simulate('tkinter.messagebox.askyesno',return_value=True):
                        desktop50.drag(e,event,'start');desktop50.drag(e,event,'end')
                        assert str(e.vars['PLAT_X_MAX'][0].get())=='90'
                    mid=str(e.md.id)
                    e.full_patrol_routes[mid]=[platform.id]
                    with simulate.object(e.full_route_canvas,'winfo_width',return_value=540),simulate.object(e.full_route_canvas,'winfo_height',return_value=320):
                        e._full_route_draw()
                        key=e._preview_signature
                        e.md.avoid50={99999}
                        e._full_route_draw()
                        assert e._preview_signature!=key
                        e.md.avoid50=set()
                    e.full_patrol_routes[mid]=[]
                    ease45.track(e,True)
                e.route.append({'p':1})
                ease45.track(e)
                ease45.restore(e,True)
                assert e.route==e.prev45['loot']
                ease45.simplify(e,True);ease45.simplify(e,False)
                ease45.summary(e,dict(id='test',counts={},times={},platforms={},seconds=10)).destroy()
                files=list((_layout.locate(Path(ease45.__file__).parent.parent/'地图库')).glob('[0-9]*.json'))
                if files:ease45.inspect_map(root,files[0].name).destroy()
            review40.heat(root,{'platforms':{'3':{'经验':23,'驻留':13}}})
            root.update()
            from 离线验证.界面布局检查 import check
            check(e)
            w=astra_center.open_center(e,Path(tmp))
            w.withdraw()
            def visit(window,kind):
                if isinstance(window,kind):yield window
                for child in window.winfo_children():yield from visit(child,kind)
            book=next(visit(w,ttk.Notebook))
            assert len(book.tabs())==4
            for item in book.tabs():book.select(item);root.update()
            for b in visit(w,ttk.Button):
                if b.cget("text") in ("只读环境体检","预览可归档文件","刷新"):b.invoke();root.update()
            assert not errors,errors
            w.destroy();root.update()
            print(f"{ASTRA_VERSION} native UI smoke: {count} page/home cycles, 4 center tabs, 3 button actions; no real game/agent",flush=True)
            print(health(Path(__file__).parent.parent),flush=True)
        finally:
            root.destroy()
