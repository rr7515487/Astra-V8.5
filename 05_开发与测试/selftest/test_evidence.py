"""Only synthetic BGR frames, temporary SQLite fixture and in-memory widgets."""
import io,json,sqlite3,sys,tempfile,threading,time,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from contextlib import closing
import numpy as np
import tkinter as tk

TEST_DEV=Path(__file__).resolve().parents[1]
TEST_CORE=TEST_DEV.parent/"01_程序核心" if TEST_DEV.name=="05_开发与测试" else TEST_DEV
ROOT=TEST_CORE
sys.path.insert(0,str(ROOT))
from 数据与分析.站位观察 import HomeObserver,Observations
from 数据与分析.站位证据 import ShortBuffer,binding,tag_frame,catalog,EvidenceBar


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        p=patch.dict(sys.modules,{"视觉识别.小地图识别":NS(PINNED_HWND=3)})
        p.start();self.addCleanup(p.stop)
        self.frame=np.full((180,320,3),120,dtype="uint8")
        self.g=NS(hwnd=3,method="auto",used="视窗撷取")
        self.per=NS(grabber=self.g,frame=self.frame)
        self.app=NS(_evidence_pin=(3,object()),mode="preview",engine=NS(is_alive=lambda:True),
                    md=NS(id=1,name="fixture",platforms=[],ladders=[]),_preview_per=self.per,
                    latest_lock=threading.Lock(),latest=(self.frame,None),bot_obj=None)
        self.buf=ShortBuffer()

    def test_untrusted(self):
        self.assertIsNotNone(binding(self.app))
        self.g.method="screen"
        self.assertIsNone(tag_frame(self.app,self.frame))
        self.g.method="window";self.g.hwnd=4
        self.assertIsNone(binding(self.app))
        self.g.hwnd=3
        self.assertIsNone(tag_frame(self.app,self.frame.copy()))
        self.app._evidence_pin=None
        self.assertFalse(self.buf.begin(binding(self.app),1))
        self.assertFalse(self.buf.freeze(2,"1",[],"",""))

    def test_buffer(self):
        tag=tag_frame(self.app,self.frame)
        self.buf.begin(binding(self.app),1)
        self.buf.push(1,.9,tag,self.frame)
        self.assertFalse(self.buf.frames)
        for i in range(41):
            now=1+i*.25
            self.buf.valid(binding(self.app),now)
            self.buf.push(now,now,tag,self.frame)
        self.assertEqual(len(self.buf.frames),12)
        self.assertIsNone(self.buf.draft)
        self.app._evidence_pin=(3,object())
        self.assertFalse(self.buf.valid(binding(self.app),12))
        self.assertFalse(self.buf.frames)
        self.buf.begin(binding(self.app),2)
        self.assertFalse(self.buf.valid(binding(self.app),123))

    def test_manual_package(self):
        t=time.monotonic()
        self.buf.begin(binding(self.app),t-1)
        self.buf.push(t,t,tag_frame(self.app,self.frame),self.frame)
        obs=Observations()
        obs.cv_message("private 模板+YOLO候选 P6 (5,5) 相似度0.943 连续3帧")
        obs.change(1,"手动暂停","手动操作",t)
        self.assertTrue(self.buf.freeze(t+.5,"1",obs.events,"有新帧","手动暂停"))
        with zipfile.ZipFile(io.BytesIO(self.buf.package())) as z:
            self.assertEqual(z.namelist(),["summary.json","frames/F01.jpg"])
            self.assertTrue(z.read("frames/F01.jpg").startswith(b"\xff\xd8"))
            raw=z.read("summary.json")
            self.assertNotIn(b"private",raw)
            e=json.loads(raw)["observations"]
            self.assertEqual(len({x["event_id"] for x in e}),2)
            self.assertTrue(all(x["target_id"] is None for x in e))
            self.assertEqual(e[0]["cv"],"未知")
        self.assertFalse(self.buf.valid(binding(self.app),t+91))
        self.assertIsNone(self.buf.draft)
        self.assertFalse(self.buf.frames)

    def test_readonly_map(self):
        with tempfile.TemporaryDirectory(dir=TEST_DEV/"selftest",prefix=".evid-") as d:
            db=Path(d)/"astra_drops.sqlite"
            with self.assertRaises(ValueError):catalog(d,1)
            self.assertFalse(db.exists())
            with closing(sqlite3.connect(db)) as c:
                c.execute("CREATE TABLE drops(mid int,kind text,name text)")
                c.executemany("INSERT INTO drops VALUES (?,?,?)",[(1,"装备","A"),(2,"装备","B"),(1,"卷轴","C"),(1,"其他","D")])
                c.commit()
            old=db.read_bytes()
            self.assertEqual({r[1] for r in catalog(d,1)[0]},{"A","C"})
            self.assertEqual(catalog(d,99)[0],[])
            self.assertEqual(db.read_bytes(),old)
            self.assertEqual(list(Path(d).iterdir()),[db])

    def test_widgets(self):
        root=tk.Tk();root.withdraw()
        self.addCleanup(root.destroy)
        self.addCleanup(root.update_idletasks)
        colors=dict(side="#152029",card="#192c36",fg="#ffffff",cyan="#54cbdd",plot="#102020",muted="#aabbcc")
        h=tk.Frame(root);ui=HomeObserver(h,tk.Frame(h),colors)
        self.app.root=root;self.app._engine_kind="preview"
        now=time.monotonic()
        self.app._observed_arrival=(self.app.engine,now)
        bar=ui.evidence=EvidenceBar(ui.bar,ui,self.app,None,colors,lambda:False)
        ui.tick(self.app,False)
        dt=bar.dates.cget("text")
        with patch("数据与分析.站位证据.messagebox.askyesno",return_value=True):bar.toggle()
        self.app._observed_arrival=(self.app.engine,time.monotonic())
        self.app._evidence_frame=tag_frame(self.app,self.frame)
        ui.tick(self.app,False)
        bar.mark()
        self.assertIsNotNone(bar.buf.draft)
        with patch("数据与分析.站位证据.filedialog.asksaveasfilename",return_value=""):bar.save()
        self.assertIsNotNone(bar.buf.draft)
        bar.stopping=lambda:True
        ui.tick(self.app,True)
        self.assertIsNone(bar.buf.draft)
        self.assertIn("线程状态变更观测",dt)
        self.assertFalse(root.winfo_ismapped())


if __name__=="__main__":unittest.main(verbosity=2)
