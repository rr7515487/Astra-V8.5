
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import unittest,tempfile
from pathlib import Path
import 战斗与巡逻.核心运行 as bot,配置与维护.方案保护 as guard
from 配置与维护.资源安全 import export_plan_zip
from 主窗口与设置.角色方案 import ProfilesMixin
class AuditTests(unittest.TestCase):
 def test_margin(self):
    with patch.multiple(bot,AUTO_PHYSICS=False,EDGE_MARGIN=13,WALK_SAFE_MARGIN=35,CAST_EDGE_SAFE=60,SHORT_PLAT_RULES=True):
        self.assertEqual(bot.edge_margin(),13)
        self.assertEqual(bot.platform_margin(),70)
        self.assertTrue(bot.is_short(NS(x_min=0,x_max=160)))
        self.assertFalse(bot.is_short(NS(x_min=0,x_max=220)))
 def test_plan(self):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        data=dict(RECOVERY_PATH='102040001:1,3,5',TAG_DX=-10,TAG_DY=7)
        z,_=export_plan_zip(root,'样例',data,{},lambda *_:True)
        self.assertEqual(guard.install(z,root,dict,lambda *_:True)[1],data)
        self.assertTrue(guard._asset_field('NAMETAG_PATH'))
        for key,v in [('RECOVERY_PATH','a.png'),('RECOVERY_PATH','10:1,1'),('TAG_DX',81)]:
            with self.assertRaises(ValueError):guard._assets({key:v},root,{})
 def test_switch(self):
    u=Mock(mode='preview',bot_obj=None,plan='新',profile='甲',plans={'旧':{'PROFILE':'甲'}})
    u.collect_config.return_value=dict(PROFILES={'甲':dict(TAG_DX=22,TAG_DY=8)},TAG_DX=22,TAG_DY=8,RECOVERY_PATH='1:2,3')
    ProfilesMixin.switch_plan(u,'旧')
    cfg=u._apply_loaded.call_args.args[0]
    self.assertFalse(cfg['RECOVERY_PATH'])
    self.assertEqual(cfg['PROFILES']['甲']['TAG_DX'],0)
    self.assertEqual(cfg['PROFILES']['甲']['TAG_DY'],0)
 def test_bad_custom(self):
    import 配置与维护.诊断与恢复 as a
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'实机'/'1';path.mkdir(parents=True)
        (path/'empty.png').touch()
        self.assertEqual(list(a.custom(tmp,1)),[])
 def test_recovery(self):
    u=Mock();u.per.last_state=NS(ok=True,on_ladder=False,pid=1,platform=NS(id=1))
    u.md=NS(id=22,platforms=[NS(id=i) for i in [1,2,3]])
    with patch.object(bot,'RECOVERY_PATH','22:1,2,3'):
        bot.Bot._recover_platform(u,3)
    self.assertEqual([c.args[1] for c in u.motion.go_to_platform.call_args_list],[2,3])

 def test_export_version(self):
    u=Mock(PLAN_EXCLUDE=ProfilesMixin.PLAN_EXCLUDE,plan='示例',plans={'示例':dict(HOME_TOLERANCE=32,LADDER_JUMP_STYLE='hold',SHIFT_EVERY=15)},profile='甲')
    with patch('配置与维护.资源安全.export_plan_zip',return_value=None) as save:
        ProfilesMixin.export_plan(u)
    result=ProfilesMixin._plan_from(u,save.call_args.args[2])
    self.assertEqual((result['HOME_TOLERANCE'],result['LADDER_JUMP_STYLE'],result['SHIFT_EVERY']),(32,'hold',15))
