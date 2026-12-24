import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import 战斗与巡逻.核心运行 as core


class Publication(unittest.TestCase):
    def setUp(self):
        self.p = p = core.Perception.__new__(core.Perception)
        p._alock = threading.Lock()
        p._frame_ready = threading.Condition(p._alock)
        p._seq, p._seen, p._snap = 0, -1, None
        p._athread, p._astop, p._fps = object(), False, 30
        p.md, p.source_epoch85 = NS(id=7), 2
        p.grabber = Mock(pipeline=None)
        self.stop = threading.Event()
        guard = patch.object(core, 'STOP_EVENT', self.stop)
        guard.start()
        self.addCleanup(guard.stop)

    def capture(self, change=None):
        p = self.p
        p.grabber.frame_time = time.monotonic()
        state = NS(ok=True)
        def compute(frame):
            if change:
                change()
            return state, 'box'
        p._compute = compute
        p._publish = Mock()
        # Bound the loop even when a slow host misses the sleep interval.
        def grab():
            if p.grabber.grab.call_count > 1:
                self.stop.set()
            return 'frame'
        p.grabber.grab.side_effect = grab
        p._capture_frames(NS(sleep=lambda dt: self.stop.set()))
        self.stop.clear()
        return state

    def test_commit(self):
        p = self.p
        events = []
        def notify():
            events.append((p._alock.locked(), p._snap[0], p._snap[2].source_epoch85))
        p._frame_ready.notify_all = notify
        state = self.capture()
        self.assertEqual(events, [(True, 1, 2)])
        self.assertEqual(p.snapshot(), (1, 'frame', state, 'box', state.position_time85))
        self.assertEqual(state.map_id85, 7)
        p._publish.assert_called_once_with('frame', state)
        self.assertIs(p.read(), state)

    def test_change_during_compute(self):
        self.capture(lambda: setattr(self.p, 'source_epoch85', 3))
        self.assertIsNone(self.p.snapshot())
        self.p._publish.assert_not_called()
        self.assertEqual(self.p._seq, 0)

    def test_change_after_commit(self):
        self.capture()
        self.p.md.id += 1
        self.assertIsNone(self.p.snapshot())

    def test_stop_during_compute(self):
        self.capture(lambda: setattr(self.p, '_astop', True))
        self.p._publish.assert_not_called()
        self.assertIsNone(self.p._snap)

    def test_age(self):
        p = self.p
        p._snap = (1, None, NS(), None, 0)
        with patch.object(time, 'monotonic', side_effect=[.8, .80001]):
            self.assertIs(p.snapshot(), p._snap)
            self.assertIsNone(p.snapshot())

    def test_stop_order_retry(self):
        p = self.p
        old = p._athread
        events = []
        p._snap = object()
        p._frame_ready.notify_all = lambda: events.append(('wake', p._snap, p._alock.locked()))
        p.grabber.close.side_effect = lambda: events.append('close')
        def retire(t):
            events.append('join')
            return events.count('join') > 1
        with patch('配置与维护.运行状态.retire', side_effect=retire):
            p.stop_async()
            self.assertIs(p._athread, old)
            p.stop_async()
        self.assertIsNone(p._athread)
        self.assertEqual(events, [('wake', None, True), 'close', 'join'] * 2)

    def test_blocked_capture(self):
        p = self.p
        entered, release = threading.Event(), threading.Event()
        def grab():
            entered.set()
            release.wait(3)
        p.grabber.grab.side_effect = grab
        p.grabber.close.side_effect = release.set
        p._compute = Mock()
        p._athread = t = threading.Thread(target=p._capture_frames, args=(None,), daemon=True)
        t.start()
        try:
            self.assertTrue(entered.wait(2))
            p.stop_async()
            self.assertIsNone(p._athread)
            self.assertFalse(t.is_alive())
            p._compute.assert_not_called()
        finally:
            release.set()
            t.join(2)

    def test_blocked_reader(self):
        p = self.p
        waiting = threading.Event()
        wait = p._frame_ready.wait
        def signal(timeout):
            waiting.set()
            return wait(timeout)
        p._frame_ready.wait = signal
        values = []
        t = threading.Thread(target=lambda: values.append(p.read()), daemon=True)
        t.start()
        try:
            self.assertTrue(waiting.wait(2))
        finally:
            p.stop_async()
            t.join(2)
        self.assertFalse(t.is_alive())
        self.assertIsNone(p.frame)
        self.assertFalse(values[0].ok)

    def test_duplicate(self):
        from 视觉识别 import 观测发布 as pub
        p = self.p
        p._frame_ready.notify_all = Mock()
        for stamp, expected in [(2, True), (2, False), (1, False), (3, True)]:
            self.assertIs(pub.commit(p, None, NS(), None, stamp, (7, 2), self.stop), expected)
        self.assertEqual(p._seq, 2)
        self.assertEqual(p._frame_ready.notify_all.call_count, 2)

    def test_stop_before_wait(self):
        self.p._astop = True
        self.p._frame_ready.wait = Mock()
        self.p.wait_frame(0)
        self.p._frame_ready.wait.assert_not_called()

