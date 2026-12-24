
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import math
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import numpy as np

class ClockTests(unittest.TestCase):
    def test_guard(self):
        import 视觉识别.目标身份 as identity71
        frame=np.zeros((120,180,3),np.uint8)
        subject=identity71.Identity()
        subject.resolve=Mock(return_value={'found':True})
        md=NS(id=7)
        st=NS(ok=True,pid=1,x=100,y=15,scroll_trusted=True,on_ladder=False,
              position_time85=2.,map_id85=7,source_epoch85=4)
        def check(t):
            return subject.verified(frame,None,None,st,md,t,{},False,NS(),0)['found']
        self.assertTrue(check(2))
        self.assertFalse(check(2))
        self.assertFalse(check(2.1))
        st.position_time85=1.9
        self.assertFalse(check(1.9))
        st.position_time85=2.2
        st.map_id85=8
        self.assertFalse(check(2.2))
        st.map_id85=7
        self.assertTrue(check(2.2))
        st.source_epoch85=5
        self.assertTrue(check(2.2))
        st.x=math.nan
        st.position_time85=2.3
        self.assertFalse(check(2.3))
        self.assertEqual(subject.resolve.call_count,3)

PH=dict(walk=166.25,v0=682.65,gravity=2000.,fall_cap=670.,height=116.502756,reach=113.49056,air=.68265,edge_margin=38)
class PhysicsTests(unittest.TestCase):
    def test_slope(self):
        import 地图与寻路.绳梯物理 as rp
        from 地图与寻路.地图数据 import MapData
        md=MapData('地图库/100040101.json')
        p,l=md.platforms[2],md.ladders[4]
        self.assertEqual(rp.windows(PH,p,l,1),(rp.Window(1,101,121),))
        self.assertEqual(rp.windows(PH,p,l,-1),())
        self.assertIsNone(rp.on_level(PH,1000,l,70,2000))
        self.assertFalse(rp.upright(PH,380,l))
    def test_short_rope_split(self):
        import 地图与寻路.绳梯物理 as rp
        from 地图与寻路.地图数据 import Ladder,Platform
        l=Ladder(1,0,-85,-45,False)
        p=Platform(1,-220,100,0)
        ph=dict(PH,walk=250)
        choices=rp.windows(ph,p,l,1)
        self.assertEqual(len(choices),2)
        for w in choices:
            self.assertTrue(all(rp.intersects(l,rp.crossing(ph,0,d)) for d in range(w.lo,w.hi+1)))
        self.assertFalse(rp.windows(ph,p,l,1,walls=[(-7,-230,40)]))
        self.assertTrue(rp.windows(ph,p,l,-1))
    def test_inverted_solutions(self):
        import 地图与寻路.绳梯物理 as rp
        for rise in (-1500,-50,0,45,115):
            t=rp.landing_time(PH,rise)
            self.assertAlmostEqual(rp.vertical(PH,t,2000),-rise)

class GraphTests(unittest.TestCase):
    def test_targets(self):
        from 地图与寻路.地图数据 import MapData
        import 地图与寻路.寻路层 as nav,地图与寻路.绳梯物理 as rp
        for key,p,l in [('100040101',3,5),('101030404',4,3),('101030112',1,1),('200010300',1,1)]:
            path=('地图数据/' if key=='101030112' else '地图库/')+key+'.json'
            g=nav.NavGraph(MapData(path),PH)
            if key=='100040101':
                # P5 intercepts the descending arc. Prefer the existing direct jump.
                self.assertFalse(any(e.to==('L',l) for e in g.edges['P',p]))
                self.assertEqual(g.path(('P',3),5,30)[0].kind,'jump_up')
                continue
            e=next(e for e in g.edges['P',p] if e.to==('L',l))
            if key=='200010300':
                self.assertTrue(e.extra['upright85'])
            else:
                for o in e.extra['launches85']:
                    self.assertTrue(rp.intersects(g.lad[l],o.at_rope))
                    self.assertTrue(g.plat[p].x_min<=o.x<=g.plat[p].x_max)
    def test_impossible(self):
        import 地图与寻路.寻路层 as nav
        from 地图与寻路.地图数据 import MapData
        g=nav.NavGraph(MapData('地图库/100000004.json'),PH)
        self.assertFalse(any(e.to==('L',5) for e in g.edges['P',2]))

