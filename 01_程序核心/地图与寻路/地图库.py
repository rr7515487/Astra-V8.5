"""地图数据保存常用地图，地图库保留独立的区域导入版本。"""
from 配置与维护 import 目录布局 as _layout
import json
import os
from pathlib import Path

def data_dir(app_dir):
    d=_layout.locate(Path(app_dir)/"地图数据")
    d.mkdir(exist_ok=True)
    return str(d)

def resolve_map(app_dir, value):
    """只重定向已迁移的旧根目录地图，不改外部路径和显式地图库路径。"""
    if not value:
        return value
    base=Path(app_dir).absolute()
    p=_layout.locate(base/value)
    if p.parent==base and p.suffix==".json" and p.stem.isdecimal() and not p.exists():
        new=Path("地图数据")/p.name
        if (_layout.locate(base/new)).is_file():
            return str(new)
    return value

def primary_dir(app_dir, name):
    if Path(name).name!=name or not Path(name).stem.isdecimal() or Path(name).suffix!=".json":
        raise ValueError("地图文件名无效")
    return app_dir if (_layout.locate(Path(app_dir)/name)).is_file() else data_dir(app_dir)

def used_maps(cfg):
    ids={"101030110","101030111","101030112","105090311","105090312","211040200"}
    for item in [cfg,*((cfg.get("PLANS") or {}).values())]:
        m=Path(str(item.get("MAP_JSON") or ""))
        if m.suffix==".json" and m.stem.isdecimal():
            ids.add(m.stem)
    return ids

def migrate_root(app_dir,cfg):
    """仅移动确认有效且无同名冲突的旧地图。"""
    count=0
    folder=Path(data_dir(app_dir))
    for p in Path(app_dir).glob("*.json"):
        dst=folder/p.name
        if not p.stem.isdecimal() or p.is_symlink() or dst.exists():
            continue
        try:
            d=json.loads(p.read_bytes())
            if not isinstance(d,dict) or not {"footholds","miniMap"}<=d.keys():
                continue
            if str(d.get("mapId",d.get("id",p.stem))).lstrip("0")!=p.stem.lstrip("0"):
                continue
            p.rename(dst)
            count+=1
        except (OSError,ValueError):
            continue
    return count

def lib_dir(app_dir):
    d = _layout.locate(os.path.join(app_dir, "地图库"))
    os.makedirs(_layout.locate(d), exist_ok=True)
    return d


def lib_maps(app_dir):
    """地图库里的地图：[(档名, 街名, 地图名)]。"""
    lib = lib_dir(app_dir)
    out = []
    for fn in sorted(os.listdir(_layout.locate(lib)), key=lambda n: (len(n), n)):
        if fn.endswith(".json") and fn[:-5].isdigit():
            st = nm = ""
            try:
                with open(os.path.join(lib, fn), encoding="utf-8") as f:
                    d = json.load(f)
                st, nm = d.get("streetName", ""), d.get("name", "")
            except Exception:
                pass
            out.append((fn, st, nm))
    return out


def use_from_lib(app_dir, fn, choose=None):
    """直接读取地图库版本；有不同的常用地图同名版本时由用户明确选择。"""
    import filecmp
    if not fn.endswith(".json") or not fn[:-5].isdigit():
        raise ValueError("地图文件名无效")
    src = os.path.join(lib_dir(app_dir), fn)
    dst = os.path.join(primary_dir(app_dir,fn), fn)
    if not os.path.isfile(_layout.locate(src)):
        raise FileNotFoundError(src)
    if os.path.isfile(_layout.locate(dst)) and not filecmp.cmp(src, dst, shallow=False):
        if choose is None:
            raise ValueError("同名地图存在不同版本，需明确选择来源")
        use_library = choose(fn)
        if use_library is None:
            return None
        if not use_library:
            return _layout.relative(dst, app_dir)
    return _layout.relative(src, app_dir)


def unreachable(app_dir, fn, limit=3):
    """这张图有哪些平台到不了（选用时提醒用）。回传 (总组数, 例子清单)。"""
    import 战斗与巡逻.核心运行 as bot
    from 地图与寻路.地图数据 import MapData
    from 地图与寻路.寻路层 import NavGraph
    md = MapData(_layout.locate(os.path.join(app_dir, fn)))
    g = NavGraph(md, bot.physics(), bot.EXIT_ABOVE)
    ids = [p.id for p in md.platforms]
    bad = set()
    for b in ids:                                     # 只看『从每个平台能不能到 b』的代表：P1 出发 + 回到 P1
        if b != ids[0] and g.path(("P", ids[0]), b) is None:
            bad.add(b)
    return len(bad), sorted(bad)[:limit]
