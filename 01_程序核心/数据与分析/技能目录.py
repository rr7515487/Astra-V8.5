"""Read-only skill facts, separate from editable presets and observations."""
import csv
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing
from functools import lru_cache

CSV_NAME = '技能逐级参数.csv'
HEADER = '技能ID 名称 等级 range 左 上 右 下 目标数 攻击数 子弹数 冷却 持续 MP 伤害 移速加成 跳跃加成 动作 来源 逐级原文'.split()
COLUMNS = 'id,name,lv,range_px,lt_x,lt_y,rb_x,rb_y,mobs,attacks,bullets,cooltime,duration,mp,damage,speed_bonus,jump_bonus,action,source,raw'
BOOSTS = {1301004:'枪',1301005:'矛',2111005:'魔法',2211005:'魔法'}
WEAPONS = {43:'枪',44:'矛'}
LABELS = dict(rx='水平',back='身后',up='上',down='下',cd='冷却',wait='等待')

def decode(s):
    try:
        return json.loads(s or 'null')
    except (TypeError, ValueError):
        return None

def facts(row):
    r = dict(row)
    raw = decode(r.get('raw')) or {}
    meta = decode(r.get('metadata')) or {}
    act = raw.get('action') or decode(r.get('action'))
    names = list(act.values()) if isinstance(act,dict) else [act]
    actions = tuple(x for x in names if isinstance(x,str) and x)
    rect = tuple(r.get(k) for k in ('lt_x','lt_y','rb_x','rb_y'))
    valid = None not in rect and rect[0]<=rect[2] and rect[1]<=rect[3]
    boost = raw.get('x') if r.get('id') in BOOSTS else None
    return dict(actions=actions,level_action=bool(raw.get('action')),
                rect=rect if valid else None,distance=r.get('range_px'),
                weapon=meta.get('weapon'),boost=boost,base_speed=None,recovery_ms=None)

def describe(row, draft=None):
    s = facts(row)
    box = s['rect']
    parts = ['范围框  '+(str(box) if box else '未知')+'    射程  '+str(s['distance'] if s['distance'] is not None else '未知')]
    if box and s['distance'] is not None:
        parts.append('两种范围并存，沿用原射程作为水平值，请核对作用区域。')
    if s['weapon'] is not None:
        parts.append('武器类别  '+str(WEAPONS.get(s['weapon'],s['weapon'])))
    if s['boost'] is not None:
        parts.append(f"攻速增益  {BOOSTS[row['id']]} · 原值 {s['boost']}    持续 {row['duration']} 秒")
    parts.append(('逐级动作  ' if s['level_action'] else '通用动作  ')+(' / '.join(s['actions']) or '未知'))
    parts.append('基础攻速  未知    实际后摇  未知')
    if draft is not None:
        import 数据与分析.国服数据 as cn_data
        from 数据与分析.职业预设 import defaults
        original = cn_data.fields(row)
        guessed = defaults(row['id'],row['job_file'])
        for k,label in LABELS.items():
            origin = '库内换算 '+str(original[k]) if k in original else '预设参考 '+str(guessed[k])
            parts.append(f'{label}    {origin}    编辑值 {draft.get(k,"—")}')
    return '\n'.join(parts)

def export_catalog(folder):
    """Build and reread the export in a staging directory. Never write to the input DB."""
    folder = Path(folder)
    db = folder/'国服技能.sqlite'
    target = folder/CSV_NAME
    stamp = hashlib.sha256(db.read_bytes()).hexdigest()
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=off')
        if conn.execute('pragma quick_check').fetchone()[0]!='ok':
            raise ValueError('技能库完整性校验失败')
        rows = list(conn.execute('SELECT '+COLUMNS+' FROM skill_data ORDER BY id,lv'))
        if not rows or len({(r['id'],r['lv']) for r in rows})!=len(rows):
            raise ValueError('技能等级为空或重复')
        metadata = {i:m for i,m in conn.execute('select id,metadata from skills')}
        source = dict(conn.execute('select bundle,sha256 from sources'))
        levels = {}
        for r in rows:
            key = f"{r['id']}/{r['lv']}"
            f = facts(dict(r,metadata=metadata.get(r['id'])))
            if f['level_action'] or f['boost'] is not None or f['weapon'] is not None:
                levels[key] = f
        names = {r['action'] for r in conn.execute('select distinct action from animation')}
        missing = sorted({s for f in levels.values() for s in f['actions'] if s not in names})
        if missing:
            raise ValueError('无法匹配动作 '+str(missing))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        file = Path(tmp)/CSV_NAME
        with file.open('w',encoding='utf-8-sig',newline='') as out:
            writer = csv.writer(out)
            writer.writerow(HEADER)
            writer.writerows(rows)
        with file.open(encoding='utf-8-sig',newline='') as stream:
            check = csv.reader(stream)
            if next(check)!=HEADER or list(check)!=[['' if v is None else str(v) for v in r] for r in rows]:
                raise ValueError('逐行校验失败')
        if hashlib.sha256(db.read_bytes()).hexdigest()!=stamp:
            raise ValueError('校验期间数据库已变化')
        manifest = dict(schema=1,sqlite_sha256=stamp,csv_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                        rows=len(rows),original_sources=source,levels=levels)
        info = Path(tmp)/'技能参数索引85.json'
        info.write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':')),encoding='utf8')
        os.replace(file,target)
        os.replace(info,folder/info.name)
    return len(rows)

