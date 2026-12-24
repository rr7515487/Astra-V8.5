"""Curated active training attacks by job in the local CN classic catalog."""
from contextlib import closing
import re
import unicodedata

from 数据与分析.国服数据 import connect, fields
from 数据与分析.职业目录 import JOBS

# Current branch first, with familiar lower-stage attacks as fallbacks. No passive,
# movement, shop, summon, buff or healing skills. These are not key bindings.
ATTACKS = {
    "cn.novice": (1000,),
    "cn.warrior.1": (1001005,1001004),
    "cn.warrior.blade.2": (1001005,1001004),
    "cn.warrior.blade.3": (1111005,1111003,1001005),
    "cn.warrior.guard.2": (1001005,1001004),
    "cn.warrior.guard.3": (1211002,1001005,1001004),
    "cn.warrior.spear.2": (1001005,1001004),
    "cn.warrior.spear.3": (1311006,1311003,1311001),
    "cn.mage.1": (2001005,2001004),
    "cn.mage.fire.2": (2101004,2001005),
    "cn.mage.fire.3": (2111002,2111006,2101004),
    "cn.mage.ice.2": (2201005,2201004,2001005),
    "cn.mage.ice.3": (2211002,2211006,2201005),
    "cn.mage.holy.2": (2301005,2001005),
    "cn.mage.holy.3": (2311004,2301005),
    "cn.archer.1": (3001005,3001004),
    "cn.archer.bow.2": (3101005,3001005),
    "cn.archer.bow.3": (3111003,3111006,3101005),
    "cn.archer.crossbow.2": (3201005,3001005),
    "cn.archer.crossbow.3": (3211003,3211006,3201005),
    "cn.rogue.1": (4001344,4001334),
    "cn.rogue.star.2": (4001344,4101005),
    "cn.rogue.star.3": (4111005,4001344,4101005),
    "cn.rogue.dagger.2": (4201005,4001334),
    "cn.rogue.dagger.3": (4211004,4211002,4201005),
    "cn.pirate.1": (5001003,5001002,5001001),
    "cn.pirate.fist.2": (5101004,5101003,5001002),
    "cn.pirate.fist.3": (5111006,5111002,5101003),
    "cn.pirate.gun.2": (5201002,5001003),
    "cn.pirate.gun.3": (5211004,5211005,5201002,5001003),
}
OPTIONS = {j.family + " / " + j.label: j.key for j in JOBS if j.key in ATTACKS}
FAMILY = {j.key:j.family for j in JOBS}
from 数据与分析.技能范围 import FAMILY_RX as RANGES, ESTIMATES as RANGED, horizontal
OPTIONS['战士 / 龙骑士（矛）']='cn.warrior.spear.3.pole'

def defaults(sid,job_file):
    family = {'1':'战士','2':'魔法师','3':'弓箭手','4':'飞侠','5':'海盗'}.get(str(job_file)[:1],'未转职') if len(str(job_file))==3 else '未转职'
    return dict(rx=horizontal(sid,family,{})[0],up=45,down=25,back=0,cd=0,wait=.7)

def make_preset(job):
    """A safe editable draft at the library's lowest recorded level."""
    output=[]
    with closing(connect()) as db:
        pole = job=='cn.warrior.spear.3.pole'
        if pole:job='cn.warrior.spear.3'
        for sid in ((1311006,1311004,1311002) if pole else ATTACKS[job]):
            r=db.execute("SELECT * FROM skill_data WHERE id=? ORDER BY lv LIMIT 1", (sid,)).fetchone()
            if r is None or not r["name"]:
                raise ValueError(f"国服资料库缺少技能 {sid}，未导入。")
            max_mobs=db.execute("SELECT max(mobs) FROM levels WHERE id=?", (sid,)).fetchone()[0] or 1
            value=fields(r)
            rx=horizontal(sid,FAMILY[job],value)[0]
            up,down=value.get("up",45),value.get("down",25)
            output.append(dict(name=r["name"],key="",type="aoe" if max_mobs>1 else "single",
                rx=rx,up=up,down=down,ry=max(up,down),back=value.get("back",0),
                min=1,cd=value.get("cd",0),wait=.7,face=value.get("face",True),
                cn_id=sid,cn_lv=r["lv"]))
    return output

def _name(row):
    s=unicodedata.normalize("NFKC",str(row.get("name") or "")).strip().casefold()
    return re.sub(r"\s*\((?:估|长按|双弹射击键)\)$","",s)

def merge_preset(current, preset):
    ids={str(s["cn_id"]) for s in current if s.get("cn_id")}
    names={_name(s) for s in current}
    new=[]
    for s in preset:
        sid,name=str(s.get("cn_id") or ""),_name(s)
        if (sid and sid in ids) or (name and name in names):
            continue
        new.append(dict(s))
        ids.add(sid)
        names.add(name)
    return [*current,*new],len(new)
