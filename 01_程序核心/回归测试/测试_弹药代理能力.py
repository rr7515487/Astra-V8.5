
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, call, patch

from 战斗与巡逻.弹药补给 import Supply
from 连接与构建.远程连接 import RemoteError


class AmmoAgentCapability(unittest.TestCase):
    def setup_supply(self, advertised):
        link = Mock(info=advertised)
        c = NS(AMMO_START=True, AMMO_MINUTES=30, AMMO_RETRIES=1, AMMO_ALERT=True,
               remote_link=Mock(return_value=link), STOP_EVENT=Mock())
        c.STOP_EVENT.is_set.return_value=False
        b = Mock(motion=Mock(paused=False,_lie_hit=False,lie_active=False,manual_takeover=False),kb=Mock(dry=False))
        st = NS(platform=True,on_ladder=False)
        return Supply(c),b,c,st,link

    @patch('战斗与巡逻.弹药补给.time.monotonic',return_value=100.0)
    def test_incompatible_start_never_sends_input(self,clock):
        s,b,c,st,link=self.setup_supply({})
        for moment in (100,101,110):
            clock.return_value=moment
            self.assertFalse(s.tick(b,c,st))
        self.assertEqual(link.call.call_args_list,[call('ping'),call('ping')])
        b.kb.release_all.assert_not_called()
        self.assertEqual(b.log.call_count,1)

    @patch('战斗与巡逻.弹药补给.run',return_value=0)
    @patch('战斗与巡逻.弹药补给.time.monotonic',return_value=100.0)
    def test_compatible_reconnect_can_continue_without_waiting_interval(self,clock,run):
        s,b,c,st,link=self.setup_supply({'ammo_shop':5})
        s.need=True
        self.assertFalse(s.tick(b,c,st))
        self.assertTrue(s.need)
        link.info={'ammo_shop':6}
        clock.return_value=110
        self.assertTrue(s.tick(b,c,st))
        b.kb.release_all.assert_called_once()
        run.assert_called_once()
        self.assertFalse(s.need)

    @patch('战斗与巡逻.弹药补给.time.monotonic',return_value=100.0)
    def test_connection_failure_defers_without_guessing(self,clock):
        s,b,c,st,link=self.setup_supply({'ammo_shop':6})
        link.call.side_effect=RemoteError('not connected')
        self.assertFalse(s.tick(b,c,st))
        b.kb.release_all.assert_not_called()
        self.assertEqual(s.remote_retry_at,110)
