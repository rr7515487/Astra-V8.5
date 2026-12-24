
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,threading
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,连接与构建.游戏机代理 as agent,连接与构建.远程连接 as remote
class Dual(unittest.TestCase):
 def setUp(self):
    a=self.a=agent.Agent.__new__(agent.Agent)
    a.kb=bot.Keyboard(True);a.kb.dry=False;a.kb._send=Mock(return_value=1)
    self.keys=set()
    a.kb.hotkey=lambda vk:vk in self.keys
    a._active_grabber=Mock();a._active_grabber.resolve.return_value=11
    a.is_focused=lambda keyword:True
    a.stats=dict(keys=0)
    l=self.l=remote.RemoteLink.__new__(remote.RemoteLink)
    l.lock=threading.Lock();l._alive=True;l._id=0;l.info={'takeover':1}
    l.connect=Mock(side_effect=AssertionError('offline'));l.rtt_ms=0;l.sock=Mock();l._manual_seen=0
    self.raw=remote.RemoteKeyboard(l)
    self.raw.hotkey=Mock(side_effect=AssertionError('controller input'))
    g=self.g=bot.PortalGuardKb(self.raw,NS(md=NS(portals=[])),lambda _:None)
    m=self.m=g._local_motion=bot.Motion.__new__(bot.Motion)
    m.kb=g;m.paused=False;m._game_focused=lambda:l.focused("game")
    self.fg=Mock(return_value=11)
    for ctx in [patch.object(agent,'ctypes',NS(c_void_p=int,windll=NS(user32=NS(GetForegroundWindow=self.fg)))),
        patch.object(remote,'send_msg',lambda s,h:setattr(self,'req',h)),
        patch.object(remote,'recv_msg',lambda s:a.handle(self.req,b''))]:
        ctx.start();self.addCleanup(ctx.stop)
 def test_retake(self):
    self.g.press('right');self.keys.add(39)
    self.l.focused('game');self.assertFalse(self.g.check_takeover())
    self.keys.add(37);self.l.focused('game')
    self.assertTrue(self.g.check_takeover());self.assertTrue(self.m.paused)
    self.assertFalse(self.a.kb.down);self.assertFalse(self.raw.down)
    self.g.press('a');self.assertEqual(self.a.kb._send.call_count,2)
    with patch.object(bot.time,'monotonic') as clock,patch.object(bot,'STOP_EVENT',threading.Event()):
        self.keys.clear();clock.return_value=0;self.g.poll_takeover()
        self.keys.add(38);clock.return_value=2;self.g.poll_takeover()
        self.keys.clear();clock.return_value=3;self.g.poll_takeover()
        clock.return_value=5.99;self.g.poll_takeover();self.assertTrue(self.m.paused)
        clock.return_value=6;self.g.poll_takeover();self.assertFalse(self.m.paused)
 def test_block_and_pause(self):
    self.keys.add(37);self.g.tap('a')
    self.a.kb._send.assert_not_called();self.assertTrue(self.m.paused)
    self.m.toggle_pause();self.keys.clear();self.g.poll_takeover()
    self.assertTrue(self.m.paused);self.assertFalse(self.m.manual_takeover)
 def test_no_foreground(self):
    self.fg.return_value=12;self.keys.add(37);self.l.focused('game')
    self.assertFalse(self.g.check_takeover())
 def test_legacy(self):
    self.l.info={};self.keys.add(38);self.l.focused('game')
    self.assertNotIn('takeover',self.req);self.assertFalse(self.g.check_takeover())

 def test_grab_during_attack(self):
    import numpy as np,time
    self.a.grabber=Mock(return_value=self.a._active_grabber)
    self.a._active_grabber.grab.return_value=np.zeros((32,48,3),np.uint8)
    self.a._active_grabber.used="offline"
    self.a.stats["frames"]=0
    self.a._fps_t=time.time();self.a._fps_n=0
    self.g.press("a")
    self.keys.add(40)
    h,payload=self.l.call("grab",keyword="offline")
    self.assertTrue(payload);self.assertIs(h["manual"],True)
    self.assertFalse(self.a.kb.down)
    self.keys.clear()
    self.l.focused("game")
    self.assertTrue(self.g.check_takeover())
    self.assertFalse(self.raw.down)
    self.a.kb._send.assert_called_with("a",True)
 def test_background_resets_timer(self):
    self.keys.add(38);self.l.focused("game");self.g.check_takeover()
    self.keys.clear()
    with patch.object(bot.time,"monotonic") as clock,patch.object(bot,"STOP_EVENT",threading.Event()):
        clock.return_value=1;self.g.poll_takeover()
        self.m._game_focused=lambda:False
        clock.return_value=5;self.g.poll_takeover()
        self.m._game_focused=lambda:True
        clock.return_value=6;self.g.poll_takeover()
        self.assertTrue(self.m.paused)
        clock.return_value=9;self.g.poll_takeover()
        self.assertFalse(self.m.paused)
