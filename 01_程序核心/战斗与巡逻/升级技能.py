"""国服练级攻击预设。距离与出招间隔为初始估值，按转职手动选择。"""
from 数据与分析.技能范围 import ESTIMATES

def attack(name, rx, wait, up=45, down=25, key="a", count=1, face=True):
    return dict(name=name, key=key, type="aoe" if count>1 else "single",
                rx=rx, up=up, down=down, ry=max(up, down), back=0,
                min=count, cd=0, wait=wait, face=face)


def group(name, rx, wait, up=60, down=30, face=True):
    return attack(name,rx,wait,up,down,"s",2,face)


def shot():
    return attack("双弹射击",260,0.65,40,30)


def fire():
    return attack("火焰箭",ESTIMATES[2101004],0.7)


def triple():
    return attack("三连射（双弹射击键）",260,0.65,40,30)


# 同一招在不同阶段独立生成，修改某模式时不联动别的模式。
ROUTES = {
    "火毒练级": [
        ("初心者", "未转职", [attack("普通攻击",75,0.65,40,20,"ctrl")]),
        ("魔法师", "一转", [attack("魔法弹",ESTIMATES[2001004],0.7)]),
        ("魔法师", "一转", [attack("魔法双击",ESTIMATES[2001005],0.7)]),
        ("火毒法师", "二转", [fire()]),
        ("火毒法师", "二转", [attack("毒雾术",240,0.75)]),
        ("火毒巫师", "三转", [group("末日烈焰",180,0.9,140,120,False),fire()]),
        ("火毒巫师", "三转", [group("末日烈焰",180,0.9,140,120,False),attack("火毒合击",ESTIMATES[2111006],0.8)]),
    ],
    "标飞练级": [
        ("飞侠", "一转", [attack("双飞斩",ESTIMATES[4001344],0)]),
        ("刺客", "二转", [attack("双飞斩",260,0)]),
        ("无影人", "三转", [group("多重飞镖",ESTIMATES[4111005],.7),attack("双飞斩",260,0)]),
    ],
    "火枪练级": [
        ("海盗", "一转", [attack("双弹射击（长按）",260,0,40,30)]),
        ("初心者", "未转职", [attack("普通攻击",75,0.65,40,20,"ctrl")]),
        ("海盗", "一转", [shot()]),
        ("海盗", "一转", [group("半月踢",110,0.7,50,25,False),shot()]),
        ("火枪手", "二转", [shot()]),
        ("火枪手", "二转", [group("投弹攻击",180,0.8),shot()]),
        ("大副", "三转", [triple()]),
        ("大副", "三转", [group("烈焰喷射",200,0.8),triple()]),
        ("大副", "三转", [group("寒冰喷射",200,0.8),triple()]),
    ],
}
PRESETS = {}
ROLES = {}
MENUS = {}
for branch, stages in ROUTES.items():
    MENUS[branch] = []
    for role, stage, skills in stages:
        label = stage+" · "+" + ".join(sk["name"] for sk in skills)
        title = role+" · "+label
        if stage != "未转职":
            for sk in skills:
                sk["ranged"] = "mage" if branch == "火毒练级" else ("star" if branch=="标飞练级" else "gun")
                sk["advanced"] = branch!="标飞练级" and stage in ("二转","三转")
        PRESETS[title] = skills
        ROLES[title] = role
        MENUS[branch].append((label,title))
