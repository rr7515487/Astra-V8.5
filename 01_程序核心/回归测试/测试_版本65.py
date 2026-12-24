
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
class Tests(unittest.TestCase):
    def test_detour(self):
        from 战斗与巡逻.智能巡逻 import detour65
        h=N(count=1,pack=1,seen=1)
        o=N(count=3,pack=2,seen=1)
        self.assertFalse(detour65(h,o,2))
        o.pack=3
        self.assertTrue(detour65(h,o,2))
        self.assertFalse(detour65(h,o,3))
        h.count=0
        o.pack=1
        self.assertFalse(detour65(h,o,2))

    def test_follow(self):
        from 战斗与巡逻.战斗逻辑 import followup65
        self.assertEqual(followup65(1,1,2,1),.12)
        self.assertLess(followup65(1,1,1.1,1),followup65(4,1,1.1,1))

    def test_group(self):
        from 战斗与巡逻.巡逻定位 import choose
        x,c=choose(0,(-300,300),[(120,0,True,1,[-80,140,160,180])])
        self.assertEqual(c,3)
        self.assertTrue(72<=x<=140)

    def test_drop(self):
        import 地图与寻路.平台分析 as p
        md=N(roles63={1:('主平台',0),7:('辅助',80)})
        s=N(pid=7,x_raw=54,ok=True,on_ladder=False,scroll_trusted=True)
        self.assertEqual(p.drop65(md,s,1,0,110,lambda x:True),54)
        self.assertIsNone(p.drop65(md,s,1,0,110,lambda x:False))
        self.assertIsNone(p.drop65(md,s,1,50,110,lambda x:True))

    def test_clock(self):
        import 战斗与巡逻.增益计时 as b,numpy as np,time
        a=np.zeros((29,29,3),np.uint8)
        a[22:28,4]=255
        a[27,2:7]=255
        self.assertTrue(b.white_minute65(a,(0,0,29,29)))
        a[:,:,0]=0
        self.assertFalse(b.white_minute65(a,(0,0,29,29)))
        c=b.Clock()
        c.stamp=time.monotonic()
        s=N(flower=True,flower_seen=True,flower_left=lambda:0,_clock60=c)
        self.assertIn('已生效',b.status(s,time.time())[0])

    def test_name(self):
        import numpy as np,视觉识别.人物定位 as p
        tag=np.random.default_rng(2).integers(0,255,(60,75),dtype=np.uint8)
        a=np.zeros((200,400),np.uint8)
        a[40:100,100:175]=tag
        self.assertEqual(p.name_pair65(a,tag)[1],(100,40))
        a[40:100,200:275]=tag
        self.assertIsNone(p.name_pair65(a,tag))
        a[40:100,200:275]=0
        a[61:80]=0
        self.assertIsNone(p.name_pair65(a,tag))

    def test_movie(self):
        from 数据与分析.录像分析 import summarize
        r=[(i,100+i//2,(15,108)) for i in range(20)]
        r[10:12]=[(10,22,None),(11,22,None)]
        d=summarize(r,20)
        self.assertEqual(d['xp'],9)
        self.assertEqual(d['discarded'],1)
        self.assertIsNone(summarize(r[::-1],20)['xp'])
        self.assertIsNone(summarize([],0)['xp'])
    def test_movie_panel(self):
        import 数据与分析.录像分析 as movie65,tkinter as tk
        root=tk.Tk()
        root.withdraw()
        try:
            w=movie65.panel(root)
            w.withdraw()
            root.update_idletasks()
            self.assertTrue(w.winfo_exists())
        finally:root.destroy()
    def test_wait_target(self):
        import 战斗与巡逻.核心运行 as bot
        b=object.__new__(bot.Bot)
        skills=[dict(key='x',type='aoe',rx=120,up=45,down=25,back=0,face=True,min=1,cd=0,wait=0)]
        self.assertFalse(b.wait_target65([],skills))
        self.assertEqual(b.wait_target65([(1,50,0),(2,80,0)],skills)[0],'x')
