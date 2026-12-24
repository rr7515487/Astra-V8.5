"""Map-local navigation rules, shared by the editor and live navigation."""
import json
import 地图与寻路.平台分析 as platform63

PERMS = ('双向','仅上行','仅下行','仅接花','禁用')
LABEL = dict(walk_step='跨台阶',walk_off='走落',down_jump='下跳',jump_up='上跳',
             jump_across='横跳',portal='传送门',teleport='瞬移',grab='抓梯',
             climb_exit='离梯',jump_to_ladder='跳抓梯',rope_transfer='绳间跳')
KEY = '_atlas85'

def name(node):
    return '%s%d' % node

def action(e):
    return LABEL.get(e.kind,e.kind) + {'up':'↑','down':'↓','left':'←','right':'→'}.get(e.dir,'')

def read(md):
    f = platform63.FILE
    data = json.loads(f.read_text(encoding='utf8')) if f.exists() else {}
    try:
        rules = data.get(KEY,{}).get(str(getattr(md,'id','')),{})
        ropes = dict(rules.get('ropes',{}))
        routes = dict(rules.get('routes',{}))
    except (AttributeError,TypeError,ValueError) as exc:
        raise ValueError('地图编辑设置格式错误，请核对平台用途文件') from exc
    if any(not isinstance(n,str) or not n.startswith('L') or mode not in PERMS for n,mode in ropes.items()):
        raise ValueError('绳梯权限格式错误')
    for key,steps in routes.items():
        if not isinstance(key,str) or not key.startswith(('回正 ','指定 ')) or not isinstance(steps,list) or not steps:
            raise ValueError('路线名称或步骤无效')
        for step in steps:
            if (not isinstance(step,list) or len(step)!=3 or not all(isinstance(v,str) for v in step)
                    or step[2] not in (*LABEL,'自动')):
                raise ValueError(key+' 的动作格式无效')
    return dict(ropes=ropes,routes=routes)

def save(md, roles, rules, original):
    from 配置与维护.运行会话 import atomic
    if (platform63.load(md),read(md)) != original:
        raise ValueError('配置已在别处改变，请重新打开编辑器')
    if set(roles)!={p.id for p in md.platforms} or any(
        r not in platform63.ROLES or type(n)!=int or not 0<=n<=500 for r,n in roles.values()):
        raise ValueError('平台设置无效')
    f = platform63.FILE
    data = json.loads(f.read_text(encoding='utf8')) if f.exists() else {}
    data[str(md.id)] = roles
    data.setdefault(KEY,{})[str(md.id)] = rules
    atomic(f,data)

def allowed(e, rules, flower=False):
    for node in (e.frm,e.to):
        if node[0]!='L':
            continue
        mode=rules['ropes'].get(name(node),'双向')
        if mode=='双向' or (mode=='仅接花' and flower):
            continue
        if mode not in ('仅上行','仅下行'):
            return False
        # Side transfers have no guaranteed vertical direction.
        if e.kind=='grab':
            up=e.dir=='up'
        elif e.kind=='climb_exit' and e.extra.get('end') in ('top','bottom','drop'):
            up=e.extra['end']=='top'
        else:
            return False
        if up != (mode=='仅上行'):
            return False
    return True

def preferences(rules, goal, recovering=False):
    result={}
    for key,steps in rules['routes'].items():
        if key.startswith('回正') and not recovering:
            continue
        if steps and steps[-1][1]==name(goal):
            for a,b,kind in steps:
                result.setdefault(a,(b,kind))
    return result

def match(e, choices):
    wanted=choices.get(name(e.frm))
    return wanted and wanted[0]==name(e.to) and wanted[1] in ('自动',e.kind)

def capture(st):
    if not getattr(st,'ok',False) or not getattr(st,'scroll_trusted',True):
        return None
    if st.on_ladder:
        return 'L'+str(st.ladder.id) if st.ladder else None
    if st.platform is not None:
        return 'P'+str(st.pid)

def nodes(md):
    return {'P'+str(p.id):('P',p.id) for p in md.platforms} | {
            'L'+str(l.id):('L',l.id) for l in md.ladders}

def check(g,rules):
    known=nodes(g.md)
    errors=[]
    for n,mode in rules['ropes'].items():
        if n not in known or not n.startswith('L') or mode not in PERMS:
            errors.append(f'{n} 绳梯权限无效')
    seen={}
    for key,steps in rules['routes'].items():
        if not steps or not steps[-1][1].startswith('P'):
            errors.append(key+' 终点必须是平台')
            continue
        end=steps[-1][1]
        chain=[steps[0][0]]
        for a,b,k in steps:
            if chain[-1]!=a or b in chain:
                errors.append(key+' 路线断开或绕圈')
            chain.append(b)
            token=(end,a)
            if seen.setdefault(token,(b,k))!=(b,k):
                errors.append(f'{key} 与已有路线在 {a} 冲突')
            if not any(name(e.to)==b and (k=='自动' or e.kind==k)
                       and allowed(e,rules) and not (e.to[0]=='P' and e.to[1] in getattr(g.md,'avoid50',()))
                       for e in g.edges.get(known.get(a),())):
                errors.append(f'{key} {a} → {b} 动作不可用')
    return errors
