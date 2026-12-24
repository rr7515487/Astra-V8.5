"""离线安全回归：仅使用临时合成数据和桩，不启动 GUI、代理、游戏或打包。"""
from pathlib import Path
import ast
import collections
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import zipfile

TEST_DEV=Path(__file__).resolve().parents[1]
TEST_CORE=TEST_DEV.parent/"01_程序核心" if TEST_DEV.name=="05_开发与测试" else TEST_DEV
ROOT = TEST_CORE
sys.path.insert(0, str(ROOT))
from 配置与维护 import 目录布局 as _layout
SOURCES = {}


def source(name):
    if name not in SOURCES:
        SOURCES[name] = (_layout.locate(ROOT/name)).read_text(encoding="utf-8-sig")
    return SOURCES[name]


def scoped(name, cls, method, **extra):
    parsed = ast.parse(source(name))
    owner = next(n for n in parsed.body if isinstance(n, ast.ClassDef) and n.name == cls) if cls else parsed
    func = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == method)
    env = dict(time=time, os=os, Path=Path, sys=sys, json=json, **extra)
    exec(compile(ast.Module(body=[func], type_ignores=[]), name, "exec"), env)
    return env[method]


def pure(name):
    # Only the dedicated data helper modules, never application entry points.
    if name not in ("配置与维护/方案保护.py", "配置与维护/配置存储.py", "地图与寻路/地图库.py"):
        raise ValueError(name)
    env = {"__name__": "offline_checks"}
    exec(compile(source(name), name, "exec"), env)
    return NS(**env)


