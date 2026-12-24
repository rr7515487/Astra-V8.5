"""Synthetic status and hidden widget checks. Never starts the application."""
import sys
from pathlib import Path
import time
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

TEST_DEV=Path(__file__).resolve().parents[1]
TEST_CORE=TEST_DEV.parent/"01_程序核心" if TEST_DEV.name=="05_开发与测试" else TEST_DEV
sys.path.insert(0,str(TEST_CORE))
from 数据与分析.站位观察 import HomeObserver,Observations,recognition,execution,UNKNOWN


class Evidence(unittest.TestCase):
    def test_freshness(self):
        for mode,t,alive,out in (("idle",None,False,"空闲"),("preview",None,True,UNKNOWN),
                ("preview",7,True,"中断"),("bot",8,True,"有新帧"),("bot",11,True,UNKNOWN),
                ("bot",9,False,UNKNOWN),("other",9,True,UNKNOWN)):
            self.assertEqual(recognition(mode,t,10,alive),out)

    def test_execution(self):
        self.assertEqual(execution("preview","preview",True,None,False,False)[0],"空闲")
        self.assertEqual(execution("preview","preview",True,None,False,True)[0],"停止")
        p=NS(paused=False)
        for alive,m,stop,state in ((True,p,False,"运行"),(False,p,False,UNKNOWN),
                (True,None,False,UNKNOWN),(True,p,True,UNKNOWN),(True,NS(),False,UNKNOWN),
                (True,NS(paused=True),False,"手动暂停"),(True,NS(lie_active=True),False,"其他暂停"),
                (True,NS(map_lost=True),False,"其他暂停")):
            self.assertEqual(execution("bot","bot",alive,m,stop,False)[0],state)

    def test_duration(self):
        data=Observations()
        data.change(1,"手动暂停","手动操作",10)
        self.assertIn("00:01:05",data.change(1,"手动暂停","手动操作",75))
        self.assertIn("00:00:00",data.change(1,"其他暂停","其他",76))
        self.assertIn("00:00:00",data.change(2,"其他暂停","其他",79))
        self.assertNotIn("观察",data.change(2,"运行","执行线程",82))

    def test_never_join(self):
        o=Observations()
        with patch.object(time,"strftime",return_value="04:45:58"):
            o.candidates(NS(last_drops=[(4,8,20,20,.93,"private")]),None,5)
            o.cv_message("private 模板+YOLO候选 P6 (5,5) 相似度0.943 连续3帧")
            o.change(1,"手动暂停","手动操作",5)
        pause,cv,model=o.events
        self.assertEqual(len({p.number for p in o.events}),3)
        self.assertEqual(len({p.observed for p in o.events}),1)
        self.assertNotIn("private",str(o.events))
        self.assertNotIn("0.930",cv.model)
        self.assertIn("0.943",cv.cv)
        self.assertEqual((cv.action,model.cv,model.action,pause.model),(UNKNOWN,)*4)
        self.assertIn("贴合未知",cv.platform)

    def test_bounded(self):
        o=Observations()
        row=[0,0,0,0,"private",.6,.4,"不在地上"]
        o.candidates(None,NS(drops_seen=(1,[row])),10)
        self.assertIn("未贴合",o.events[0].platform)
        self.assertEqual(o.events[0].action,UNKNOWN)
        o.cv_message("无关的消息 相似度0.555")
        self.assertEqual(o.count,1)
        for i in range(10):o.cv_message("x 模板独立 P2 (5,5) 相似度0.956 连续2帧")
        self.assertEqual(len(o.events),6)
        self.assertEqual(o.events[0].model,UNKNOWN)

    def test_hidden_tk(self):
        # Withdraw before the first event processing. No deiconify, external windows, or input.
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest("Tk display unavailable: "+type(e).__name__)
        root.withdraw()
        self.addCleanup(root.destroy)
        self.addCleanup(root.update_idletasks)
        home=tk.Frame(root);home.pack()
        rail=tk.Frame(home,width=290,height=620)
        ui=HomeObserver(home,rail,dict(side="#152029",card="#192c36",fg="#ffffff",cyan="#54cbdd",plot="#102020"))
        rail.pack(side="right")
        root.update_idletasks()
        self.assertFalse(root.winfo_ismapped())
        for width,height,want in ((290,670,True),(246,410,False),(320,650,True)):
            ui._fit(NS(width=width,height=height))
            self.assertEqual(bool(ui.body.winfo_manager()),want)
        ui._fit_status(NS(width=414))
        self.assertEqual(int(ui.action.grid_info()["row"]),1)
        ui._fit_status(NS(width=860))
        self.assertEqual(int(ui.action.grid_info()["row"]),0)
        engine=NS(is_alive=lambda:True)
        app=NS(engine=engine,_engine_kind="preview",mode="preview",bot_obj=None,
               mob_det=NS(last_drops=[(0,1,1,0,.85,"private")]),_observed_arrival=(None,time.monotonic()))
        ui.tick(app,False)
        self.assertIn(UNKNOWN,ui.visual.cget("text"))
        self.assertIn("空闲",ui.action.cget("text"))
        app._observed_arrival=(engine,time.monotonic())
        ui.tick(app,False)
        self.assertEqual(ui.data.count,0)
        app.mob_det.last_drops=[(1,2,3,4,.88,"private")]
        ui.tick(app,False)
        self.assertIn("0.880",ui.lines[1].cget("text"))
        app._engine_kind=app.mode="bot"
        app.bot_obj=NS(motion=NS(paused=True))
        ui.tick(app,False)
        self.assertIn("手动暂停",ui.action.cget("text"))
        self.assertIn("有新帧",ui.visual.cget("text"))
        ui._move(1)
        self.assertIn("0.880",ui.lines[1].cget("text"))
        ui._toggle()
        self.assertFalse(ui.body.winfo_manager())
        self.assertFalse(root.winfo_ismapped())


if __name__=="__main__":unittest.main(verbosity=2)
