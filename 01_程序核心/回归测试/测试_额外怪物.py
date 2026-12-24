
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from unittest.mock import patch
import 战斗与巡逻.核心运行 as bot

class ExtraMobs(unittest.TestCase):
    def test_scope(self):
        m=SimpleNamespace(id=102040001,mobs=[{"id":1120100}])
        extra='{"102040001":["1210103","1210103"]}'
        self.assertEqual(bot.map_monsters(m,extra),{"1120100","1210103"})
        with patch.object(bot,"MOB_ADDITIONS",extra),patch.object(bot,"MOB_SOURCE","auto"):
            self.assertIn("1210103",bot._with_mob_templates(None,m,lambda x: None).loaded)
        m.id=1
        self.assertEqual(bot.map_monsters(m,extra),{"1120100"})
        self.assertEqual(bot.mob_additions("bad"),{})