class RouteContractTests(unittest.TestCase):
    def graph(self,key='101030404'):
        from 地图与寻路.地图数据 import MapData
        import 地图与寻路.寻路层 as nav
        return nav.NavGraph(MapData('地图库/'+key+'.json'),PH)

    def test_preview_follows_valid_launch(self):
        import 地图与寻路.绳梯物理 as rp,地图与寻路.路线预览 as route_preview,copy
        g=self.graph()
        e=next(e for e in g.edges['P',4] if e.to==('L',3))
        p=g.plat[4]
        start=(p.x_min,p.surface_y_at(p.x_min))
        launch=rp.select(e.extra['launches85'],start[0])
        self.assertIsNotNone(launch)
        points=g.preview([e],*start)
        kind,a,b=copy.deepcopy(route_preview.geometry(g,[e],start))[-1]
        self.assertEqual(kind,'跳跃')
        self.assertEqual(a,(launch.x,launch.ground))
        self.assertEqual(tuple(route_preview.pixels(kind,a,b,lambda x,y:(x,y))),points[-17:])
        self.assertAlmostEqual(kind.seconds,launch.distance/PH['walk'])

    def test_relay_when_unreachable(self):
        g=self.graph('211042200')
        path=g.path(('P',11),19)
        self.assertEqual([e.to for e in path],[('L',i) for i in (5,6,7,8)]+[('P',19)])
        self.assertFalse(any(e.to==('L',8) for e in g.edges['P',11]))
        self.assertTrue(all(e.extra['relay85'] for e in path[1:4]))

    def test_stacked_targets(self):
        import 地图与寻路.绳梯物理 as rp
        a,b=NS(x=100,id=1),NS(x=100,id=2)
        self.assertIsNone(rp.by_x([a,b],100))
        self.assertIs(rp.by_x([a],100),a)

    def test_run(self):
        import 战斗与巡逻.核心运行 as bot,time
        g=self.graph()
        p=g.plat[4]
        l=g.lad[3]
        e=next(e for e in g.edges['P',4] if e.to==('L',3))
        o=e.extra['launches85'][0]
        for dist,age,expected in [(o.distance,0,True),(o.distance,1,False),(o.window.lo-1,0,False)]:
            m=object.__new__(bot.Motion)
            m.per=NS(md=g.md,precision_active=False)
            m.log=m.walk_to_x=Mock()
            m.kb=Mock()
            m._walk60=lambda:PH['walk']
            m._route_lag=lambda:0
            m.ladder_corr=lambda id:0
            m.edge_gap=lambda *a:None
            m._air_grab=Mock(return_value=True)
            x=l.x-o.window.side*dist
            m.read=lambda:NS(x=x,y=p.y,ok=True,platform=p,pid=4,on_ladder=False,position_time85=time.monotonic()-age)
            with patch.object(bot,'physics',return_value=dict(PH)):
                self.assertEqual(m._jump_to_ladder_run(e.dir,l.x,ladder=l),expected)
            self.assertEqual(m.kb.tap.called,expected)
            if expected:self.assertEqual(m._air_grab.call_args.kwargs['ladder_id'],l.id)

class DiagnosticsTests(unittest.TestCase):
    def test_reasons(self):
        import 地图与寻路.绳梯物理 as rp
        a=rp.Attempt(40,80,81,90,166)
        self.assertEqual(a.reason(),'起跳过早')
        a.distance=38
        self.assertEqual(a.reason(),'起跳过晚')
        a.distance=50
        self.assertEqual(a.reason(),'窗内未确认抓绳')
        a.measured_speed=68
        self.assertEqual(a.reason(),'助跑速度不足')
        self.assertEqual(a.reason(hit=True),'受击干扰')
        self.assertEqual(a.reason(wrong=True),'抓到其他绳梯')
        self.assertEqual(a.reason(stale=True,hit=True),'定位过期或不可信')
        self.assertEqual(a.reason(interrupted=True),'操作中断')
    def test_speed(self):
        import 地图与寻路.绳梯物理 as rp
        a=NS(position_time85=2.,x=10,pid=2)
        b=NS(position_time85=2.2,x=40,pid=2)
        self.assertAlmostEqual(rp.observed_speed(a,b,1),150)
        b.pid=3
        self.assertIsNone(rp.observed_speed(a,b,1))
        b.pid=2
        b.source_epoch85=2
        self.assertIsNone(rp.observed_speed(a,b,1))

