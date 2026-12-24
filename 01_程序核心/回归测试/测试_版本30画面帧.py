
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import threading, unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import numpy as np
import 视觉识别.画面帧 as f, 战斗与巡逻.核心运行 as bot, 数据与分析.怪物性能 as monster_perf
from 视觉识别.模型检测 import YoloDetector

def pose(x,tag=None):
    return dict(found=True,center=(x,40),feet=(x,53),source="nametag",tag_box=tag)

def hit(id,x,score=.8):
    return NS(mob_id=id,x=x,y=15,w=40,h=40,score=score,center=(x+20,35))

class V30Frames(unittest.TestCase):
    def setUp(self):
        self.a=np.zeros((120,190,3),np.uint8)
        self.b=self.a.copy()
    def test_only_same_frame_and_bounded_age(self):
        p=pose(70)
        self.assertIs(f.same_frame((1,self.a,p),self.a,1.1,.2),p)
        for fr,now in ((self.b,1.1),(self.a,.99),(self.a,1.25)):
            self.assertIsNone(f.same_frame((1,self.a,p),fr,now,.2))
        self.assertIsNone(f.direct_pose(dict(p,feet=("?",3)),self.a))
        self.assertIsNone(f.direct_pose(dict(p,predicted=True),self.a))
    def test_bridge_requires_current_matching_texture(self):
        rng=np.random.default_rng(212)
        tex=rng.integers(0,255,(14,23,3),dtype=np.uint8)
        self.a[30:44,50:73]=tex
        self.b[31:45,62:85]=tex
        cache=(1,self.a,pose(61,(50,30,23,14)))
        self.assertIsNone(f.verify_cached_template(cache,np.zeros_like(self.a),1.1,NS()))
        self.assertIsNone(f.verify_cached_template(cache,self.b,1.33,NS()))
        p=f.verify_cached_template(cache,self.b,1.1,NS())
        self.assertEqual((p["source"],p["feet"]),("cv_bridge",(73,54)))
    def test_yolo_cannot_be_attached_to_new_frame(self):
        d=NS(last_player_frame=self.a)
        with patch.multiple(bot,MOB_BACKEND="yolo",PLAYER_BY_YOLO=True,FACING_FUSE=False):
            with patch.object(bot,"yolo_player_view",return_value=pose(70)) as get:
                self.assertFalse(bot.choose_player(d,None,self.b)["found"])
                get.assert_not_called()
                self.assertTrue(bot.choose_player(d,None,self.a)["found"])
    def test_ladder_rejects_old_motion_frame(self):
        m=NS(per=NS(frame=self.b,precision_active=False,frame_captured_at=1),
             _direct_player_frame=(1,self.a,pose(70)))
        with patch("战斗与巡逻.核心运行.time.monotonic",return_value=1.05):
            self.assertIsNone(bot.Motion._ladder_player(m,self.b))
            m._direct_player_frame=(1,self.b,pose(70))
            self.assertEqual(bot.Motion._ladder_player(m,self.b)["feet"],(70,53))
    def test_conflicting_locations_do_not_win_by_score(self):
        self.assertEqual(f.compare_anchors(pose(55),pose(110,(99,30,23,14)),self.a),(None,True))
        self.assertFalse(f.compare_anchors(pose(60),pose(70,(59,30,23,14)),self.a)[1])
    def test_disjoint_player_candidates_vs_near_duplicates(self):
        d=NS(names={0:"player"},kind={0:"player"},detect_all=Mock())
        d.detect_all.return_value=[(30,30,20,35,.90,0),(100,30,20,35,.85,0)]
        YoloDetector.detect(d,self.a)
        self.assertIsNone(d.last_player)
        self.assertIs(d.last_player_frame,self.a)
        d.detect_all.return_value=[(30,30,20,35,.90,0),(32,30,20,35,.85,0)]
        YoloDetector.detect(d,self.b)
        self.assertEqual(d.last_player[:4],(30,30,20,35))
    def test_cv_different_partial_overlap_kept_and_exact_removed(self):
        orig=hit("a",50)
        cv=[hit("b",62),hit("a",51),hit("fallback-label",50,.4)]
        self.assertEqual([(h.mob_id,h.x) for h in monster_perf.merge_hits([orig],cv)],[("a",50),("b",62)])
    def test_remote_invalid_full_frame_clears_its_early_crop(self):
        import 连接与构建.远程连接 as remote
        observed=[]
        def frame(req,pipeline,early):
            early([1,2,8,8],b'crop')
            return {},b'not-an-image'
        handlers=NS(frame=frame,log=Mock(),rtt_ms=0)
        g=remote.RemoteGrabber(handlers,'mock')
        g.early=lambda *args:observed.append(args)
        self.assertIsNone(g.grab())
        self.assertEqual(observed,[([1,2,8,8],b'crop'),(None,None)])
        self.assertIsNone(g.frame_time)
    def test_preview_rejects_inflight_map_or_model_change(self):
        from 主窗口与设置.画面预览 import ViewMixin
        v=ViewMixin()
        v.bot_obj=None
        v.mob_busy=False
        v.mob_lock=threading.Lock()
        v.mob_hits=["previous"]
        v.md=object()
        v.log=Mock()
        with patch("主窗口与设置.画面预览.threading.Thread") as thread:
            v._update_mobs(self.a)
            worker=thread.call_args.kwargs["target"]
        def detect(*args,**kwargs):
            bot.YOLO_MODEL="different-model.onnx"
            return [hit("old-map",20)]
        with patch.object(bot,"YOLO_MODEL","initial.onnx"),patch.object(bot,"make_mob_detector",return_value=NS(detect=detect)):
            # Simulate generation changing during an already queued inference.
            v._mob_input_signature=None
            with patch("主窗口与设置.画面预览.threading.Thread") as thread:
                v.mob_busy=False
                v._update_mobs(self.a)
                worker2=thread.call_args.kwargs["target"]
            worker2()
        self.assertEqual(v.mob_hits,["previous"])
        self.assertFalse(v.mob_busy)
