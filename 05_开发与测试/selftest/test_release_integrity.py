"""Only disposable fixtures. No import of application, keyboard, remote or installer entry points."""
import ast,csv,hashlib,json,os,ssl,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS

TEST_DEV=Path(__file__).resolve().parents[1]
TEST_CORE=TEST_DEV.parent/"01_程序核心" if TEST_DEV.name=="05_开发与测试" else TEST_DEV
ROOT=TEST_CORE
sys.path[:0]=[str(ROOT),str(TEST_DEV/"client_export_toolkit")]
from 配置与维护 import 目录布局 as _layout
import 配置与维护.方案保护 as plan
import 配置与维护.资源安全 as assets
import export_guard as export
import 配置与维护.数据补写 as spool
import 配置与维护.诊断导出 as report
import 连接与构建.发布策略 as release
import 连接与构建.环境安装 as setup


def method(source,cls,name,**env):
    tree=ast.parse((_layout.locate(ROOT/source)).read_text(encoding="utf-8-sig"))
    parent=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name==cls) if cls else tree
    fn=next(x for x in parent.body if isinstance(x,ast.FunctionDef) and x.name==name)
    from 配置与维护 import 目录布局
    env["_layout"]=目录布局
    exec(compile(ast.Module(body=[fn],type_ignores=[]),source,"exec"),env)
    return env[name]