class CameraTests(unittest.TestCase):
    def scene(self):
        import 视觉识别.目标身份 as identity71,cv2
        old=np.random.default_rng(21).integers(0,256,(540,960),dtype=np.uint8)
        frame=cv2.cvtColor(np.roll(old,64,axis=1),cv2.COLOR_GRAY2BGR)
        md=NS(world_w=2600,world_h=1200,center_x=1000,center_y=600)
        loc=NS(tag=NS(gray=old[256:316,440:520]),_from_tag=lambda x,y,w,h:((x+w//2,y-6),(x+w//2,y-36),(x,y,w,h)))
        st=NS(ok=True,pid=5,x=0,y=0,scroll_trusted=True,on_ladder=False)
        who=identity71.Identity()
        key=(id(md),id(loc),frame.shape,st.pid,False)
        who.anchor85=(key,(1.,(-480,-250),(480,250),old))
        return who,frame,loc,st,md

    def test_moving_camera(self):
        who,f,loc,st,md=self.scene()
        anchor=who.anchor85
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.1))  # implausibly fast
        self.assertIsNone(who._fresh_tag85(f,loc,st,md,1.16))
        self.assertEqual(who._camera_tag85(f,loc,st,md,1.16)['feet'],(544,250))
        self.assertIs(who.anchor85,anchor)
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.6))
        st.pid=6
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.2))

    def test_projection_is_not_confirmation(self):
        who,f,loc,st,md=self.scene()
        f[256:292,523:565]=0
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.16))
        self.assertEqual(who.camera_hint85,(544,250))
        self.assertIsNone(who.last)

    def test_duplicates_rejected(self):
        who,f,loc,st,md=self.scene()
        f[256:292,370:412]=f[256:292,523:565]
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.16))
        st.on_ladder=True
        self.assertIsNone(who._camera_tag85(f,loc,st,md,1.1))

class FinalGuardTests(unittest.TestCase):
    def test_cache_epoch(self):
        import 战斗与巡逻.核心运行 as bot,time
        m=object.__new__(bot.Motion)
        f=object()
        t=time.monotonic()
        st=NS(position_time85=t,map_id85=3,source_epoch85=1)
        m.per=NS(last_state=st,frame=f,frame_captured_at=t,md=NS(id=3),source_epoch85=1)
        m._mob_detector=lambda:object()
        m._scan_frame=f
        m._scan_cache=[(4,5)]
        m._scan_stamp85=(t,3,1)
        self.assertEqual(m.scan_mobs(),[(4,5)])
        m.per.source_epoch85=2
        self.assertEqual(m.scan_mobs(),[])
        m.per.source_epoch85=1
        st.position_time85=t-.1
        self.assertEqual(m.scan_mobs(),[])

    def test_exact_apex(self):
        import 地图与寻路.绳梯物理 as rp
        ph=dict(PH,v0=555,walk=125)
        self.assertTrue(rp.upright(ph,77,NS(y1=-100,y2=0)))
        self.assertFalse(rp.upright(ph,78,NS(y1=-100,y2=0)))
    def test_relay_render(self):
        import 地图与寻路.寻路层 as nav,地图与寻路.路线预览 as route_preview
        from 地图与寻路.地图数据 import MapData
        g=nav.NavGraph(MapData("地图库/211042200.json"),PH)
        e=next(e for e in g.edges['L',5] if e.to==('L',6))
        pos=(g.lad[5].x,e.y+8)
        points=g.preview([e],*pos)
        k,a,b=route_preview.geometry(g,[e],pos)[-1]
        self.assertEqual(tuple(route_preview.pixels(k,a,b,lambda x,y:(x,y))),points[-17:])

    def test_guard_on_wrong_source(self):
        import 战斗与巡逻.核心运行 as bot,time
        m=object.__new__(bot.Motion)
        m.per=NS(md=NS(id=7),source_epoch85=4)
        m.log=Mock()
        st=NS(ok=True,position_time85=time.monotonic(),pid=7,on_ladder=False,source_epoch85=3,map_id85=7)
        launch=NS(window=NS(lo=40,hi=75))
        self.assertFalse(m._rope_ready85(st,launch,70,7))
        st.source_epoch85=4
        self.assertTrue(m._rope_ready85(st,launch,70,7))
        self.assertFalse(m._rope_ready85(st,launch,77,7))

    def test_jump_quest(self):
        import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,地图与寻路.绳梯物理 as rp
        from 地图与寻路.地图数据 import MapData
        md=MapData('地图库/280020000.json')
        ph=bot.physics(md,preview=(133,123),preview_bonus=0)
        self.assertAlmostEqual(ph['height'],77.00625)
        g=nav.NavGraph(md,ph)
        l=g.lad[9]
        self.assertFalse(rp.upright(ph,g.plat[1].surface_y_at(l.x),l))
        self.assertFalse(any(e.to==('L',9) for e in g.edges['P',1]))