def install_snapshot(stage,out):
    """Publish a validated export, keeping the previous snapshot intact on a failed replace."""
    import shutil
    stage,out=Path(stage),Path(out)
    db='国服技能.sqlite'
    index='技能参数索引85.json'
    names=sorted(p.name for p in stage.glob('*.csv'))+[index]
    info=json.loads((stage/index).read_text(encoding='utf8'))
    for key,name in [('sqlite_sha256',db),('csv_sha256',CSV_NAME)]:
        if info[key]!=hashlib.sha256((stage/name).read_bytes()).hexdigest():
            raise ValueError('待发布资料与索引不一致')
    if (out/db).exists():
        backup='上次备份.sqlite'
        shutil.copyfile(out/db,stage/backup)
        names.append(backup)
    names.append(db)
    with tempfile.TemporaryDirectory(dir=out) as d:
        saved=Path(d)
        for name in names:
            if (out/name).exists():shutil.copyfile(out/name,saved/name)
        done=[]
        try:
            for name in names:
                os.replace(stage/name,out/name)
                done.append(name)
        except BaseException:
            for name in reversed(done):
                if (saved/name).exists():os.replace(saved/name,out/name)
                else:os.replace(out/name,stage/name)
            raise

def check_version(folder):
    """Check local export consistency without claiming that it matches any installed client."""
    folder=Path(folder)
    files=(folder/'国服技能.sqlite',folder/CSV_NAME,folder/'技能参数索引85.json')
    try:
        stamp=tuple((f.stat().st_mtime_ns,f.stat().st_size) for f in files)
        return _check_files(files,stamp)
    except (OSError,ValueError,KeyError,TypeError):
        return '资料索引未就绪，沿用已有方案'

@lru_cache(maxsize=4)
def _check_files(files,stamp):
    db,table,index=files
    info=json.loads(index.read_text(encoding='utf8'))
    if any(info[k]!=hashlib.sha256(f.read_bytes()).hexdigest()
           for k,f in [('sqlite_sha256',db),('csv_sha256',table)]):
        return '技能资料导出版本不一致，保留已有值'
    return ''

def inspect_draft(a):
    import tkinter as tk
    from tkinter import ttk
    import 数据与分析.国服数据 as cn_data
    from 界面组件.界面公共组件 import C
    ed = a._sk_ed[a._sk_mode]
    ref = ed.get('cn')
    w = tk.Toplevel(a.root)
    w.title('技能参数 · 来源与当前编辑值')
    w.configure(bg=C['card'])
    w.transient(a.root)
    draft = {k:v.get() for k,v in a.sk_vars.items()}
    name = draft.get('name') or '未选择技能'
    body = '尚未关联技能库，请先选中清单中的技能。'
    row = None
    role = str(getattr(a,'profile','') or '未知角色')
    if ref and name==ref[2]:
        try:
            with closing(cn_data.connect()) as db:
                row = db.execute('SELECT d.*,s.metadata FROM skill_data d JOIN skills s USING(id) WHERE d.id=? AND d.lv=?',ref[:2]).fetchone()
                if row:
                    body = describe(row,draft)+'\n\n来源    '+row['source']+'    Lv.'+str(row['lv'])
        except sqlite3.Error:
            body = '技能库暂不可读，已保留编辑值。'
    tk.Label(w,text=name,fg=C['cyan'],bg=C['card'],font=('Microsoft YaHei UI',13,'bold')).pack(anchor='w',padx=20,pady=12)
    tk.Label(w,text=body,justify='left',fg=C['fg'],bg=C['card'],anchor='w',wraplength=480).pack(anchor='w',padx=20)
    tk.Label(w,text='编辑值尚未应用。等待为按键策略，填 0 不代表技能没有后摇。',fg=C['muted'],bg=C['card']).pack(padx=20,pady=12)
    if row is not None:
        from 数据与分析.人工观察 import open_samples
        ttk.Button(w,text='武器目录与实测记录',command=lambda:open_samples(w,dict(row),role,cn_data.DB.parent)).pack(side='left',padx=20,pady=12)
    ttk.Button(w,text='返回编辑',command=w.destroy).pack(anchor='e',padx=20,pady=12)
    return w
