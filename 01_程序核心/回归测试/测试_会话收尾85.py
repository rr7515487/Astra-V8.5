import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch


class Shutdown(unittest.TestCase):
    def trace(self, fail='', mode=None, guard=False, journal=True, repeat=1):
        import 战斗与巡逻.核心运行 as core
        import 配置与维护.运行状态 as rt
        events = []
        problem = RuntimeError('fixture')
        def step(name):
            def invoke(*args, **kwargs):
                events.append(name)
                if name == fail:
                    if mode == 'throw':
                        raise problem
                    return False
                return True
            invoke.__name__ = name
            return invoke
        kb = Mock(spec=core.PortalGuardKb) if guard else NS()
        kb.finish_inputs85 = step('guard')
        kb.release_all = step('release')
        bot = NS(kb=kb, motion=NS(stop_scanner=step('scanner')),
                 per=NS(stop_async=step('capture')), _run_session80=step('session'),
                 _phase85=NS(totals={}), log=Mock(side_effect=step('log')))
        if journal:
            bot.journal = NS(event=lambda key, **kw: step(key)(), flush=step('flush'))
        with patch.object(rt, 'retire', step('retire')), patch.object(core.control85, 'phase', step('phase')), patch.object(core.control85, 'Results', return_value=NS(summary=step('summary'))):
            try:
                for _ in range(repeat):
                    self.assertTrue(core.Bot.run(bot))
            except RuntimeError as exc:
                self.assertIs(exc, problem)
                events.append('raised')
        self.assertTrue(bot.motion._lie_stop)
        return events, [c.args[0] for c in bot.log.call_args_list]

    order = 'session release scanner capture retire summary log phase 状态汇总 结束 flush'.split()

    def test_normal(self):
        self.assertEqual(self.trace()[0], self.order)

    def test_guard(self):
        self.assertEqual(self.trace(guard=True)[0], ['session','guard'] + self.order[2:])

    def test_repeat(self):
        self.assertEqual(self.trace(repeat=2)[0], self.order * 2)

    def test_interrupt(self):
        self.assertEqual(self.trace('session','throw',journal=False)[0], self.order[:7]+['raised'])

    def test_failures(self):
        for name in self.order[1:4]:
            for mode in ('throw','false'):
                events, logs = self.trace(name, mode)
                seq = self.order.copy()
                seq.insert(seq.index(name)+1, 'log')
                self.assertEqual(events, seq)
                self.assertEqual(logs[0], '停止清理异常 '+name+' RuntimeError' if mode=='throw' else '停止清理未确认 '+name)

    def test_tail(self):
        for name in self.order[4:]:
            expected = self.order.copy()
            if name == 'summary':
                expected.remove('log')
            if name == 'phase':
                expected.remove('状态汇总')
            self.assertEqual(self.trace(name,'throw')[0], expected+['raised'])
            self.assertEqual(self.trace(name,'false')[0], self.order)

    def test_token(self):
        from 配置与维护.运行状态 import finish
        token = object()
        ui = NS(_active_run80=token, _bot_ended=Mock())
        show = Mock()
        for arg in (object(), token, token):
            finish(ui,arg,'report',show)
        ui._bot_ended.assert_called_once()
        show.assert_called_once()

    def test_window(self):
        from 主窗口与设置.主窗口 import App
        a = App.__new__(App)
        a.root, a.recorder, a.log = Mock(), NS(), Mock()
        a._close_started85 = 0
        a.engine = NS(name='fixture', is_alive=lambda: True)
        a._finish_close85()
        a.root.destroy.assert_not_called()
        a.root.after.assert_called_once_with(100, a._finish_close85)

    def test_leaf(self):
        from 配置与维护.会话收尾 import finish_session
        self.assertTrue(callable(finish_session))


class Isolation(unittest.TestCase):
    def setUp(self):
        import 战斗与巡逻.核心运行 as core
        import 配置与维护.运行状态 as runtime
        self.core = core
        self.retire = Mock(return_value=True)
        p = patch.object(runtime, 'retire', self.retire)
        p.start()
        self.addCleanup(p.stop)
        self.owner = NS(kb=NS(release_all=Mock()), motion=NS(stop_scanner=Mock()),
                        per=NS(stop_async=Mock()), journal=NS(event=Mock(), flush=Mock(return_value=None)),
                        log=Mock(), _run_session80=Mock(return_value=42))

    def execute(self):
        return self.core.Bot.run(self.owner)

    def test_primary(self):
        b = self.owner
        original = ValueError('private')
        b._run_session80.side_effect = original
        self.retire.side_effect = OSError('secret')
        b.journal.event.side_effect = RuntimeError('secret')
        b.journal.flush.side_effect = IOError('secret')
        with self.assertRaises(ValueError) as ctx:
            self.execute()
        self.assertIs(ctx.exception, original)
        b.journal.flush.assert_called_once_with(True)
        self.assertEqual([e[0] for e in b._shutdown85['errors']], ['retire','end','flush'])
        self.assertNotIn('secret', repr(b._shutdown85))

    def test_first_tail(self):
        problem = RuntimeError('first')
        self.retire.side_effect = problem
        self.owner.journal.flush.side_effect = ValueError('last')
        with self.assertRaises(RuntimeError) as ctx:
            self.execute()
        self.assertIs(ctx.exception, problem)
        self.owner.journal.flush.assert_called_once_with(True)

    def test_constructor(self):
        b = self.owner
        b._results85 = Mock()
        problem = RuntimeError('init')
        with patch.object(self.core.control85, 'Results', side_effect=problem):
            with self.assertRaises(RuntimeError) as ctx:
                self.execute()
        self.assertIs(ctx.exception, problem)
        b._results85.summary.assert_not_called()
        b.kb.release_all.assert_called_once()
        b.journal.flush.assert_called_once_with(True)

    def test_broken_log(self):
        b = self.owner
        b.kb.release_all.side_effect = IOError('private')
        b.log.side_effect = ValueError('log')
        with self.assertRaises(ValueError):
            self.execute()
        b.motion.stop_scanner.assert_called_once()
        b.per.stop_async.assert_called_once()
        b.journal.flush.assert_called_once()
        self.assertEqual(b.log.call_count, 1)

    def test_unconfirmed(self):
        self.retire.return_value = False
        self.owner.journal.flush.return_value = False
        self.assertEqual(self.execute(), 42)
        report = self.owner._shutdown85
        self.assertEqual(report['resources'], 'unconfirmed')
        self.assertEqual(report['storage'], 'unconfirmed')

    def test_internal_failure(self):
        from 配置与维护.运行会话 import Session
        import threading
        j = self.owner.journal = Session.__new__(Session)
        j._flush_lock = threading.Lock()
        j.root, j.b, j.error, j.event = Mock(), self.owner, False, Mock()
        j.root.mkdir.side_effect = PermissionError('private')
        self.assertEqual(self.execute(), 42)
        self.assertTrue(j.error)
        self.assertEqual(self.owner._shutdown85['storage'], 'failed')
        self.assertNotIn('private', str(self.owner.log.call_args_list))

    def test_sticky_error(self):
        self.owner.journal.error = True
        self.assertEqual(self.execute(), 42)
        self.assertEqual(self.owner._shutdown85['storage'], 'unconfirmed')

    def test_interrupt_identity(self):
        for cls in (KeyboardInterrupt, SystemExit, self.core.StopBot):
            problem = cls()
            self.owner._run_session80.side_effect = problem
            self.owner.journal.flush.side_effect = RuntimeError()
            with self.assertRaises(cls) as ctx:
                self.execute()
            self.assertIs(ctx.exception, problem)
