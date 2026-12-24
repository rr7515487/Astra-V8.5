"""本地只读体检与可归档文件预览；不删除、不移动、不连接外部服务。"""
from 配置与维护 import 目录布局 as _layout
import json,math,re,shutil,sqlite3,stat,statistics,time
from importlib.util import find_spec
from pathlib import Path

_SESSION=r"\d{8}_\d{6}_[a-f0-9]{6}"
_LOG=r"\d{8}_\d{6}"
_REPORT=re.compile(_SESSION+r"\.(jsonl|json|txt)$")
_RUNLOG=re.compile(r"(运行日志_|按键明细_)"+_LOG+r"\.(log|txt)$")
_VIDEO=re.compile(r"(录影|全程录影|挂机录影|测试录影|测谎录影|录屏|挂机录像|测试录像)_"+_LOG+r"(?:_\d+)?\.mp4$")
_SHOT_DIR=re.compile(r"截图_"+_LOG+r"$")
_SHOT=re.compile(r"\d{6}_.+\.jpg$")
_ZONES=(
    ('运行分析',_REPORT,'运行报告'),
    ('日志',_RUNLOG,'日志'),
    ('日志',_VIDEO,'录屏'),
    ('掉落截图/地图模板',re.compile(r'\d{17,20}_\d+_P\d+_[\d.]+_模板.*\.png$'),'掉落模板截图'),
)
DBS=(('掉落','astra_drops.sqlite',{'maps','life','rewards','items','icons'}),
     ('技能','国服资料库/国服技能.sqlite',{'skills','levels','physics'}))

def _info(path,folder=False):
    try:
        st=path.lstat()
        mode=stat.S_ISDIR if folder else stat.S_ISREG
        if not mode(st.st_mode) or path.is_symlink() or getattr(st,'st_file_attributes',0)&0x400:return None
        if not folder and st.st_nlink!=1:return None
        return st
    except OSError:return None

def _scan(folder):
    if _info(folder,True):
        try:yield from folder.iterdir()
        except OSError:return

def archive_preview(root,*,days=30,now=None,keep=3,max_rows=100):
    """Preview only, preserving the newest group per kind even if all are old."""
    root=Path(root).resolve()
    now=time.time() if now is None else now
    older=now-max(7,min(365,days))*86400
    generated={}
    def add(child,kind,group):
        st=_info(child)
        if st is not None:generated.setdefault((kind,group),[]).append(((Path(_layout.logical(child)).as_posix() if root==_layout.CORE and _layout.CLASSIFIED else child.relative_to(root).as_posix()),st.st_mtime,st.st_size))
    for folder,pattern,kind in _ZONES:
        parts=Path(folder).parts
        if not all(_info(_layout.locate(root.joinpath(*parts[:i])),True) for i in range(1,len(parts)+1)):continue
        for child in _scan(_layout.locate(root/folder)):
            if pattern.fullmatch(child.name):add(child,kind,child.stem if kind!='日志' else child.stem.split('_',1)[-1])
    for child in _scan(_layout.locate(root/'日志')):
        if not _SHOT_DIR.fullmatch(child.name):continue
        for img in _scan(child):
            if _SHOT.fullmatch(img.name):add(img,'截图',child.name)
    result=[]
    for kind in sorted({key[0] for key in generated}):
        groups=[items for (k,g),items in generated.items() if k==kind]
        ordered=sorted(groups,key=lambda rows:max(t for _,t,_ in rows),reverse=True)
        for items in ordered[max(1,keep):]:
            if all(t<older for _,t,_ in items):
                result.extend((kind,*r) for r in items)
    result.sort(key=lambda row:(row[2],row[1]))
    return len(result),sum(row[3] for row in result),result[:max_rows]

def archive_text(root):
    size_count,total,rows=archive_preview(root)
    lines=[f"30 天前归档候选：{size_count} 个文件，{total/1048576:.1f} MB。",
           "每类至少保留最近 3 组；不扫描外部链接，不删除或移动任何文件。"]
    lines.extend(f"{kind}  {size/1048576:.1f} MB  {name}" for kind,name,_,size in rows)
    if size_count>len(rows):lines.append(f"这里只展示最早的 {len(rows)} 项。")
    return '\n'.join(lines)

def _within(root,relative):
    raw=_layout.locate(root/str(relative))
    limit=root
    if raw!=root/str(relative):
        limit=_layout.category(Path(relative).parts[0])
    p=raw.resolve()
    return p if p.is_relative_to(limit) and raw.absolute()==p else None

def _load(path,max_size=5_000_000):
    info=_info(path)
    if info is None or info.st_size>max_size:raise ValueError('不是有效的本地文件')
    return json.loads(path.read_text(encoding='utf-8-sig'))

