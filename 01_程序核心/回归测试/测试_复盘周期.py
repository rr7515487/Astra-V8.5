"""Offline regression. Only run in the check_ui85 sandbox."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch
import 主窗口与设置.主窗口 as app, 战斗与巡逻.核心运行 as bot

class Controls(TestCase):
    def test_stop_during_countdown(self):
        a=object.__new__(app.App)
        a.root=Mock()
        a.mode='preview'
        a.log=a._restore_start_buttons=Mock()
        a._cd_job='timer'
        a.stop_bot()
        a.stop_bot()
        a.root.after_cancel.assert_called_once_with('timer')
        self.assertIsNone(a._cd_job)
    def test_duplicate_keys(self):
        from 界面组件.交互规则 import bindings,register
        keys=app.HOTKEY_CHOICES
        with self.assertRaises(ValueError):bindings({'HOTKEY_STOP':'F11'},keys)
        with self.assertRaises(ValueError):bindings({'HOTKEY_HOME':'F6'},keys)
        old=bindings({},keys)
        api=Mock()
        api.RegisterHotKey.side_effect=lambda w,i,m,v:v!=keys['F4']
        self.assertEqual(register(api,bindings({'HOTKEY_STOP':'F4'},keys),old,keys),old)
        a=NS(save_config=Mock(return_value=None),restart_hotkeys=Mock())
        app.App.apply_keys85(a)
        a.restart_hotkeys.assert_not_called()

    def test_full_hotkey(self):
        a=object.__new__(app.App)
        a.log=a._plat_use_here=Mock()
        a._plat_use_here=Mock()
        a._cur_pos=Mock(return_value=NS(pid=3,x=72))
        a.vars={k:(Mock(get=Mock(return_value=v)),) for k,v in [('MODE','platform'),('PLAT_STYLE','full')]}
        for a.mode in ('preview','bot'):
            with patch.multiple(bot,MODE='platform',PATROL_STYLE='full'):
                a.use_current_x(True)
        a._plat_use_here.assert_not_called()
        self.assertEqual(a._cur_pos.call_count,2)

    def test_position(self):
        import 界面组件.交互规则 as guard,time,threading
        p=NS(id=3)
        st=NS(ok=True,platform=p,pid=3,x=1,y=2,map_id85=1,on_ladder=False)
        a=NS(latest_lock=threading.Lock(),latest=(object(),st),_position_epoch85=0,md=NS(id=1,platforms=[p]),last_arrival=time.monotonic())
        self.assertIs(guard.position(a)[0],st)
        st.position_time85=time.monotonic()-60
        self.assertIsNone(guard.position(a)[0])
        st.position_time85=time.monotonic()
        a._source_epoch=1
        self.assertIsNone(guard.position(a)[0])
        a._source_epoch=0
        a.md.id=2
        self.assertIsNone(guard.position(a)[0])
import 回归测试.测试_设置审查 as fixtures
class LongRun(TestCase):
    def test_ten_hours_simulated(self):
        from 配置与维护.运行会话 import Feedback85
        from 战斗与巡逻.控制入口 import Results
        import time
        f=Feedback85()
        r=Results()
        peak=0
        for i in range(10*3600*30):
            t=i/30
            if i%20==0:
                f.accepted('x',1,t)
                r.record('action',time.monotonic(),'returned')
            if i%60==1:f.evidence('血量相关',1,t)
            if i%60==5:f.evidence('经验相关',2,t)
            f.expire(t)
            peak=max(peak,len(f.pending))
        f.expire(t,True)
        d=f.result()
        self.assertEqual(d['已受理'],54000)
        self.assertEqual(d['已受理'],d.get('血量相关',0)+d['未确认'])
        self.assertLessEqual(peak,32)
        self.assertEqual(len(r.recent),128)
        self.assertEqual(len(r.summary()[1]),4)
    def test_foreign_frame(self):
        import time,threading
        a=object.__new__(app.App)
        a.latest_lock=threading.Lock()
        a._source_epoch=2
        a.last_arrival=5
        a.latest=None
        old=NS(source_epoch85=1,position_time85=time.monotonic())
        a._on_frame(object(),old)
        self.assertIsNone(a.latest)
        self.assertEqual(a.last_arrival,5)
        old.source_epoch85=2
        old.position_time85-=10
        a._on_frame(object(),old)
        self.assertEqual(a.atlas_sample85[0],old.position_time85)
        self.assertGreater(a.last_arrival,old.position_time85)
    def test_window_rebind(self):
        import threading
        a=object.__new__(app.App)
        a.latest_lock=threading.Lock()
        a.latest=(object(),None)
        a.atlas_sample85=(5,object())
        a._ring=[1]
        a.mode='preview'
        self.assertEqual(a._invalidate_source85(),1)
        self.assertEqual((a.mode,a.latest,a.atlas_sample85,a.last_arrival,a._ring),('idle',None,(0,None),0,[]))
        a.mode='bot'
        a._wins=[]
        a._fill_windows=a.log=Mock()
        a._win_selected(Mock())
        self.assertEqual((a.mode,a._source_epoch),('bot',1))
    def test_mode_save_failure(self):
        a=object.__new__(app.App)
        var=Mock()
        var.get.return_value='双机'
        a.vars={'RUN_MODE':(var,)}
        a.mode='preview'
        a._run_mode_view=Mock()
        a._run_mode_last='本机'
        a.test_remote=Mock(return_value=False)
        a._run_mode_changed()
        var.set.assert_called_once_with('本机')
        self.assertEqual(a._run_mode_last,'本机')
    def test_stop_pending(self):
        import threading
        a=object.__new__(app.App)
        a._stop_requested85=threading.Event()
        a._stop_requested85.set()
        a._stop_engine=Mock()
        a._launch_bot()
        a._stop_engine.assert_not_called()
    def test_migrations(self):
        from 界面组件.界面公共组件 import migrate_defaults85
        old=dict(MODE='patrol',LADDER_JUMP_STYLE='hold',SHIFT_EVERY=15,LOOT_SCROLL_CONF=.5,
                 ATTACK_RANGE_Y=4,ATTACK_RANGE_UP=5,HOME_TOLERANCE=32,SIDE_SWITCH_MORE=2)
        a=NS(profile='A',PLAN_EXCLUDE=app.App.PLAN_EXCLUDE)
        fresh=dict(old,CFG_VER=4,SIDE_V5=True,SCROLL_CONF_V4=True,MODE='platform')
        migrated=app.App._plan_from(a,dict(old))
        self.assertEqual(tuple(migrated[k] for k in old),('fixed','run',30,.35,4,5,40,.5))
        self.assertEqual(migrated['ATTACK_RANGE_DOWN'],4)
        special=migrate_defaults85(dict(old,PLAT_ATTACK_RANGE_Y=9,PLAT_ATTACK_RANGE_UP=2))
        self.assertEqual((special['PLAT_ATTACK_RANGE_UP'],special['PLAT_ATTACK_RANGE_DOWN']),(2,9))
        self.assertEqual(migrate_defaults85(dict(migrated)),migrated)
        self.assertEqual({k:v for k,v in migrate_defaults85(dict(fresh)).items() if k in fresh},fresh)

class Draft(TestCase):
    def test_elapsed_preserves_unsaved(self):
        import json
        a=self.demo()
        self.assertIsNotNone(a.save_config(quiet=True))
        before=json.loads(self.file.read_text(encoding='utf-8-sig'))
        a.v_loot_min.set("invalid")
        a.dirty=True
        a.total_sec=163
        a._save_elapsed85()
        after=json.loads(self.file.read_text(encoding='utf-8-sig'))
        self.assertEqual(after,dict(before,TOTAL_RUN_SEC=163))
        self.assertTrue(a.dirty)

    setUp=fixtures.Camp.setUp
    tearDown=fixtures.Camp.tearDown
    demo=fixtures.Camp.demo

    def test_rejected_plan(self):
        a=self.demo()
        a.plans={'one':{},'two':{'PROFILE':'B','MAP_JSON':'地图库/101030404.json'}}
        a.plan='one'
        self.assertIsNotNone(a.save_config(quiet=True))
        initial=self.file.read_bytes()
        with patch('tkinter.messagebox.showerror'),patch('配置与维护.配置存储.save',side_effect=OSError('test')),patch('配置与维护.方案管理.touch') as touch:
            self.assertFalse(a.switch_plan('two'))
            self.assertEqual((a.plan,a.profile),('one','offline'))
            self.assertEqual(self.file.read_bytes(),initial)
            touch.assert_not_called()
            a.v_loot_min.set('bad')
            self.assertFalse(a.switch_plan('two'))

    def test_migrate_roles(self):
        a=self.demo()
        a.profiles['B']=dict(a.profiles[a.profile])
        a.plans={k:{'PROFILE':a.profile} for k in ('one','two')}
        a.plan='one'
        self.assertTrue(a.delete_profile())
        self.assertEqual([r['PROFILE'] for r in a.plans.values()],['B','B'])
        self.assertNotIn('offline',a.profiles)
        a.duplicate_plan('two',custom='third',activate=False)
        self.assertEqual(a.plan,'one')
        self.assertIn('third',a.plans)

    def test_map_and_exit(self):
        a=self.demo()
        a.dirty=True
        with patch('tkinter.messagebox.askyesnocancel',return_value=None),patch.object(a.root,'destroy') as destroy:
            a.on_close()
            destroy.assert_not_called()
        mid=a.md.id
        with patch.object(a,'save_config',return_value=None):
            self.assertFalse(a._change_map85('地图库/101030404.json',a.root))
        self.assertEqual(a.md.id,mid)
        self.assertTrue(a.dirty)
class FeedbackTests(TestCase):
    def test_mode_and_accepted(self):
        import 战斗与巡逻.控制入口 as control85,threading,collections
        self.assertEqual(control85.mode_label85('platform','full'),'全图')
        self.assertEqual(control85.mode_label85('world','full'),'定点')
        kb=object.__new__(bot.PortalGuardKb)
        kb._input_lock=threading.RLock()
        kb._suspended=set()
        kb._kb=Mock()
        kb.history=collections.deque(maxlen=40)
        with patch.object(bot,'LAST_DIR_KEY',['right',0]):
            kb._kb.press.return_value=kb._kb.tap.return_value=False
            self.assertFalse(kb.press('left'))
            self.assertFalse(kb.tap('left'))
            self.assertFalse(kb.route_chord('left','x',.12))
            self.assertEqual(bot.LAST_DIR_KEY,['right',0])
            self.assertFalse(kb.history)
            kb._kb.press.return_value=True
            self.assertTrue(kb.press('left'))
            self.assertEqual(bot.LAST_DIR_KEY[0],'left')
    def test_failed_supply(self):
        for hp,mp,key in ((.1,1,'a'),(1,.1,'b')):
            st=NS(hp=hp,mp=mp,bars_valid=True)
            b=NS(kb=Mock(),last_pot=0,journal=Mock(),log=Mock())
            b.kb.tap.side_effect=[False,True]
            with patch.multiple(bot,USE_HP_CHECK=True,KEY_HP_POT='a',KEY_MP_POT='b',HP_POT_BELOW=.5,MP_POT_BELOW=.5):
                bot.Bot.potions(b,st)
                bot.Bot.potions(b,st)
                self.assertEqual(b.last_pot,0)
                b.kb.tap.assert_called_once_with(key)
                b.log.assert_not_called()
                b._pot_retry85=0
                bot.Bot.potions(b,st)
                self.assertGreater(b.last_pot,0)
                b.log.assert_called_once()
    def test_new_frames_while_holding(self):
        from 战斗与巡逻.战斗逻辑 import Feedback
        from 视觉识别.战斗状态条 import Memory
        for interval in (.55,.60,.61,.80):
            f=Feedback()
            d=NS(memory=Memory(),remember=Mock())
            o=NS(journal=Mock(),_patrol_hold_targets=lambda _,side,seen:seen)
            skill=dict(type='aoe',key='x')
            def see(t,cast):
                f.observe85(o,skill,'left',[(1,50,0)],None,1,t,d,t+.01,150,cast)
            for t in [0,interval/2,interval]:
                d.memory.live[1,1]=dict(hit=t,hp=.7 if t<interval else .4)
                see(t,t!=interval/2)
                see(t,False)
            self.assertEqual(d.remember.call_count,2)
            self.assertEqual(sum(c.args[0]=='有效射程样本' for c in o.journal.event.call_args_list),1)
            for i in range(1,40):see(interval+i*.1,False)
            self.assertNotIn('血量未下降',[c.args[0] for c in o.journal.event.call_args_list])
            before=f.last
            f.observe85(o,skill,'left',[(1,50,0)],None,1,10,d,11,150,False)
            self.assertEqual(before,f.last)
class Flow(TestCase):
    def test_evidence_ambiguity(self):
        from 配置与维护.运行会话 import Feedback85
        f=Feedback85()
        f.accepted('x',1,9)
        self.assertIsNone(f.evidence('血量相关',2,9.2))
        self.assertIsNone(f.evidence('血量相关',1,8.9))
        self.assertEqual(f.evidence('血量相关',1,9.2),'x')
        self.assertIsNone(f.evidence('经验相关',1,9.3))
        f.accepted('x',1,10)
        f.accepted('y',1,10.3)
        self.assertIsNone(f.evidence('经验相关',1,10.5))
        f.expire(12)
        self.assertEqual(f.result(),{'已受理':3,'血量相关':1,'重叠信号':1,'未确认':2,'待观察':0})
    def test_interrupt(self):
        import 战斗与巡逻.控制入口 as c,threading
        a=NS(kb=Mock(),motion=NS(manual_takeover=True))
        self.assertFalse(c.execute(a,'x',threading.Event()))
        a.kb.tap.assert_not_called()
        a._pending_skill85=(1,'x')
        c.resumed(a)
        self.assertIsNone(a._pending_skill85)
    def test_home_priority(self):
        import 战斗与巡逻.控制入口 as c
        a=NS(_combo_lock_until=11,flower_due=Mock(return_value=True),go_flower=Mock(),buffs=Mock(return_value=False),
             next_loot=1,loot_tour=Mock(),_release_wall_walk=Mock())
        self.assertFalse(c.home_tasks(a,10,True))
        a.go_flower.assert_not_called()
        self.assertTrue(c.home_tasks(a,12,True))
        a.go_flower.assert_called_once()
        a.buffs.assert_not_called()
        a.loot_tour.assert_not_called()
        a.flower_due.return_value=False
        self.assertTrue(c.home_tasks(a,13,True))
        a.loot_tour.assert_called_once()
class Lifecycle(TestCase):
    def test_stale_start(self):
        a=object.__new__(app.App)
        a._restore_start_buttons=Mock()
        a._launch_bot=a.log=Mock()
        a._launch_bot=Mock()
        a.mode='preview'
        token=a._checking85=object()
        a.stop_bot()
        a._checked_start85(token,True,True)
        a._launch_bot.assert_not_called()
        a._restore_start_buttons.assert_called_once()
    def test_control_first(self):
        import queue
        a=NS(ui_q=queue.Queue(),log_q=queue.Queue(),control_q85=queue.Queue(),queue_peak85=(0,0))
        cb=Mock()
        for _ in range(1024):a.ui_q.put(None)
        a.control_q85.put(cb)
        app.App._controls85(a)
        cb.assert_called_once()
        self.assertEqual(a.queue_peak85,(1024,0))
    def test_finish_waits_for_thread(self):
        worker=Mock(name='test')
        a=NS(engine=worker,recorder=NS(_th=None),root=Mock(),_close_started85=1e15,_finish_close85=Mock())
        app.App._finish_close85(a)
        a.root.destroy.assert_not_called()
        a.root.after.assert_called_once()
    def test_no_takeover_after_failure(self):
        import 界面组件.迷你面板 as mini60
        m=NS(paused=True,kb=Mock())
        a=NS(bot_obj=NS(motion=m))
        m.kb.release_all.return_value=False
        with patch.object(mini60.rf,'windows',return_value=[1]),patch.object(mini60.rf,'bring') as bring:
            self.assertIn('未确认',mini60.request(a,1))
            bring.assert_not_called()
    def test_agent_confirmation(self):
        from 连接与构建.游戏机代理 import Agent
        agent=NS(log=Mock(),release_all=Mock(return_value=False))
        self.assertIs(Agent._release_report85(agent,'断线'),False)
        self.assertIn('未确认',agent.log.call_args[0][0])
class UiTests(TestCase):
    setUp=fixtures.Camp.setUp
    tearDown=fixtures.Camp.tearDown
    demo=fixtures.Camp.demo
    def test_search_help(self):
        import 界面组件.教程中心 as guide55
        a=self.demo()
        s=a.tree55
        for name in ('BOSS','语音','键位','巡图拾取','地图编辑中心'):
            s.query.set(name)
            s.filter()
            self.assertTrue(s.matches,name)
            if name=='地图编辑中心':
                self.assertEqual(sum(x.endswith(' · 地图编辑中心') for x in s.results.get(0,'end')),1)
        a.guide55=Mock()
        for page in ('定点挂机','平台巡逻','抢怪模式','全图巡逻'):
            a._cur_page=page
            a.section55='技能'
            guide55.show(a)
            self.assertEqual(guide55.ROWS[a.guide55.filter.call_args[0][0]][0],'职业技能与等级')

        with patch.object(guide55,'ROWS',guide55.ROWS[::-1]):
            for (number,part),title in guide55.SECTIONS.items():
                a._cur_page=next(k for k,v in guide55.PAGES.items() if v==number)
                a.section55=part
                guide55.show(a)
                self.assertEqual(guide55.ROWS[a.guide55.filter.call_args[0][0]][0],title)
    def test_scaled_panel(self):
        import 界面组件.迷你面板 as mini60
        a=self.demo()
        a._cd_job='timer'
        a.profile='模拟长名称测试'*12
        with patch('战斗与巡逻.增益计时.status',return_value=('花 0:59','10秒后重试')):
            for scale,width,height in [(4/3,1366,768),(2,1280,720),(8/3,1024,600)]:
                self.root.tk.call("tk","scaling",scale)
                for small in (False,True):
                    a.prefs={'small60':small}
                    with patch('界面组件.迷你面板.mini_work_area',return_value=(0,0,width,height)):
                        panel=mini60.Panel(a)
                        panel.next_scan=1e20
                        for _ in range(2):
                            panel.next_tick=0
                            panel.tick()
                            self.root.update_idletasks()
                        self.assertEqual(str(panel.stop.cget('state')),'normal')
                        self.assertLessEqual(panel.main.winfo_reqheight()+2,panel.size[1])
                        self.assertLessEqual(panel.bottom.winfo_reqwidth()+26,panel.size[0])
                        self.assertLessEqual(panel.size[0],width)
                        self.assertLessEqual(panel.size[1],height)
                        panel.win.destroy()

    def test_mini_reflow(self):
        import 界面组件.迷你面板 as mini60
        a=self.demo()
        a.prefs={'small60':True}
        with patch('界面组件.迷你面板.mini_work_area',return_value=(0,0,1366,768)),patch('战斗与巡逻.增益计时.status') as status:
            panel=mini60.Panel(a)
            panel.next_scan=1e20
            sizes=[]
            for trip in ('','15秒后重试',''):
                status.return_value=('花 0:43',trip)
                panel.next_tick=0
                panel.tick()
                sizes.append(panel.size[1])
            self.assertGreater(sizes[1],sizes[0])
            self.assertEqual(sizes[0],sizes[-1])

class Media(TestCase):
    def test_capture_exception(self):
        from 数据与分析.录像记录 import Recorder
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            log=Mock()
            r=Recorder(Mock(side_effect=OSError("capture")),str,log,folder)
            r.start()
            r._th.join(3)
            self.assertFalse(r.on)
            self.assertEqual(r.stage85,'failed')
            self.assertNotIn("录影已存",str(log.call_args_list))
    def test_release_labels(self):
        import 界面组件.操作辅助 as ease45
        row=dict(key='x',name='强力攻击',type='single',wait=.7,cd=0)
        for mode in ('fixed','platform'):
            self.assertEqual(ease45.release_label85(mode,row),'条件长按')
        self.assertEqual(ease45.release_label85('grab',row),'点按')
        self.assertEqual(ease45.release_label85('platform',dict(row,cd=1)),'点按')
