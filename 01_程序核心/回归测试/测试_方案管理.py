
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,tempfile,zipfile,json
from pathlib import Path
from unittest.mock import patch,Mock
import 主窗口与设置.角色方案 as app_profiles,配置与维护.方案管理 as plans60
from 配置与维护.方案保护 import META

class Plans60(unittest.TestCase):
    def setUp(self):
        a=self.a=app_profiles.ProfilesMixin()
        a.plans={'A':{'PROFILE':'甲'},'B':{'PROFILE':'乙','SKILLS':[{'name':'技能','key':'x'}]}}
        a.prefs={'recent_plans60':['B']}
        a.stars={'B'}
        a.plan='A'
        a.mode='idle'
        a.root=None
        a.log=a.save_ui=Mock()
        a.save_config=Mock(return_value={})
        p=patch.object(app_profiles,'messagebox')
        p.start()
        self.addCleanup(p.stop)

    def test_filters(self):
        self.assertEqual([n for n,r in plans60.listing(self.a,'乙 x','收藏','乙')],['B'])
        self.assertFalse(plans60.listing(self.a,'甲','最近','全部角色'))

    def test_changes(self):
        a=self.a
        with patch.object(app_profiles.simpledialog,'askstring',return_value='新') as ask:
            a.rename_plan('B')
            self.assertEqual(ask.call_args.kwargs['initialvalue'],'B')
        self.assertEqual(a.prefs['recent_plans60'],['新'])
        self.assertEqual(a.stars,{'新'})
        copy=a.duplicate_plan('新')
        self.assertIsNot(a.plans[copy]['SKILLS'],a.plans['新']['SKILLS'])
        a.delete_plan('新')
        self.assertEqual(set(a.plans),{'A',copy})
        self.assertEqual(a.plan,'A')

    def test_failure(self):
        a=self.a
        a.save_config.return_value=None
        a._change_plan_name60('B','C')
        a.duplicate_plan('B')
        a.delete_plan('A')
        self.assertEqual((a.plan,set(a.plans),a.stars),('A',{'A','B'},{'B'}))

    def test_export(self):
        a=self.a
        a._plan_files=lambda d:{}
        with tempfile.TemporaryDirectory() as td,patch.object(app_profiles,'APP_DIR',td):
            a.export_plan('B')
            with zipfile.ZipFile(next(Path(td).glob('*.zip'))) as z:
                self.assertEqual(json.loads(z.read(META))['PLAN_DATA']['PROFILE'],'乙')
            a.save_config.assert_not_called()