def health(root,resources=()):
    from 配置与维护.配置存储 import read
    from 配置与维护.版本信息 import VERSION
    root=Path(root).resolve()
    rows=[f'{VERSION} · 本地只读体检（不抓图、不发按键、不连代理）']
    try:
        free=shutil.disk_usage(root).free/(1024**3)
        rows.append(f'项目所在盘可用 {free:.1f} GB'+(' · 请先人工归档旧记录' if free<5 else ''))
    except OSError:pass
    for name in ('cv2','numpy','PIL','tkinter','onnxruntime','mss','psutil'):
        try:ok=find_spec(name) is not None
        except (ImportError,ValueError):ok=False
        rows.append(('可用 ' if ok else '未检测到 ')+name+('（可选）' if name in ('onnxruntime','mss','psutil') else ''))
    try:
        cfg=read(_layout.locate(root/'config.json')) if _info(_layout.locate(root/'config.json')) else {}
        if not cfg:raise ValueError('缺少有效配置')
        for k in ('PLANS','PROFILES'):
            if any(not isinstance(v,dict) for v in cfg.get(k,{}).values()):
                raise ValueError(k+' 中存在非对象条目')
        rows.append('配置有效 · CFG_VER '+str(cfg.get('CFG_VER',0)))
    except (OSError,ValueError,TypeError) as exc:
        cfg={}
        rows.append('需检查配置 · '+str(exc))
    configured=cfg.get('MAP_JSON')
    if configured:
        try:
            from 地图与寻路.地图库 import resolve_map
            path=_within(root,resolve_map(root,configured))
            if path is None:raise ValueError('不读取项目外地图')
            from 地图与寻路.地图数据 import MapData
            obj=MapData(str(path))
            if not obj.platforms or len({p.id for p in obj.platforms})!=len(obj.platforms):
                raise ValueError('平台缺失或 ID 重复')
            rows.append(f'当前地图 {obj.id} · {len(obj.platforms)} 平台 / {len(obj.ladders)} 绳梯')
        except (OSError,ValueError,TypeError,KeyError,IndexError,OverflowError) as exc:rows.append('需检查地图 · '+str(exc))
    else:rows.append('未设置当前地图')
    for folder in ('地图数据','地图库'):
        checked=bad=0
        for p in _scan(_layout.locate(root/folder)):
            if p.suffix!='.json' or not p.stem.isdecimal():continue
            try:
                data=_load(p)
                if not isinstance(data,dict) or not all(isinstance(data.get(k),dict) and data[k] for k in ('miniMap','footholds')):
                    raise ValueError()
                checked+=1
            except (OSError,ValueError,TypeError):bad+=1
        rows.append(f'{folder}结构检查 · {checked} 可读 / {bad} 异常')
    for name,file,tables in DBS:
        try:
            ok=False
            p=_within(root,file)
            if p and _info(p):
                with sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True) as db:
                    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    ok=tables<=names and db.execute('PRAGMA quick_check(1)').fetchone()==('ok',)
            rows.append(f'{name}数据库 · '+('只读完整性检查通过' if ok else '缺失或结构异常'))
        except (sqlite3.Error,OSError) as exc:rows.append(f'{name}数据库需检查 · {exc}')
    try:
        data=_load(_layout.locate(root/'mobs')/'client'/'index.json') if _info(_layout.locate(root/'mobs'),True) and _info(_layout.locate(root/'mobs')/'client',True) else {}
        valid=sum(isinstance(k,str) and k.isdecimal() and isinstance(v,dict) for k,v in data.items()) if isinstance(data,dict) else 0
        rows.append(f'OpenCV 怪物索引 · {valid} 条结构有效' if valid else 'OpenCV 怪物索引缺失/无效')
    except (OSError,ValueError,TypeError):rows.append('OpenCV 怪物索引缺失/无效')
    model=cfg.get('YOLO_MODEL')
    if model:
        path=_within(root,model)
        st=_info(path) if path else None
        rows.append(f"YOLO 文件 · {'可读，未运行显卡推理' if st and st.st_size>0 else '缺失/在项目外'}")
    rss=[r['内存 MB'] for r in resources if isinstance(r,dict)
         and type(r.get('内存 MB')) in (int,float) and math.isfinite(r['内存 MB'])]
    if len(rss)>=10:
        n=max(3,len(rss)//4)
        delta=statistics.median(rss[-n:])-statistics.median(rss[:n])
        rows.append(f'本窗口内存 · {len(rss)} 个采样，当前 {rss[-1]:.0f} MB，分段中位数变化 {delta:+.0f} MB（不是长时泄漏结论）')
    else:rows.append('内存 · 未收集足够样本；需长时间运行才能判断')
    for key in ('线程数','整卡显存 MB','双机 RTT ms','距新帧 ms'):
        vals=[v[key] for v in resources if isinstance(v,dict) and type(v.get(key)) in (int,float) and math.isfinite(v[key])]
        if vals:
            rows.append(f'{key} · 当前 {vals[-1]:.1f} 中位数 {statistics.median(vals):.1f} 峰值 {max(vals):.1f}')
    return '\n'.join(rows)

_CATEGORY=(
    ('测谎提醒',('测谎','校验提示')),
    ('血蓝保护',('血量','低血','补血','蓝量','低蓝')),
    ('接管与焦点',('手动操作','手动接管','未在前台','失焦')),
    ('画面与连接',('断线','画面中断','过期','定位丢失','抓图','远端')),
    ('路线与动作',('抓到','掉到','卡住','走不动','寻路','飞过头','不够远')),
    ('补给与增益',('补给','增益','神圣祈祷')),
)
def shot_category(line):
    return next((label for label,cues in _CATEGORY if any(a in line for a in cues)),'其他运行异常')

def index_shot(folder,file,category):
    # Index metadata only; do not copy or read picture contents.
    if category not in {r[0] for r in _CATEGORY}|{'其他运行异常'}:raise ValueError('未知类型')
    name=Path(file).name
    if not _SHOT.fullmatch(name):raise ValueError('不是生成的截图文件')
    row=json.dumps(dict(类别=category,文件=name),ensure_ascii=False)
    with (Path(folder)/'分类索引.jsonl').open('a',encoding='utf8') as f:f.write(row+'\n')
