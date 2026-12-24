
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
import cv2,numpy as np
import 战斗与巡逻.核心运行 as bot,视觉识别.本地怪物 as local_mobs,数据与分析.怪物性能 as monster_perf
from 视觉识别.怪物跟踪 import MobTracker

class Multi(unittest.TestCase):
 def scene(self,mid,cover=0):
    entry=json.loads(Path('mobs/client/index.json').read_bytes())[mid]
    img=next(local_mobs.read_frames(Path('mobs'),mid,entry))
    f=np.full((300,480,3),90,np.uint8)
    alpha=img[:,:,3:]/255
    f[120:120+len(img),150:150+img.shape[1]]=img[:,:,:3]*alpha+90*(1-alpha)
    f=cv2.imdecode(cv2.imencode('.jpg',f,[1,95])[1],1)
    f[120:120+int(cover*len(img)),150:150+img.shape[1]]=45
    return f
 def test_occlusion(self):
    for mid in ['5150001','6230602']:
        d=local_mobs.LocalMobs([mid])
        f=self.scene(mid,.45)
        self.assertFalse(d.detect(f))
        self.assertEqual([(h.x,h.y) for h in d.detect(f)],[(150,120)])
        self.assertEqual(d.partial_count,1)
        self.assertFalse(d.detect(np.zeros_like(f)))
        self.assertFalse(d.detect(f))
 def test_link(self):
    self.assertTrue(local_mobs.LocalMobs(['6130103']).detect(self.scene('6130103')))
 def test_auto(self):
    mid='100100'
    f=self.scene(mid)
    y=NS(mob_id_class={mid:0},detect=Mock(return_value=[]))
    with patch.object(bot,'MOB_SOURCE','auto'):
        d=bot._with_mob_templates(y,NS(mobs=[{'id':mid}]),lambda x:None)
    self.addCleanup(d._worker.shutdown)
    hits=d.detect(f)
    self.assertEqual(len(hits),1)
    self.assertEqual(d._cv_stats[1],1)
    y.detect.return_value=hits.copy()
    d._next_probe=0
    self.assertEqual(len(d.detect(f)),1)
    self.assertEqual(d._cv_stats[1],0)
    d._next_probe=float("inf")
    y.detect.return_value=[]
    self.assertEqual(len(d.detect(f)),1)
 def test_memory(self):
    m=MobTracker()
    obs=[(50,50,64,64,.8,'mob')]
    m.update(obs,1);m.update(obs,1.05)
    for t in (1.10,1.15,1.20,1.29):m.update([],t)
    self.assertFalse(m.fresh(1.29))
    self.assertEqual(m.update(obs,1.30)[0].tid,1)
 def test_stat(self):
    s=monster_perf.Metrics()
    s.record('101','auto',5,1,1,1,1,3)
    s.record('202','cv',9,0)
    self.assertEqual(s.maps['101','auto'][0]['extra'],1)
    self.assertIn('202 cv',s.report())
 def test_exclusions(self):
    d=local_mobs.LocalMobs(['6230602'])
    f=self.scene('6230602',.45)
    for _ in range(3):self.assertFalse(d.detect(f,[(120,90,300,260)]))

 def test_quiet(self):
    y=NS(mob_id_class={'100100':0},detect=Mock(return_value=[]))
    with patch.object(bot,'MOB_SOURCE','auto'):
        d=bot._with_mob_templates(y,NS(mobs=[{'id':'100100'}]),lambda x:None)
    self.addCleanup(d._worker.shutdown)
    for _ in range(6):
        d._next_probe=0
        d.detect(np.zeros((150,240,3),np.uint8))
    self.assertAlmostEqual(d._next_probe-d._last_probe,.45)
    d._next_probe=0
    self.assertTrue(d.detect(self.scene('100100')))
    self.assertEqual(d._quiet_probes,0)
 def test_summoned(self):
    with patch.object(bot,'MOB_SOURCE','cv'):
        d=bot._with_mob_templates(None,NS(mobs=[{'id':'7130102'}]),lambda x:None)
    self.assertIn('6130103',d.loaded)
