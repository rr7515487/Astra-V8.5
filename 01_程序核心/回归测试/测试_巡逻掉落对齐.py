
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import 战斗与巡逻.核心运行 as bot

class DropAlignment(unittest.TestCase):
    def test_first_miss_and_retry(self):
        with patch.multiple(bot, MODE='platform', PATROL_STYLE='full', LIE_WATCH=False), patch.object(bot,'LadderFinder'):
            m=bot.Motion(Mock(), NS(md=NS(id='102040001')), Mock())
            self.assertIsNone(m._drop_try)
            e=NS(kind='down_jump', frm=('P',5), to=('P',4), x=-1055, extra=dict(lo=-1059,hi=-1059))
            s=NS(pid=5, ok=True, on_ladder=False, x=-1057, x_raw=-1049)
            m.walk_to_x=Mock()
            m.down_jump=Mock()
            m.read=lambda:s
            g=NS(can_drop_at=lambda e,x:True)
            for x in [-1049,-1059,-1049]:
                s.x_raw=x
                m.run_edge(g,e,s)
                self.assertEqual(m._drop_try,(e.frm,e.to,x) if x==-1059 else None)
            m.down_jump.assert_called_once()
