
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,tempfile
from types import SimpleNamespace as NS
from pathlib import Path
import numpy as np
import 配置与维护.诊断与恢复 as a,连接与构建.增量更新 as d
class Changes(unittest.TestCase):
 def test_loss(self):
    g=a.Diagnostics();l=NS()
    for src in ("","身体","名牌"):g.record(l,dict(source=src,found=bool(src)))
    self.assertEqual(g.totals["最长连续失配"],2)
    self.assertEqual(l._streak,0)
 def test_image(self):
    with tempfile.TemporaryDirectory() as folder:
        im=np.random.default_rng(7).integers(0,256,(50,40,3),dtype=np.uint8)
        mask=np.full(im.shape[:2],255,np.uint8);mask[:5]=0
        a.save_pose(im,123,folder,mask)
        x=next(a.custom(folder,123))[1]
        self.assertTrue(np.array_equal(x[:,:,3],mask))
        with self.assertRaises(ValueError):a.save_pose(im[:,::-1],123,folder,mask)
 def test_route(self):
    m=NS(id=100,platforms=[NS(id=i) for i in [1,3,5]])
    for s,x,y,z in [('100:1,3,5',1,5,[3,5]),('100:1,3,5',3,5,[5]),('101:1,5',1,5,[]),('100:1,3,5',1,3,[]),('100:1,2,5',1,5,[])]:
        self.assertEqual(a.recovery_steps(s,m,x,y),z)
 def test_patch(self):
    with tempfile.TemporaryDirectory() as folder:
        f=Path(folder);o=f/'o';n=f/'n';o.mkdir();n.mkdir()
        (o/d.MAIN).write_bytes(b'1');(n/d.MAIN).write_bytes(b'2')
        (o/'config.json').write_bytes(b'mine')
        (n/'快速上手.txt').write_bytes(b'help')
        p=f/'delta.zip';d.create(o,n,p)
        b=d.install(o,p)
        self.assertEqual((o/d.MAIN).read_bytes(),b'2')
        with self.assertRaises(ValueError):d.install(o,p)
        with self.assertRaises(ValueError):d.safe(o,'../test')
        d.install(o,b,True)
        self.assertEqual((o/d.MAIN).read_bytes(),b'1')
        self.assertFalse((o/'快速上手.txt').exists())
        self.assertEqual((o/'config.json').read_bytes(),b'mine')
