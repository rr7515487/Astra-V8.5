"""V8.5 技能来源规则。只处理纯数据，不在识别或攻击循环查询数据库。"""
import math
import unicodedata

FAMILY_RX = {"战士":120,"魔法师":160,"弓箭手":200,"飞侠":100,"海盗":110,"未转职":100}
# 资料库缺少水平值时才使用。无双枪、无双矛保留战士默认 120。
ESTIMATES = {2001004:220,2001005:240,2101004:250,2111006:250,
             4001344:245,4101005:200,4111005:260,5001003:245,5201002:150}
# 仅识别已有走位模块支持的攻击。不通过职业名推断位移、转职或按键。
ROLES = {
    2001004:("魔法弹","mage"),2001005:("魔法双击","mage"),
    2101004:("火焰箭","mage"),2101005:("毒雾术","mage"),2111006:("火毒合击","mage"),
    2201004:("冰冻术","mage"),2211006:("冰雷合击","mage"),
    2301005:("圣箭术","mage"),4001344:("双飞斩","star"),
    4101005:("生命吸收","star"),4111005:("多重飞镖","star"),
    5001003:("双弹射击","gun"),5201002:("投弹攻击","gun"),
    5211004:("烈焰喷射","gun"),5211005:("寒冰喷射","gun"),
}
NAMES = {name:role for name,role in ROLES.values()}
NAMES.update({"双弹射击(长按)":"gun","三连射(双弹射击键)":"gun"})

def horizontal(sid,family,fields):
    """新预设使用等级资料、技能估值、职业估值三层优先级。"""
    if fields.get("rx",0) and fields["rx"]>0:
        return fields["rx"],"资料库"
    if sid in ESTIMATES:
        return ESTIMATES[sid],"技能估值"
    return FAMILY_RX[family],"职业估值"

def role(skill):
    if "ranged" in skill:
        value=skill["ranged"]
        return value if value in ("mage","gun","star") else None
    sid=skill.get("cn_id")
    if sid not in (None,""):
        digits=str(sid)
        if digits.isascii() and digits.isdecimal() and len(digits)<=8:
            return ROLES.get(int(digits),(None,None))[1]
        return None
    name=unicodedata.normalize("NFKC",str(skill.get("name",""))).strip()
    return NAMES.get(name.removesuffix("(估)"))

def primary(skills):
    eligible=[s for s in skills if s.get("enabled",True) and s.get("type")=="single" and s.get("key")]
    # 明确标记的主技能优先，新增兼容识别不挤掉原有主技能。
    for explicit in (True,False):
        for s in eligible:
            if ("ranged" in s)!=explicit:
                continue
            value=role(s)
            if not value:
                continue
            if explicit and not s.get("rx"):
                return dict(s,rx=box(s,0,0)[0])
            try:
                rx=float(s.get("rx"))
            except (ValueError,TypeError,OverflowError):
                continue
            if math.isfinite(rx) and rx>0:
                return s if explicit else dict(s,ranged=value)
    return None

def box(sk,margin,default_back):
    """已保存的技能框。缺失 up/down 时兼容旧 ry，明确的零不回退。"""
    rx=float(sk.get("rx") or 150)+margin
    ry=float(sk.get("ry") or 80)
    up=float(sk["up"] if sk.get("up") is not None else ry)
    down=float(sk["down"] if sk.get("down") is not None else ry)
    face=bool(sk.get("face",True))
    back=float(sk.get("back",default_back) or 0)+(margin if face else 0)
    return max(0.0,rx),back,up,down,face


def claw240(skill):
    """仅用于全图魔法双击走位，不改变技能判定框。"""
    return (skill and skill.get("type")=="single" and role(skill)=="mage"
            and str(skill.get("cn_id"))=="2001005" and skill.get("rx")==240
            and int(skill.get("min") or 1)==1)
