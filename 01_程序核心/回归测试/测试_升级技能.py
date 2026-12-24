
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,patch
import 战斗与巡逻.核心运行 as bot
from 战斗与巡逻.升级技能 import MENUS,PRESETS,ROLES
from 主窗口与设置.技能设置 import SkillsMixin
from 界面组件.界面公共组件 import SKILL_PRESETS
class LevelTests(unittest.TestCase):
 def test_presets(self):
  for key,skills in PRESETS.items():
   u=Mock();u.profile='小号';u.skills=[]
   with patch('主窗口与设置.技能设置.messagebox.askyesno',return_value=True):
    SkillsMixin._skill_preset(u,key)
   self.assertEqual(u.skills,skills)
   u.save_ui.assert_called_once_with("job:小号",ROLES[key])
   self.assertIsNot(u.skills[0],skills[0])
   with patch.object(bot,'SKILLS',u.skills),patch.object(bot,'MODE','fixed'):
    b=Mock();b.skill_last={};b._is_fixed_game_combo.return_value=False;b._is_fixed_roar.return_value=False
    b._choose_side.side_effect=lambda l,r,n,name: 'right' if len(r)>=n else None
    pick=lambda mobs:bot.Bot._pick_skill_impl(b,mobs)
    self.assertIsNone(pick([]))
    self.assertEqual(pick([(40,0)])[0],skills[-1]['key'])
    self.assertEqual(pick([(40,0),(50,0)])[0],skills[0]['key'])
 def test_cancel(self):
  u=Mock();u.skills=['原方案']
  with patch('主窗口与设置.技能设置.messagebox.askyesno',return_value=False):
   SkillsMixin._skill_preset(u,next(iter(PRESETS)))
  self.assertEqual(u.skills,['原方案']);u.save_ui.assert_not_called()
 def test_menu(self):
  self.assertEqual(len(MENUS['火毒练级']),7)
  self.assertEqual(len(MENUS['火枪练级']),9)
  self.assertEqual(len(MENUS['标飞练级']),3)
  holds=[PRESETS[t][0] for _,t in MENUS['火枪练级'] if '长按' in t]
  self.assertEqual([(s['key'],s['wait'],s['cd']) for s in holds],[('a',0,0)])
  for items in MENUS.values():
   for label,k in items:self.assertIn(k,SKILL_PRESETS)
  self.assertIn('火枪手（二转）',SKILL_PRESETS)