class Safety(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(dir=TEST_DEV/"selftest", prefix=".safety-")
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)

    def test_gui_preview_only(self):
        for method in ("start_bot", "_launch_bot"):
            app = NS(v_dry=NS(get=lambda: True), start_preview=Mock(), log=Mock())
            # No keyboard, process or networking object exists in the stub.
            # Isolated (-I) execution omits the application directory.
            import importlib.util
            spec = importlib.util.spec_from_file_location("runtime80", ROOT / "配置与维护/运行状态.py")
            runtime = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(runtime)
            with patch.dict(sys.modules, {"配置与维护.运行状态": runtime}):
                scoped("主窗口与设置/启动与停止.py", "RunMixin", method)(app)
            app.start_preview.assert_called_once()
            self.assertTrue(app._dry)

    def test_switch_requests_stop(self):
        event = threading.Event()
        app = NS(v_dry=NS(get=lambda: True), mode="bot", _cd_job=1, _cancel_countdown=Mock(), log=Mock(), _sync_start_controls=Mock())
        scoped("主窗口与设置/启动与停止.py", "RunMixin", "_test_mode_changed", bot=NS(STOP_EVENT=event))(app)
        self.assertTrue(event.is_set())
        app._cancel_countdown.assert_called_once()
        app._sync_start_controls.assert_called_once()

    def test_no_manual_input_channel(self):
        for needle in ("SetWindowsHookEx", "GetAsyncKeyState", "take_manual", "_kb_hook", "netsh"):
            self.assertNotIn(needle, source("连接与构建/游戏机代理.py"))
        for needle in ("manual_events", "_manual_wait", "手动操作：按了"):
            self.assertNotIn(needle, source("战斗与巡逻/核心运行.py") + source("连接与构建/远程连接.py"))

    def test_validate_before_writing(self):
        guard = pure("配置与维护/方案保护.py")
        dest = self.d/"plan.zip"
        info = {"PLAN_NAME":"Alpha","PLAN_DATA":{"MAP_JSON":"档案/101.json"}}
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("方案.json", json.dumps(info))
            z.writestr("档案/101.json", "{}")
        previous = self.d/"101.json"
        previous.write_text("original",encoding="utf-8")
        before = sorted(self.d.iterdir())
        self.assertIsNone(guard.install(dest, self.d, dict, lambda *_: False))
        self.assertEqual(before,sorted(self.d.iterdir()))
        name,data = guard.install(dest,self.d,dict,lambda *_: True)
        self.assertEqual(name,"Alpha")
        self.assertEqual((self.d/data["MAP_JSON"]).read_text(),"{}")
        self.assertEqual(previous.read_text(),"original")

    def test_reject_bad_assets(self):
        guard = pure("配置与维护/方案保护.py")
        for name in ("..", "a/b", "a\\b", "X:", "CON", "bad.", ""):
            with self.assertRaises(ValueError): guard.safe_part(name)
        dest = self.d/"invalid.zip"
        with zipfile.ZipFile(dest,"w") as z:
            z.writestr("方案.json",json.dumps({"PLAN_NAME":"Alpha","PLAN_DATA":{"MODE":"fixed"}}))
            z.writestr("档案/unreferenced.png",b"unused")
        confirm=Mock()
        with self.assertRaises(ValueError):guard.install(dest,self.d,dict,confirm)
        confirm.assert_not_called()
        self.assertEqual(list(self.d.iterdir()),[dest])

    def test_package_is_allowlisted(self):
        b=ast.parse(source("连接与构建/打包发布.py"))
        vals={n.targets[0].id:ast.literal_eval(n.value) for n in b.body
              if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ("DEFAULT_FILES","DEFAULT_DIRS")}
        self.assertEqual(vals["DEFAULT_DIRS"], [])
        self.assertFalse(any(x.endswith(".zip") or x.startswith("方案_") or x in ("config.json","astra_ui.json")
                           for x in vals["DEFAULT_FILES"]))
        self.assertFalse(any("os.listdir(" in line for line in source("连接与构建/打包发布.py").splitlines()))
        self.assertNotIn("copy /y",source("4_打包成exe.bat").lower())

    def test_map_conflict_no_delete(self):
        lib=pure("地图与寻路/地图库.py")
        f="555555555.json"
        a=self.d/f
        b=Path(lib.lib_dir(self.d))/f
        a.write_text('{"source":"api"}',encoding="utf-8")
        b.write_text('{"source":"client"}',encoding="utf-8")
        self.assertEqual(lib.migrate_root(self.d,{}),0)
        self.assertIsNone(lib.use_from_lib(self.d,f,lambda _:None))
        self.assertEqual(lib.use_from_lib(self.d,f,lambda _:False),f)
        self.assertEqual(self.d/lib.use_from_lib(self.d,f,lambda _:True),b)
        self.assertEqual(a.read_text(),'{"source":"api"}')
        self.assertEqual(b.read_text(),'{"source":"client"}')

    def test_configuration_fail_closed(self):
        store=pure("配置与维护/配置存储.py")
        path=self.d/"config.json"
        path.write_text('{"CFG_VER":4}',encoding="utf-8-sig")
        self.assertEqual(store.read(path)["CFG_VER"],4)
        for s in ("{","[]",'{"CFG_VER":99}','{"PLANS":[]}'):
            path.write_text(s,encoding="utf-8")
            with self.assertRaises(ValueError): store.read(path)
            self.assertEqual(path.read_text(),s)
        for name in ("主窗口与设置/主窗口.py","战斗与巡逻/核心运行.py"):
            self.assertIn("_CONFIG_ERROR",source(name))

    def test_no_replay(self):
        class StubError(Exception):pass
        for cmd,expected in (("key",1),("focus",1),("ping",2)):
            send=Mock()
            conn=NS(lock=threading.Lock(),_alive=True,sock=Mock(),_id=0,rtt_ms=0,_last_fail_log=time.time(), connect=Mock())
            call=scoped("连接与构建/远程连接.py","RemoteLink","call",RemoteError=StubError,send_msg=send,recv_msg=Mock(side_effect=OSError()))
            with self.assertRaises(StubError):call(conn,cmd)
            self.assertEqual(send.call_count,expected)

    def test_false_keyboard_success_rejected(self):
        kb=NS(down=set(),_send=Mock(return_value=0))
        press=scoped("战斗与巡逻/核心运行.py","Keyboard","press")
        release=scoped("战斗与巡逻/核心运行.py","Keyboard","release")
        self.assertFalse(press(kb,"sample"))
        self.assertFalse(kb.down)
        kb.down.add("sample")
        self.assertFalse(release(kb,"sample"))
        self.assertEqual(kb.down,{"sample"})
        stub=NS(kb=NS(press=Mock(return_value=False)))
        handle=scoped("连接与构建/游戏机代理.py","Agent","handle",bot=NS(SCANCODES={"sample":0}))
        result,_=handle(stub,{"cmd":"key","op":"press","key":"sample"},b"")
        self.assertFalse(result["ok"])

    def test_export_must_be_complete(self):
        import argparse
        name="client_export_toolkit/verify_export.py"
        tree=ast.parse(source(name))
        required=ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign) and n.targets[0].id=="REQUIRED"))
        main=scoped(name,None,"main",REQUIRED=required,argparse=argparse)
        client=self.d/"data"/"client";client.mkdir(parents=True)
        maps=self.d/"data"/"maps";maps.mkdir()
        (client/"catalog.json").write_text(json.dumps({"count":1,"maps":{"1":{}}}))
        with patch.object(sys,"argv",["verify","--package",str(self.d),"--structure-only"]),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(),1)
            data={k:[] for k in required}
            data.update(map_id="1",geometry_ready=False,minimap={"canvas_width":1,"canvas_height":1})
            (maps/"1.json").write_text(json.dumps(data))
            self.assertEqual(main(),1)
            data["geometry_ready"]=True
            (maps/"1.json").write_text(json.dumps(data))
            self.assertEqual(main(),0)

    def test_normalized_rename(self):
        for kind in ("profile","plan"):
            app=NS(profile="A",plan="A",root=None,profiles={"A":{},"B_C":{}},plans={"A":{},"B_C":{}})
            err=Mock()
            rename=scoped("主窗口与设置/角色方案.py","ProfilesMixin","rename_"+kind,
                          simpledialog=NS(askstring=lambda *a,**k:" B/C "),messagebox=NS(showerror=err))
            rename(app)
            err.assert_called_once()
            self.assertEqual(set(app.profiles),{"A","B_C"})
            self.assertEqual(set(app.plans),{"A","B_C"})

if __name__=="__main__":
    unittest.main(verbosity=2)
