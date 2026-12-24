
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import 界面组件.操作辅助 as ui

class Ease45(unittest.TestCase):
    def test_share(self):
        plan=dict(PLAT_SKILLS=[dict(cn_id=1311006,key='b',cn_lv=1,enabled=False,min=2)],LOOT_ROUTE=[1],FULL_PATROL_ROUTES={'1':[3]})
        other=dict(PLAT_SKILLS=[dict(cn_id=1311006,key='a',cn_lv=10)],SPEED_PCT=110,LOOT_ROUTE=[2],FULL_PATROL_ROUTES={})
        result=ui.share(plan,other)
        row=result['PLAT_SKILLS'][0]
        self.assertEqual((row['key'],row['cn_lv'],row['enabled'],row['min']),('a',10,False,2))
        self.assertEqual(result['LOOT_ROUTE'],[1])
        self.assertEqual(result['FULL_PATROL_ROUTES'],{'1':[3]})
        self.assertEqual(plan['PLAT_SKILLS'][0]['key'],'b')
    def test_scopes(self):
        with TemporaryDirectory() as tmp,patch.object(ui,'prefs',return_value=Path(tmp)/'test.json'):
            a=SimpleNamespace(md=None,plan='A',profile='角色',vars={},skills_by={},route=[],full_patrol_routes={},full_patrol_dwells={})
            a.vars['MAP_JSON']=[SimpleNamespace(get=lambda:'123')]
            ui.track(a)
            a.route.append(dict(p=3));ui.track(a)
            path=a.draft45
            a.plan='B';ui.track(a)
            self.assertNotEqual(a.draft45,path)
            self.assertFalse(a.undo45)
            self.assertEqual(ui.read(path)['loot'],[dict(p=3)])
    def test_disabled(self):
        a=SimpleNamespace(md=True,skills_by={'fixed':[dict(enabled=False,key='a')]},vars={'MODE':[SimpleNamespace(get=lambda:'fixed')]})
        with patch.object(ui.messagebox,'showinfo'):
            self.assertFalse(ui.preflight(a,True))
            a.skills_by['fixed'][0]['enabled']=True
            self.assertTrue(ui.preflight(a,True))
