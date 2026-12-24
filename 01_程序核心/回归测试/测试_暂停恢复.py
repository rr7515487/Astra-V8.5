
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import 战斗与巡逻.核心运行 as bot


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.raw=Mock(down={"right","up"})
        self.raw.release.side_effect=self.raw.down.discard
        self.per=SimpleNamespace(md=SimpleNamespace(portals=[]),slow=False)
        self.motion=bot.Motion.__new__(bot.Motion)
        self.motion.per=self.per
        self.motion.paused=False
        self.kb=self.motion.kb=bot.PortalGuardKb(self.raw,self.per,print)

    def test_pause(self):
        self.motion.toggle_pause()
        self.assertFalse(self.raw.down)
        self.assertEqual(self.raw.release.call_count,2)
        self.raw.reset_mock()
        for i in range(50):
            self.kb.press("right")
            self.kb.tap("c")
            self.kb.force_up("left")
            self.kb.release("right")
            self.kb.release_all()
            self.kb._send("left",True)
        self.assertEqual(self.raw.mock_calls,[])
        self.motion.toggle_pause()
        self.kb.press("left")
        self.raw.press.assert_called_once_with("left")

    def test_overlap(self):
        self.kb.suspend("manual",True)
        self.motion.toggle_pause()
        self.kb.suspend("manual",False)
        self.kb.tap("c")
        self.raw.tap.assert_not_called()
        self.motion.toggle_pause()
        self.kb.tap("c")
        self.raw.tap.assert_called_once()
        self.raw.release_all.assert_not_called()

    def test_wait_loop(self):
        self.motion.toggle_pause()
        with patch.object(bot,"INTERNAL_HOTKEYS",False),patch.object(bot.time,"sleep",side_effect=[None]*20+[bot.StopBot()]):
            with self.assertRaises(bot.StopBot):
                self.motion.read()
        self.raw.release_all.assert_not_called()
        self.assertEqual(self.raw.release.call_count,2)

class LocalTakeoverTests(unittest.TestCase):
    def test_manual(self):
        raw=bot.Keyboard(dry_run=True)
        raw.dry=False
        raw.local_owner_only=True
        raw._send=Mock(return_value=1)
        raw.hotkey=lambda vk:vk==37
        per=SimpleNamespace(md=SimpleNamespace(portals=[]))
        kb=bot.PortalGuardKb(raw,per,lambda _:None)
        m=kb._local_motion=SimpleNamespace(paused=False,_game_focused=lambda:True)
        raw.down.add("left")
        self.assertFalse(kb.check_takeover())
        raw.down={"right"}
        kb.press("x")
        self.assertTrue(m.paused)
        kb.release_all()
        kb.tap("x")
        raw.force_up("left")
        raw.release_all()
        raw._send.assert_called_once_with("right",True)

    def test_auto_resume_and_explicit_pause(self):
        raw=bot.Keyboard(dry_run=True)
        raw.dry=False
        raw._send=Mock(return_value=1)
        keys={37}
        raw.hotkey=lambda vk:vk in keys
        kb=bot.PortalGuardKb(raw,SimpleNamespace(md=SimpleNamespace(portals=[])),lambda _:None)
        m=kb._local_motion=bot.Motion.__new__(bot.Motion)
        m.kb=kb
        m.paused=False
        m._game_focused=lambda:True
        with patch.object(bot.time,'monotonic') as clock,patch.object(bot,'STOP_EVENT') as stop:
            stop.is_set.return_value=False
            self.assertTrue(kb.check_takeover())
            keys.clear()
            clock.return_value=1
            kb.poll_takeover()
            keys.add(38)
            kb.poll_takeover()
            keys.clear()
            clock.return_value=3
            kb.poll_takeover()
            clock.return_value=5.99
            kb.poll_takeover()
            self.assertTrue(m.paused)
            clock.return_value=6
            kb.poll_takeover()
            self.assertFalse(m.paused)
            keys.add(39)
            kb.check_takeover()
            m.toggle_pause()
            keys.clear()
            kb.poll_takeover()
            clock.return_value=20
            kb.poll_takeover()
            self.assertTrue(m.paused)
            m.toggle_pause()
            self.assertFalse(m.paused)
