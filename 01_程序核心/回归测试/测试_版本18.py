
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from contextlib import closing
import 数据与分析.国服数据 as cn
class Catalog(unittest.TestCase):
 def test_db(self):
  with closing(cn.connect()) as db:
   self.assertGreaterEqual(db.execute('select count(*) from skills').fetchone()[0],647)
   for row in db.execute('select * from skill_data'):
    self.assertTrue(cn.fields(row)['name'])
   for lv,span in [(1,245),(10,305),(20,380)]:
    x=cn.fields(db.execute('select * from skill_data where id=5001003 and lv=?',(lv,)).fetchone())
    self.assertEqual(x['rx'],span)
    self.assertFalse(set(x)&{'min','cd','wait','key'})
   self.assertEqual(cn.fields(db.execute('select * from skill_data where id=5201001 and lv=20').fetchone())['back'],0)

 def test_physics(self):
  import 地图与寻路.寻路层 as nav
  w,v,g,f=cn.motion()
  self.assertEqual((w,v,g,f),(125,555,2000,670))
  ph=dict(walk=w,v0=v,gravity=g,fall_cap=f)
  for rise in (-800,-160,0,30,76):
   self.assertAlmostEqual(nav.vertical(ph,nav.landing_time(ph,rise),g),-rise)
  self.assertIsNone(nav.landing_time(ph,80))
  self.assertAlmostEqual(nav.vertical(ph,1.1,g)-nav.vertical(ph,1,g),67)

 def test_flower(self):
  import 视觉识别.神圣祈祷识别 as hs
  for i in range(1,31):
   self.assertEqual((*hs.radii(i),hs.duration(i)),cn.flower(i))
  self.assertEqual(cn.flower(1),(200,100,33))
  self.assertEqual(cn.flower(30),(300,200,120))
