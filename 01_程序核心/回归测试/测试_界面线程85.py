"""Tk 事件循环和线程交接。仅模拟对象，无输入、采集或网络。"""
import queue
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from 主窗口与设置 import 主窗口 as app
from 主窗口与设置 import 启动与停止 as run


class Lifecycle(unittest.TestCase):
    def setUp(self):
        a = self.a = app.App.__new__(app.App)
        a.root = Mock()
        a.btn_start, a.btn_stop = Mock(), Mock()
        a.log, a._restore_start_buttons = Mock(), Mock()
        a._launch_bot, a.start_preview = Mock(), Mock()
        a.engine = Mock()
        a.engine.is_alive.return_value = True
        a._engine_kind = a.mode = 'preview'
        a._source_epoch = 1
        a._stop_requested85 = threading.Event()
        a.ui_q, a.control_q85, a.log_q = queue.Queue(), queue.Queue(), queue.Queue()
        a.queue_peak85 = (0,0)
        stop = patch.object(run.bot, 'STOP_EVENT', threading.Event())
        stop.start()
        self.addCleanup(stop.stop)

    def wait(self):
        self.assertFalse(self.a._stop_engine())
        self.a._wait_engine85()
        return self.a.root.after.call_args.args[1]

    def test_heartbeat(self):
        # Tk 在同进程中共享事件队列，用新解释器排除其他窗口残留的 after 事件。
        import subprocess, sys
        code = ("from 回归测试.测试_界面线程85 import Lifecycle; "
                "case=Lifecycle('test_heartbeat'); case.setUp(); "
                "\ntry: case.measure_heartbeat()\nfinally: case.doCleanups()")
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', code],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=30, encoding='utf8', errors='replace')
        print(result.stdout, flush=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('invalid command name', result.stdout)
        self.assertNotIn('Exception in Tkinter callback', result.stdout)

    def measure_heartbeat(self):
        a = self.a
        root = a.root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        times = []
        def beat():
            times.append(time.perf_counter())
            if not done.get():
                self.beat_job=root.after(10,beat)
        done = tk.BooleanVar(root,False)
        worker = a.engine = threading.Thread(target=time.sleep,args=(.25,))
        worker.start()
        self.addCleanup(worker.join)
        beat()
        def request():
            start=time.perf_counter()
            if not a._stop_engine():
                a._wait_engine85()
            print('REQUEST_MS',round((time.perf_counter()-start)*1000,2),flush=True)
        root.after(15,request)
        root.after(450,done.set,True)
        root.wait_variable(done)
        root.after_cancel(self.beat_job)
        gap=max(y-x for x,y in zip(times,times[1:]))*1000
        print('HEARTBEAT_MAX_MS',round(gap,2),'SAMPLES',len(times),flush=True)
        self.assertLess(gap,180)
        a._launch_bot.assert_called_once()

    def test_wait_once(self):
        a=self.a
        cb=self.wait()
        a.engine.join.assert_not_called()
        cb()
        a._launch_bot.assert_not_called()
        self.assertTrue(run.bot.STOP_EVENT.is_set())
        a.engine.is_alive.return_value=False
        again=a.root.after.call_args.args[1]
        again()
        again()
        a._launch_bot.assert_called_once()
        self.assertIsNone(a._cd_job)

    def test_cancel_late(self):
        cb=self.wait()
        self.a.stop_bot()
        self.a.engine.is_alive.return_value=False
        cb()
        self.a._launch_bot.assert_not_called()
        self.a.root.after_cancel.assert_called_once()

    def test_close(self):
        cb=self.wait()
        self.a._closing=True
        cb()
        self.a.start_preview.assert_not_called()
        self.a._launch_bot.assert_not_called()

    def test_epoch(self):
        cb=self.wait()
        self.a._source_epoch+=1
        cb()
        self.a._launch_bot.assert_not_called()
        self.assertIsNone(self.a._cd_job)

    def test_stop_signal(self):
        cb=self.wait()
        self.a._stop_requested85.set()
        self.a.engine.is_alive.return_value=False
        cb()
        self.a._launch_bot.assert_not_called()

    def test_timeout(self):
        with patch.object(run.time,'monotonic',return_value=10) as clock:
            cb=self.wait()
            clock.return_value=11
            cb()
        self.a._launch_bot.assert_not_called()
        self.assertIsNone(self.a._cd_job)
        self.assertTrue(run.bot.STOP_EVENT.is_set())

    def test_control_errors(self):
        a=self.a
        action=Mock()
        a.control_q85.put(Mock(side_effect=ValueError('secret')))
        a.control_q85.put(action)
        a._controls85()
        action.assert_called_once()
        self.assertTrue(a.log.called)
        self.assertNotIn('secret',str(a.log.call_args))
        self.assertIn('ValueError',str(a.log.call_args))

    def test_bounded_drain(self):
        a=self.a
        for i in range(200):
            a.ui_q.put(Mock())
        a._pump85()
        self.assertGreater(a.ui_q.qsize(),0)
        self.assertLess(a.ui_q.qsize(),200)
        a.root.after.assert_called_once()
        a._closing=True
        a._pump85()
        a.root.after.assert_called_once()

    def test_queue_order_and_throttle(self):
        a=self.a
        seen=[]
        for _ in range(3):
            a.ui_q.put(Mock(side_effect=RuntimeError('secret')))
        a.ui_q.put(lambda:seen.append('ui'))
        a.control_q85.put(lambda:seen.append('control'))
        a._pump85()
        # 处理耗时超过预算时必须由排定的下一批接续，不能要求首批清空。
        for _ in range(3):
            if a.ui_q.empty():
                break
            self.assertEqual(a.root.after.call_args.args[0],8)
            a.root.after.call_args.args[1]()
        self.assertEqual(seen,['control','ui'])
        a.log.assert_called_once()
        self.assertNotIn('secret',str(a.log.call_args))

    def test_real_cancel_button(self):
        a=self.a
        root=a.root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        a.btn_start=tk.Button(root)
        a.btn_stop=tk.Button(root)
        self.assertFalse(a._stop_engine())
        a._wait_engine85()
        self.assertIn('取消',a.btn_start.cget('text'))
        a.btn_start.invoke()
        root.update_idletasks()
        self.assertIsNone(a._cd_job)
        self.assertIsNone(a._wait_token85)
        a.start_preview.assert_called_once()
        a._launch_bot.assert_not_called()

    def test_late_poll_expired(self):
        with patch.object(run.time,'monotonic',return_value=0) as clock:
            cb=self.wait()
            self.a.engine.is_alive.return_value=False
            clock.return_value=5
            cb()
        self.a._launch_bot.assert_not_called()

    def test_old_session(self):
        a=self.a
        a._active_run80=object()
        current=a.bot_obj=Mock()
        a._finish_worker85(object())
        self.assertIs(a.bot_obj,current)
        self.assertTrue(a.ui_q.empty())

    def test_queue_budget_and_shutdown(self):
        a=self.a
        seen=[]
        a.ui_q.put(lambda:time.sleep(.012))
        a.ui_q.put(lambda:seen.append(1))
        a._pump85()
        self.assertEqual(seen,[])
        self.assertEqual(a.root.after.call_args.args[0],8)
        a.root.after.call_args.args[1]()
        self.assertEqual(seen,[1])
        a.root.after.reset_mock()
        a.control_q85.put(lambda:setattr(a,'_closing',True))
        a.ui_q.put(lambda:seen.append(2))
        a._pump85()
        self.assertEqual(seen,[1])
        a.root.after.assert_not_called()

    def test_finish_reports_errors(self):
        a=self.a
        a.bot_obj=Mock()
        a.bot_obj.kb.history=None
        a.bot_obj.journal.data.side_effect=ValueError('secret')
        a._bot_ended=Mock()
        token=a._active_run80=object()
        a._finish_worker85(token)
        self.assertIsNone(a.bot_obj)
        a.ui_q.get_nowait()()
        a._bot_ended.assert_called_once()
        self.assertEqual(a.log.call_count,2)
        self.assertNotIn('secret',str(a.log.call_args_list))


class Retirement(unittest.TestCase):
    def setUp(self):
        self.a = a = app.App.__new__(app.App)
        a.root, a.log, a.ui_q = Mock(), Mock(), queue.Queue()
        self.token = a._active_run80 = object()
        a._bot_ended = Mock()
        a._sync_start_controls = Mock()
        a.recorder = Mock(_th=None)
        a.session_start = None
        self.release = threading.Event()
        self.thread = threading.Thread(target=self.release.wait, args=(8,))
        self.thread.start()
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.release.set)
        a.bot_obj = Mock()
        a.bot_obj.kb.history = []
        a.bot_obj.per._athread = self.thread
        a.bot_obj.journal.data.return_value = None
        a.bot_obj._shutdown85 = {}

    def test_retire_states(self):
        from 配置与维护.运行状态 import retire
        self.assertTrue(retire(None))
        self.assertFalse(retire(threading.current_thread()))
        self.assertTrue(retire(threading.Thread()))
        self.assertFalse(retire(self.thread, 0))
        self.release.set()
        self.thread.join(2)
        self.assertTrue(retire(self.thread))

    def test_deferred(self):
        a = self.a
        worker = a.bot_obj
        a._finish_worker85(self.token)
        a._finish_worker85(self.token)
        self.assertIsNone(a.bot_obj)
        with patch.object(self.thread, 'join', side_effect=AssertionError):
            a.ui_q.get_nowait()()
            self.assertTrue(a.ui_q.empty())
            a._bot_ended.assert_not_called()
            a.start_bot()
            a.start_preview()
            self.assertEqual(a.root.after.call_count, 1)
        self.assertEqual(worker._shutdown85['pending'], ['感知'])
        self.release.set()
        self.thread.join(2)
        callback = a.root.after.call_args.args[1]
        callback()
        callback()
        a._bot_ended.assert_called_once()
        self.assertEqual(worker._shutdown85['pending'], [])
        worker.journal.data.assert_called_once()

    def test_close_pending(self):
        a = self.a
        a._finish_worker85(self.token)
        a._closing = True
        a._close_started85 = 0
        a.ui_q.get_nowait()()
        a._bot_ended.assert_not_called()
        with patch.object(time, 'monotonic', return_value=5):
            a._finish_close85()
            a._finish_close85()
        a.root.destroy.assert_not_called()
        a.root.after.assert_called_once()
        a.root.title.assert_called_once()
        self.release.set()
        self.thread.join(2)
        with patch('数据与分析.效率对比.finish'):
            a.root.after.call_args.args[1]()
        a.root.destroy.assert_called_once()

    def test_restarted_callback(self):
        from 配置与维护.运行状态 import finish
        a = self.a
        other = object()
        a._bot_ended.side_effect = lambda: setattr(a, '_active_run80', other)
        show = Mock()
        finish(a, self.token, 'old', show)
        finish(a, self.token, 'old', show)
        self.assertIs(a._active_run80, other)
        a._bot_ended.assert_called_once()
        show.assert_not_called()

    def test_each_owner(self):
        from 配置与维护 import 运行状态 as rt
        a = self.a
        worker = a.bot_obj
        worker.motion._sthread = worker.motion._lie_thread80 = self.thread
        a.engine = self.thread
        rt.hold_workers(a, self.token, worker)
        self.assertEqual(rt.pending_workers(a), ['感知', '扫描', '辅助', '引擎'])
        self.assertIs(a._retiring85['token'], self.token)
        self.assertGreater(a._retiring85['since'], 0)

    def test_close_preview_workers(self):
        a = self.a
        a._closing = True
        a._close_started85 = time.monotonic()
        a._aux_thread85 = self.thread
        a._finish_close85()
        a.root.destroy.assert_not_called()

    def test_stale_poll(self):
        a = self.a
        a._finish_worker85(self.token)
        a.ui_q.get_nowait()()
        a._active_run80 = object()
        a.root.after.call_args.args[1]()
        a._bot_ended.assert_not_called()
        a.root.after.assert_called_once()

    def test_capture_contention(self):
        from 战斗与巡逻.核心运行 import Perception
        p = Perception.__new__(Perception)
        p.grabber = Mock()
        entered = threading.Event()
        p._async_loop = lambda: (entered.set(), self.release.wait(6))
        gate = threading.Barrier(4)
        seen = []
        def start():
            gate.wait(3)
            p.start_async()
            seen.append((p._athread, p._alock))
        callers = [threading.Thread(target=start) for _ in range(4)]
        try:
            for t in callers:
                t.start()
            for t in callers:
                t.join(4)
            self.assertTrue(entered.wait(2))
            self.assertEqual(len(seen), 4)
            self.assertEqual(len(set(seen)), 1)
        finally:
            self.release.set()
            for t in callers:
                if t.ident is not None:
                    t.join(4)
            p.stop_async()
        self.assertIsNone(p._athread)

    def test_concurrent_stop(self):
        from 战斗与巡逻.核心运行 import Perception
        p = Perception.__new__(Perception)
        p._athread = self.thread
        p.grabber = Mock()
        entered = threading.Event()
        p.grabber.close.side_effect = lambda: (entered.set(), self.release.wait(5))
        owner = threading.Thread(target=p.stop_async)
        owner.start()
        try:
            self.assertTrue(entered.wait(2))
            p.stop_async()
            p.start_async()
            self.assertIs(p._athread, self.thread)
            p.grabber.close.assert_called_once()
        finally:
            self.release.set()
            owner.join(3)
        self.assertFalse(owner.is_alive())
        self.assertIsNone(p._athread)

    def test_capture_start_error(self):
        from 战斗与巡逻.核心运行 import Perception
        p = Perception.__new__(Perception)
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                p.start_async()
        self.assertIsNone(p._athread)
        self.assertTrue(p._astop)
