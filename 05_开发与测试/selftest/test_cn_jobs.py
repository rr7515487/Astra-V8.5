"""Synthetic, in-memory role preference checks. No application imports."""
import ast,sys,tkinter as tk,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch

TEST_DEV=Path(__file__).resolve().parents[1]
TEST_CORE=TEST_DEV.parent/"01_程序核心" if TEST_DEV.name=="05_开发与测试" else TEST_DEV
ROOT=TEST_CORE
sys.path.insert(0,str(ROOT))
from 配置与维护 import 目录布局 as _layout
import 数据与分析.职业目录 as jobs

EXPECTED={
 "战士":"剑客 勇士 准骑士 骑士 枪战士 龙骑士",
 "魔法师":"火毒法师 火毒巫师 冰雷法师 冰雷巫师 牧师 祭司",
 "弓箭手":"猎人 射手 弩弓手 游侠",
 "飞侠":"刺客 无影人 侠客 独行客",
 "海盗":"拳手 斗士 火枪手 大副",
}


def source(name):
    return (_layout.locate(ROOT/name)).read_text(encoding="utf-8-sig")


def method(name,fn):
    f=next(x for x in ast.walk(ast.parse(source(name))) if isinstance(x,ast.FunctionDef) and x.name==fn)
    env={}
    exec(compile(ast.Module(body=[f],type_ignores=[]),name,"exec"),env)
    return env[fn]


class Catalog(unittest.TestCase):
    def test_all_paths(self):
        self.assertEqual(len(jobs.JOBS),30)
        self.assertEqual(len(jobs.BY_ID),30)
        self.assertEqual([sum(j.rank==r for j in jobs.JOBS) for r in range(4)],[1,5,12,12])
        self.assertEqual(tuple(jobs.catalog()),jobs.JOBS)
        for first,branches in EXPECTED.items():
            items=[j for j in jobs.JOBS if j.family==first]
            self.assertEqual([i.name for i in items],[first,*branches.split()])
            for a,b in zip(items[1::2],items[2::2]):
                self.assertEqual(a.path,b.path)
                self.assertEqual(b.path,(first,a.name,b.name))
                self.assertEqual((a.rank,b.rank),(2,3))
        for j in jobs.JOBS:
            self.assertEqual(jobs.named_job(j.display),j)
            self.assertEqual(jobs.infer_name(j.display+"-sample"),j.display)

    def test_old_names(self):
        job=method("界面组件/状态显示.py","job")
        for old in ("法师","冰雷","龙骑士（组合技能）","旧角色","祭司"):
            self.assertEqual(job("海盗",old),old)
        self.assertEqual(job("龙骑-甲",""),"龙骑士")
        self.assertEqual(job("冰雷巫师-甲",""),"冰雷巫师")
        self.assertEqual(jobs.named_job("法师").name,"魔法师")
        self.assertIsNone(jobs.named_job("冰雷"))

    def test_presets_unchanged(self):
        original=next(n.value for n in ast.parse(source("界面组件/界面公共组件.py")).body if isinstance(n,ast.Assign)
                      and getattr(n.targets[0],"id",None)=="SKILL_PRESETS")
        self.assertEqual(len(original.keys),8)
        self.assertIn("add_menu(pmenu,self._edit_identity,C)",source("主窗口与设置/攻击设置.py"))
        self.assertIn("for job in SKILL_PRESETS:",source("主窗口与设置/攻击设置.py"))

    def test_identity_entry(self):
        edit=method("主窗口与设置/统计页面.py","_edit_identity")
        key="job:fixture"
        fake=NS(root=None,profile="fixture",prefs={key:"原标签"},save_ui=Mock(),_identity_status=Mock())
        with patch.object(jobs,"choose",return_value=None):
            edit(fake,"cn.novice")
        fake.save_ui.assert_not_called()
        with patch.object(jobs,"choose",return_value="原标签"):edit(fake)
        fake.save_ui.assert_not_called()
        for j in jobs.JOBS:
            with patch.object(jobs,"choose",return_value=j.display) as select:edit(fake,j.key)
            select.assert_called_once_with(None,"原标签",j.key)
            fake.save_ui.assert_called_with(key,j.display)
        self.assertEqual(fake.prefs,{key:"原标签"})

    def test_menu_and_reopen(self):
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest(type(e).__name__)
        root.withdraw()
        self.addCleanup(root.destroy)
        self.addCleanup(root.update_idletasks)
        owner=tk.Menu(root,tearoff=0)
        calls=[]
        main=jobs.add_menu(owner,calls.append,dict(card="#152733",fg="#eeeeee",blue="#223344"))
        for i in range(main.index("end")+1):
            if main.type(i)=="cascade":
                sub=root.nametowidget(main.entrycget(i,"menu"))
                for k in range(sub.index("end")+1):sub.invoke(k)
            elif main.type(i)=="command":main.invoke(i)
        self.assertEqual(calls,[j.key for j in jobs.JOBS]+["custom"])
        for j in jobs.JOBS:
            form=jobs.Editor(root,"原标签",j.key)
            self.assertEqual(form.job,j)
            self.assertEqual(form.name.get(),j.display)
            self.assertEqual(form.path.get()," → ".join(j.path))
            stored=form.name.get()
            form.destroy()
            reopened=jobs.Editor(root,stored)
            self.assertEqual(reopened.name.get(),stored)
            self.assertEqual(reopened.job,j)
            reopened.destroy()
        old=jobs.Editor(root,"冰雷")
        self.assertEqual(old.name.get(),"冰雷")
        self.assertIsNone(old.job)
        old.family.current(5);old._choose_family()
        self.assertEqual(old.name.get(),"海盗")
        old.stage.current(4);old._choose_stage()
        self.assertEqual(old.name.get(),"大副")
        self.assertFalse(root.winfo_ismapped())


if __name__=="__main__":unittest.main(verbosity=2)
