"""Read-only client audit. Deep inspection runs outside the UI process."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import hashlib,json,subprocess,sys,tempfile


def fingerprint(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()


def report(data):
    rows=[f"技能等级差异 {len(data['skills'])} 条 · 新增绳梯记录 {len(data['ropes'])} 条 · 其他地图差异 {len(data['geometry'])} 条",
          f"已解析 {data['count']} 条 WZJS · 怪物图集 {len(data['sheets'])} 个"]
    for key in ('skills','ropes','geometry'):
        rows.extend(str(row) for row in data[key][:12])
    unseen=sum(not m['folders'] for m in data['maps'].values())
    rows.append(f"未收录有怪地图 {unseen} 张 · 初筛候选 {len(data['candidates'])} 张（未验证可进入性）")
    for mid in data['candidates']:
        m=data['maps'][mid]
        rows.append(f"{mid}  {' / '.join(m['name'])}  {m['points']} 个怪物点")
    return '\n'.join(rows)


def audit(client,root,deep=False):
    folder=next((p for p in (Path(client)/'mxdclassic/Maplestory_Classic_Data/StreamingAssets/aa/w',
               Path(client)/'Maplestory_Classic_Data/StreamingAssets/aa/w',Path(client))
               if any(p.glob('json_*.bundle'))),None)
    if folder is None:return '未找到国服资源目录，请检查 MXD 客户端位置。'
    base=_layout.locate(Path(root)/'资源核对61')
    known=json.loads((base/'baseline.json').read_bytes())
    current={p.name:fingerprint(p) for p in folder.glob('*.bundle')}
    changes=sorted(k for k in set(known)|set(current) if known.get(k)!=current.get(k))
    title=f"只读检查 · {len(current)} 个资源包 · 与 6.1 基线差异 {len(changes)} 个"
    if changes:title+='\n'+'\n'.join(changes[:10])
    if deep:
        tool=Path.home()/'Desktop/视觉系/AstraAssets60/delta61.py'
        if not tool.is_file() or getattr(sys,'frozen',False):
            return title+'\n找不到独立检查工具或当前为打包版，请在桌面资源工具目录运行检查。'
        with tempfile.TemporaryDirectory() as tmp:
            r=subprocess.run([sys.executable,'-B',str(tool),str(Path(root).resolve()),str(folder.resolve()),tmp],
                 cwd=tool.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=420,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if r.returncode:return title+'\n深度检查未完成\n'+r.stdout.decode(errors='replace')[-420:]
            data=json.loads((Path(tmp)/'delta.json').read_bytes())
        return title+'\n本次深度核对\n'+report(data)
    if changes:return title+'\n请选择深度核对查看数据变化。'
    return title+'\n以下为交付时的核对记录，重新解析请选深度核对。\n'+report(json.loads((base/'verified.json').read_bytes()))