class Integrity(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(dir=TEST_DEV/"selftest",prefix=".integrity-")
        self.addCleanup(td.cleanup)
        self.p=Path(td.name)
        self.addCleanup(spool._memory.clear)

    def test_map_staging(self):
        yes=Mock(return_value=True)
        d={"id":1,"footholds":{"a":1},"miniMap":{"w":1}}
        p=self.p/"1.json"
        def check(stage):
            self.assertNotEqual(Path(stage),p)
            self.assertEqual(json.loads(Path(stage).read_bytes())["id"],1)
        commit=lambda:assets.commit_map(self.p,"1",d,check,yes)
        self.assertEqual(commit(),"written")
        before=p.read_bytes()
        self.assertEqual(commit(),"same");yes.assert_not_called()
        d["new"]=2;yes.return_value=False
        self.assertEqual(commit(),"cancel")
        self.assertEqual(p.read_bytes(),before)
        yes.return_value=True
        with patch.object(os,"replace",side_effect=OSError):
            with self.assertRaises(OSError):commit()
        self.assertEqual(p.read_bytes(),before)
        self.assertEqual(commit(),"written")
        self.assertEqual(json.loads(p.read_bytes()),d)
        self.assertEqual(next((self.p/"地图导入备份").glob("*.json")).read_bytes(),before)

    def test_map_entry_points(self):
        import 连接与构建.客户端导入 as mxd_import
        src=self.p/"source";src.mkdir()
        source=src/"1.json"
        d={"mapId":1,"footholds":{"1":{"id":1,"x1":0,"y1":200,"x2":180,"y2":200,"prev":0,"next":0}},
           "miniMap":{"height":500,"width":600,"centerX":20,"centerY":10}}
        source.write_text(json.dumps(d))
        done,missing=mxd_import.import_maps(str(src),["1"],self.p)
        self.assertEqual(len(done),1);self.assertFalse(missing)
        target=self.p/"1.json";old=target.read_bytes()
        d["miniMap"]["width"]=800;source.write_text(json.dumps(d))
        with self.assertRaises(FileExistsError):mxd_import.import_maps(str(src),["1"],self.p)
        self.assertEqual(old,target.read_bytes())
        export_local=method("连接与构建/资源导出.py",None,"export_to_file",os=os,export_map=lambda *a:d)
        with self.assertRaises(FileExistsError):export_local("",1,self.p)
        self.assertEqual(old,target.read_bytes())
        export_local("",1,self.p,confirm=lambda *_:True)
        self.assertEqual(json.loads(target.read_bytes())["miniMap"]["width"],800)
        d["footholds"]={}
        with self.assertRaises(ValueError):export_local("",1,self.p,confirm=lambda *_:True)

    def test_map_reject(self):
        p=self.p/"1.json";p.write_bytes(b"original")
        d={"id":2,"footholds":{},"miniMap":{"w":1}}
        confirm=Mock()
        with self.assertRaises(ValueError):assets.commit_map(self.p,"1",d,Mock(),confirm)
        d["id"]=1
        with self.assertRaises(ValueError):assets.commit_map(self.p,"1",d,Mock(side_effect=ValueError),confirm)
        confirm.assert_not_called()
        self.assertEqual(p.read_bytes(),b"original")

    def test_six_sounds(self):
        self.assertEqual(len(plan.BUILTIN_SOUNDS),6)
        for i,name in enumerate(plan.BUILTIN_SOUNDS):
            z,n=assets.export_plan_zip(self.p,str(i),{"ALERT_SOUND":name},{},Mock())
            self.assertEqual(n,0)
            self.assertEqual(plan.install(z,self.p,dict,lambda *_:True)[1]["ALERT_SOUND"],name)
        for bad in ("unknown","absent.wav"):
            with self.assertRaises(ValueError):assets.export_plan_zip(self.p,"bad",{"ALERT_SOUND":bad},{},Mock())

    def test_same_basename_assets(self):
        files={}
        for k in ("A_ICON","B_ICON","ALERT_SOUND"):
            f=self.p/k/("file.wav" if k=="ALERT_SOUND" else "file.png")
            f.parent.mkdir();f.write_text(k);files[k]=f
        z,n=assets.export_plan_zip(self.p,"test",{},files,Mock())
        self.assertEqual(n,3)
        _,data=plan.install(z,self.p,dict,lambda *_:True)
        self.assertEqual({k:(self.p/v).read_text() for k,v in data.items()},{k:k for k in files})
        old=z.read_bytes()
        self.assertIsNone(assets.export_plan_zip(self.p,"test",{},files,lambda *_:False))
        with patch.object(zipfile.ZipFile,"write",side_effect=OSError):
            with self.assertRaises(OSError):assets.export_plan_zip(self.p,"test",{},files,lambda *_:True)
        self.assertEqual(z.read_bytes(),old)

    def test_rename_favorite(self):
        app=NS(root=None,plan="old",plans={"old":{}},stars={"old"},save_config=Mock(return_value={}),
               save_ui=Mock(),_plan_refresh_combo=Mock())
        rename=method("主窗口与设置/角色方案.py","ProfilesMixin","rename_plan",simpledialog=NS(askstring=lambda *a,**k:"new"))
        app._change_plan_name60=method("主窗口与设置/角色方案.py","ProfilesMixin","_change_plan_name60").__get__(app)
        rename(app)
        self.assertEqual(app.stars,{"new"})
        self.assertEqual(app.plan,"new")

    def test_plan_delete_rollback(self):
        app=NS(plan="test",plans={"test":{}},stars={"test"},save_config=Mock(return_value=None),
               save_ui=Mock(),_plan_refresh_combo=Mock())
        delete=method("主窗口与设置/角色方案.py","ProfilesMixin","delete_plan",messagebox=NS(askyesno=lambda *_,**kw:True))
        app._change_plan_name60=method("主窗口与设置/角色方案.py","ProfilesMixin","_change_plan_name60").__get__(app)
        delete(app)
        self.assertEqual((app.plan,app.stars,app.plans),("test",{"test"},{"test":{}}))
        app.save_ui.assert_not_called()
        app.save_config.return_value={}
        delete(app)
        self.assertEqual((app.plan,app.stars,app.plans),("",set(),{}))
        app.save_ui.assert_called_once()

    def prepare(self,root,ids=("1",)):
        c=root/"data"/"client";c.mkdir(parents=True)
        (c/"catalog.json").write_text(json.dumps({"maps":{i:{"mapName":"fixture"} for i in ids},"count":len(ids)}))
        d={k:[] for k in export.MAP_KEYS}
        d.update(map_id="1",geometry_ready=True,minimap={"canvas_width":1,"canvas_height":1},footholds=[{}])
        p=root/"data"/"maps";p.mkdir()
        (p/"1.json").write_text(json.dumps(d))
        (root/"private.txt").write_text("omitted")

    def test_full_and_tamper(self):
        out,z=export.publish(self.p/"ok",self.prepare)
        self.assertEqual(export.verify(out,z),["1"])
        self.assertFalse((out/"private.txt").exists())
        with self.assertRaises(FileExistsError):export.publish(out,self.prepare)
        with zipfile.ZipFile(z,"a") as f:f.writestr("unexpected","")
        with self.assertRaises(ValueError):export.verify(out,z)
        p=out/"data"/"maps"/"1.json";p.write_bytes(p.read_bytes()+b" ")
        with self.assertRaises(ValueError):export.verify(out)

    def test_subset(self):
        prep=lambda p:self.prepare(p,("1","2"))
        with self.assertRaises(ValueError):export.publish(self.p/"skip",prep)
        self.assertFalse((self.p/"skip").exists())
        self.assertFalse((self.p/"skip.zip").exists())
        out,z=export.publish(self.p/"sub",prep,["1"])
        with self.assertRaises(ValueError):export.verify(out,z)
        self.assertEqual(export.verify(out,z,["1"]),["1"])
        with self.assertRaises(ValueError):export.verify(out,z,["2"])

    def test_toolkit_launchers(self):
        import verified_export,verify_export,build_client_export_package
        dest=self.p/"publish"
        def fake_export(args,check):
            self.assertTrue(check)
            self.assertEqual(args[args.index("--maps")+1],"1")
            stage=Path(args[args.index("--out")+1]).parents[1]
            self.prepare(stage,("1","2"))
        with patch.object(sys,"argv",["verified_export","--client","fixture","--bundle","sample.bundle",
                                     "--out",str(dest),"--subset","1"]),patch.object(subprocess,"run",side_effect=fake_export):
            verified_export.main()
        with patch.object(sys,"argv",["verify_export","--package",str(dest),"--subset","1"]):
            self.assertEqual(verify_export.main(),0)
        with patch.object(sys,"argv",["build_package","--package",str(dest),"--subset","1"]):
            self.assertEqual(build_client_export_package.main(),0)
        self.assertEqual(export.verify(self.p/"publish-verified",self.p/"publish-verified.zip",["1"]),["1"])
        (dest/"extra.txt").touch()
        with self.assertRaises(ValueError):export.verify(dest,subset=["1"])

    def test_lan_only(self):
        check=method("连接与构建/远程连接.py",None,"validate_lan")
        check("192.168.0.10",47600,"sample")
        for host,port,code in (("8.8.8.8",47600,"sample"),("192.168.0.10",0,"sample"),("192.168.0.10",47600,"")):
            with self.assertRaises(ValueError):
                check(host,port,code)

    def test_csv_replay(self):
        for name,header in spool.HEADERS.items():
            p=self.p/name
            row=["sample"]*len(header)
            log=Mock()
            with patch.object(spool,"_drain",side_effect=OSError):
                self.assertTrue(spool.submit(p,row,log))
                self.assertFalse(p.exists())
                log.assert_called()
            unlink=Path.unlink
            def fail_ack(path,*a,**kw):
                if path.name.startswith("r-"):raise OSError("simulated interruption after append")
                return unlink(path,*a,**kw)
            with patch.object(Path,"unlink",fail_ack):spool.retry(self.p,log)
            before=p.read_bytes()
            spool.retry(self.p,log)
            self.assertEqual(p.read_bytes(),before)
            with p.open(encoding="utf-8-sig",newline="") as f:
                self.assertEqual(list(csv.reader(f)),[header,row])

    def test_csv_full_recovers(self):
        p=self.p/"事件记录.csv"
        log=Mock()
        with patch.object(spool,"CAP",1):
            with patch.object(spool,"atomic",side_effect=OSError):
                self.assertTrue(spool.submit(p,["first"]*5,log))
                self.assertFalse(spool.submit(p,["rejected"]*5,log))
            self.assertTrue(spool.submit(p,["last"]*5,log))
        self.assertEqual(spool.retry(self.p,log),0)
        self.assertNotIn("rejected",p.read_text(encoding="utf8"))
        self.assertEqual(len(p.read_text(encoding="utf8").splitlines()),3)

    def test_batch_not_conflated(self):
        import time
        app=NS(_exp_batch=[("A","M","P","K"),1,2,3],log=Mock())
        flush=method("数据与分析/历史记录.py",None,"flush",Path=Path,time=time,FILE="经验分段.csv")
        with patch.object(spool,"submit",return_value=False):flush(app,self.p)
        self.assertIsNotNone(app._exp_batch)
        flush(app,self.p)
        self.assertIsNone(app._exp_batch)
        self.assertIn("A,M,P,K",(self.p/"经验分段.csv").read_text(encoding="utf8"))

    def test_annotation_privacy(self):
        import uuid,time
        annotate=method("数据与分析/记录复盘.py",None,"annotate",uuid=uuid,time=time,json=json)
        sample=("PRIVATE","PRIVATE",0.4,1,1,None,None,[])
        name=annotate(self.p,sample,"ok","sample")
        self.assertFalse((self.p/(name+".png")).exists())
        self.assertNotIn(b"PRIVATE",(self.p/(name+".json")).read_bytes())

    def test_privacy(self):
        p=self.p/"report.zip"
        rows=[{"内存 MB":42,"name":"PRIVATE","整卡 GPU %":"PRIVATE"}]
        report.write(p,rows)
        with zipfile.ZipFile(p) as z:
            self.assertEqual(z.namelist(),["summary.json"])
            self.assertNotIn(b"PRIVATE",z.read("summary.json"))
            self.assertIn(b"42",z.read("summary.json"))
        report.write(p,rows,["PRIVATE"])
        with zipfile.ZipFile(p) as z:self.assertEqual(z.read("recent.log"),b"PRIVATE")

    def test_pinned_release(self):
        c=self.p/"clean_release";c.mkdir()
        m={}
        for n in release.ASSETS:
            (c/n).write_bytes(b"clean")
            m[n]=hashlib.sha256(b"clean").hexdigest()
        (c/"private.log").touch()
        manifest=c/"SHA256.json";manifest.write_bytes(json.dumps(m).encode())
        pin=hashlib.sha256(manifest.read_bytes()).hexdigest()
        (self.p/"map_names.json").write_bytes(b"private")
        with self.assertRaises(ValueError):release.stage(self.p,self.p/"bad",None)
        d=release.stage(self.p,self.p/"ok",pin)
        self.assertEqual((d/"map_names.json").read_bytes(),b"clean")
        self.assertFalse((d/"private.log").exists())
        (c/"monster_names.json").write_bytes(b"modified")
        with self.assertRaises(ValueError):release.stage(self.p,self.p/"bad2",pin)
        with self.assertRaises(ValueError):release.archive(self.p,"ok","v1",["map_names.json"])
        release.archive(self.p,"ok","v1",sorted(m))

    def test_runtime_no_switch_on_failure(self):
        parent=self.p/".astra-env";parent.mkdir()
        active=parent/"active.txt";active.write_text("old")
        for n in range(5):
            installer=Mock(side_effect=[None]*n+[subprocess.CalledProcessError(1,[])])
            with self.assertRaises(subprocess.CalledProcessError):setup.provision(self.p,run=installer)
            self.assertEqual(active.read_text(),"old")
            self.assertTrue(all(call.kwargs["check"] for call in installer.call_args_list))
        ok=Mock()
        setup.provision(self.p,True,ok)
        self.assertTrue(active.read_text().startswith("py-"))
        self.assertIn("onnxruntime-directml",str(ok.call_args_list))
        self.assertNotIn("uninstall",str(ok.call_args_list))

if __name__=="__main__":unittest.main(verbosity=2)
