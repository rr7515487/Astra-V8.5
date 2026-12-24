
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch
from 战斗与巡逻.弹药补给 import run,shortage

class TestSupply(unittest.TestCase):
    def simulate(self,states):
        self.keys=[]
        it=iter(states)
        with patch('战斗与巡逻.弹药补给.time.sleep'):
            return run(lambda:dict.fromkeys(next(it,'').split(),(2,3)),
                       lambda k,p:self.keys.append(k),2)
    def test_flow(self):
        self.assertEqual(self.simulate(['expand','member','open','tab','exit up','exit down','exit charge','confirm','exit down','exit charge','confirm','exit','member']),2)
        self.assertEqual(self.keys.count('confirm'),2)
    def test_unexpected(self):
        with self.assertRaises(RuntimeError):self.simulate(['member','open','tab','exit charge','exit'])
        self.assertNotIn('confirm',self.keys)
    def test_stuck(self):
        with self.assertRaises(RuntimeError):self.simulate(['member','open','tab','exit charge','confirm']+['exit charge']*3)
        self.assertEqual(self.keys.count('confirm'),1)
    def test_text(self):
        self.assertTrue(shortage('飞镖不足'))
        self.assertFalse(shortage('获得子弹'))

    def test_text_no_success_retrigger(self):
        for noun in ("飞镖", "子弹"):
            self.assertTrue(shortage(noun+"不足"))
            self.assertFalse(shortage(noun+"已补充完毕"))
            self.assertFalse(shortage(noun+"充值成功"))
            self.assertFalse(shortage(noun+"无需补充"))

    def test_member_panel_fail_closed(self):
        with self.assertRaisesRegex(RuntimeError,"检查会员面板"):
            self.simulate(["member","","",""])
        self.assertEqual(self.keys,["member"])

    def test_recheck_reasons_and_boundary(self):
        import 战斗与巡逻.弹药商店 as shop
        state={"member":(130,90)}
        self.assertEqual(shop._checked_point(state,"member",(134,90)),(130,90))
        for candidate,point,reason in (({},(130,90),"无可确认"),({"open":(130,90)},(130,90),"界面已切换"),
                                      (state,(135,90),"偏移"),(state,[],"参考点无效")):
            with self.assertRaisesRegex(RuntimeError,reason):
                shop._checked_point(candidate,"member",point)

    def test_visual_basics(self):
        import 战斗与巡逻.弹药商店 as shop
        import numpy as np
        self.assertEqual(shop.inspect(None),{})
        frame=np.zeros((360,640,3),np.uint8)
        t=shop.T["expand"]
        h,w=t.shape
        frame[130:130+h,25:25+w]=t[:,:,None]
        self.assertEqual(shop.inspect(frame),{"expand":(25+w//2,130+h//2)})
        frame[:]=0
        t=shop.T["member"]
        h,w=t.shape
        frame[130:130+h,105:105+w]=t[:,:,None]
        self.assertEqual(shop.inspect(frame),{})  # 灰度形状相同，没有橙色，不能接受

    def test_leaf_requires_toolbar_and_color(self):
        import 战斗与巡逻.弹药商店 as shop
        import numpy as np
        import cv2
        frame=np.zeros((360,640,3),np.uint8)
        t=shop.T["member"]
        h,w=t.shape
        x,y=120,180
        crop=frame[y-h//2:y-h//2+h,x-w//2:x-w//2+w]
        crop[:]=t[:,:,None]
        # 仅用项目自带模板合成，不含现场像素。
        inner=(t>107)&(t<169)
        crop[inner]=np.stack([t[inner]//2,t[inner],np.full(inner.sum(),237,dtype=np.uint8)],axis=1)
        self.assertFalse(shop._member_visible(frame,x,y,1,.75))
        cv2.polylines(frame,[np.int32([[46,174],[40,180],[46,186]])],False,(235,180,20),2)
        self.assertTrue(shop._member_visible(frame,x,y,1,.75))
        self.assertFalse(shop._member_visible(frame,x+9,y,1,.75))

class ScrollTests(unittest.TestCase):
    def test_delayed_scroll_frame(self):
        states=iter(['member','open','tab','exit down','exit down','exit down','exit','member'])
        sent=[]
        with patch('战斗与巡逻.弹药补给.time.sleep'):
            run(lambda:dict.fromkeys(next(states).split(),(10,20)),lambda a,p:sent.append(a),0)
        self.assertEqual(sent,['member','open','tab','down','exit'])

    def test_stuck_arrow(self):
        states=iter(['member','open','tab']+['exit down']*7)
        sent=[]
        with patch('战斗与巡逻.弹药补给.time.sleep'),self.assertRaisesRegex(RuntimeError,'未确认移动'):
            run(lambda:dict.fromkeys(next(states).split(),(10,20)),lambda a,p:sent.append(a),2)
        self.assertEqual(sent,['member','open','tab','down'])

    def test_progress(self):
        from 战斗与巡逻.弹药补给 import page_changed
        import numpy as np
        old=dict(_thumb=0,_list=np.zeros((100,56),np.uint8),down=(10,10))
        self.assertFalse(page_changed(old,old,'down'))
        self.assertTrue(page_changed(old,dict(old,_thumb=6),'down'))
        self.assertTrue(page_changed(old,dict(old,_list=old['_list']+80),'down'))

class CursorTests(unittest.TestCase):
    def test_curve(self):
        import 战斗与巡逻.弹药商店 as shop
        for end in ((900,0),(0,-500),(-1630,430),(2,1)):
            path=list(shop.cursor_path((0,0),end))
            self.assertEqual(path[-1][1],end)
            self.assertTrue(all(a[0]<b[0] for a,b in zip(path,path[1:])))
        line=list(shop.cursor_path((0,0),(900,0)))
        self.assertGreater(line[len(line)//2][1][0],600)
        self.assertFalse(list(shop.cursor_path((0,0),(0,0))))

    @patch('战斗与巡逻.弹药商店.time.sleep')
    def test_interrupt(self,sleep):
        import 战斗与巡逻.弹药商店 as shop
        from unittest.mock import Mock
        u=Mock()
        u.GetForegroundWindow.return_value=1
        u.GetCursorPos.return_value=True
        with self.assertRaises(RuntimeError):
            shop.move_cursor(u,1,(800,600),lambda:False)
        u.SetCursorPos.assert_called_once()
        u.GetForegroundWindow.return_value=2
        with self.assertRaises(RuntimeError):
            shop.move_cursor(u,1,(800,600),lambda:False)
        u.SetCursorPos.assert_called_once()

class ScrollCursor(unittest.TestCase):
    def test_one_arrow_hidden(self):
        import cv2,numpy as np,战斗与巡逻.弹药商店 as ammo_shop
        frame=np.full((590,850,3),230,np.uint8)
        x,y=320,155
        for key,i,j in [('exit',x,y),('sell',x+210,y),('active',x+99,y+75)]:
            t=ammo_shop.T[key]
            a,b=t.shape
            patch=frame[j-a//2:j-a//2+a,i-b//2:i-b//2+b]
            patch[:]=t[:,:,None]
            if key=='active':patch[:,:,0]//=2
        frame[y+95:y+106,x+233:x+244]=(200,120,40)
        self.assertFalse(ammo_shop.inspect(frame))
        frame[y+117:y+136,x+235:x+242]=(200,120,40)
        state=ammo_shop.inspect(frame,True)
        self.assertEqual(state['down'],(x+238,y+266))
        self.assertEqual(state['_thumb'],10)

class PaleMemberTest(unittest.TestCase):
    def test_sidebar(self):
        import 战斗与巡逻.弹药商店 as shop, numpy as np
        frame=np.zeros((768,1366,3),np.uint8)
        for k,x in [('pale_leaf',152),('side_mush',101),('side_arrow',66)]:
            t=shop.T[k]
            r=len(t)//2
            frame[367-r:368+r,x-r:x+r+1]=t[:,:,None]
        leaf=frame[354:380,139:165]
        leaf[:,:,0]//=2
        leaf[:,:,1]=(leaf[:,:,1]*.8).astype(np.uint8)
        self.assertIn('member',shop.inspect(frame))
        frame[:,55:78]=0
        self.assertNotIn('member',shop.inspect(frame))
