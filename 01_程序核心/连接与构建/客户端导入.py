# -*- coding: utf-8 -*-
"""
汇入 MXD（Unity 怀旧客户端）汇出的地图 JSON（maps_json.zip 或解压后的资料夹）。
格式：{"mapId", "mapInfo", "miniMap", "footholds", "ladderRopes", "portals", "mobs", ...}
转成视觉系用的格式；小地图原图、中文名如果北斗客户端里有，就顺便补上。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import json
import os
import zipfile


def _i(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


class MxdSource:
    def __init__(self, path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if path.lower().endswith(".zip") else None
        if self.zip:
            self.names = {os.path.basename(n)[:-5]: n for n in self.zip.namelist() if n.endswith(".json")}
        else:
            self.names = {}
            for root, _, files in os.walk(path):
                for fn in files:
                    if fn.endswith(".json"):
                        self.names[fn[:-5]] = _layout.locate(os.path.join(root, fn))

    def ids(self):
        return sorted((k for k in self.names if k.isdigit()), key=int)

    def load(self, map_id):
        n = self.names.get(str(map_id))
        if n is None:
            return None
        if self.zip:
            return json.loads(self.zip.read(n).decode("utf-8"))
        with open(_layout.locate(n), encoding="utf-8") as f:
            return json.load(f)


def convert(src, client_dir=None):
    """MXD 地图 dict → 视觉系地图 dict。"""
    mid = _i(src.get("mapId", src.get("id")))
    info = src.get("mapInfo") or {}
    mm = dict(src.get("miniMap") or {})
    if "magnification" not in mm and "mag" in mm:
        mm["magnification"] = mm["mag"]
    street = name = ""
    mob_cn = {}
    canvas_note = "无原图（用尺寸推算，能正常定位）"
    if client_dir and os.path.isdir(os.path.join(client_dir, "Data")):
        try:
            from 连接与构建.资源导出 import export_map, map_names, mob_names
            street, name = map_names(client_dir).get(mid, ("", ""))
            mob_cn = mob_names(client_dir)
            try:
                bd = export_map(client_dir, mid)
                bm = bd.get("miniMap") or {}
                same = all(bm.get(k) == mm.get(k) for k in ("width", "height", "centerX", "centerY"))
                if bm.get("canvas") and same:          # 只有尺寸、中心都跟官方一样才借用（只是画面，不影响座标）
                    mm["canvas"] = bm["canvas"]
                    canvas_note = "小地图原图取自北斗客户端（尺寸跟官方一致）"
            except Exception:
                pass
        except Exception:
            pass
    mobs = []
    for m in src.get("mobs") or []:
        raw = m.get("_raw") or {}
        e = {k: v for k, v in m.items() if k != "_raw"}
        e["id"] = _i(e.get("id"))
        e["y"] = _i(raw.get("cy", e.get("y")))          # 站在地上的高度
        if mob_cn.get(e["id"]):
            e["name"] = mob_cn[e["id"]]
        mobs.append(e)
    strip = lambda lst: [{k: v for k, v in x.items() if k != "_raw"} for x in (lst or [])]
    L, T = _i(info.get("VRLeft")), _i(info.get("VRTop"))
    R, B = _i(info.get("VRRight")), _i(info.get("VRBottom"))
    if not (R - L) or not (B - T):
        fh = list((src.get("footholds") or {}).values())
        xs = [v for f in fh for v in (f["x1"], f["x2"])] or [0]
        ys = [v for f in fh for v in (f["y1"], f["y2"])] or [0]
        L, R, T, B = min(xs), max(xs), min(ys) - 250, max(ys) + 100
    out = {"id": mid, "name": name, "streetName": street, "source": "mxd", "canvasNote": canvas_note,
           "backgroundMusic": src.get("backgroundMusic", ""), "returnMap": src.get("returnMap"),
           "isTown": src.get("isTown", False), "mapMark": src.get("mapMark", ""), "mobRate": src.get("mobRate", 1.0),
           "miniMap": mm, "footholds": src.get("footholds") or {}, "ladderRopes": strip(src.get("ladderRopes")),
           "portals": strip(src.get("portals")), "npcs": strip(src.get("npcs")), "mobs": mobs,
           "vrBounds": {"x": L, "y": T, "width": R - L, "height": B - T, "left": L, "top": T, "right": R, "bottom": B}}
    return out


def regions(src_path, client_dir=None):
    """MXD 包里有哪些区域：[(区域代号, 名称, 张数, 有怪的张数)]。"""
    import collections
    from 地图与寻路.地图区域 import region_of, region_name
    s = MxdSource(src_path)
    names = {}
    if client_dir:
        try:
            from 连接与构建.资源导出 import map_names
            names = map_names(client_dir)
        except Exception:
            names = {}
    groups = collections.defaultdict(list)
    for mid in s.ids():
        if len(mid) >= 9:
            groups[region_of(mid)].append(mid)
    out = []
    for key, ids in sorted(groups.items()):
        streets, n_mob = [], 0
        for mid in ids:
            try:
                d = s.load(mid) or {}
            except Exception:
                continue
            if d.get("mobs"):
                n_mob += 1
            st = (names.get(int(mid)) or ("", ""))[0]
            streets.append(st or (d.get("mapInfo") or {}).get("mapMark") or "")
        out.append((key, region_name(key, streets), len(ids), n_mob))
    return out


def region_ids(src_path, key, only_mobs=True):
    from 地图与寻路.地图区域 import region_of
    s = MxdSource(src_path)
    out = []
    for mid in s.ids():
        if len(mid) >= 9 and region_of(mid) == key:
            if only_mobs:
                try:
                    if not (s.load(mid) or {}).get("mobs"):
                        continue
                except Exception:
                    continue
            out.append(mid)
    return out


def import_maps(src_path, ids, out_dir=".", client_dir=None, *, confirm=None):
    from 地图与寻路.地图数据 import MapData
    from 配置与维护.资源安全 import commit_map
    s = MxdSource(src_path)
    done, missing = [], []
    for mid in ids:
        d = s.load(mid)
        if d is None:
            missing.append(str(mid))
            continue
        out = convert(d, client_dir)
        verdict=commit_map(out_dir,mid,out,MapData,confirm or (lambda _mid:False))
        if verdict=="cancel":
            raise FileExistsError("不同内容的同名地图未获准替换，保留原图："+str(mid))
        done.append((str(mid), out))
    return done, missing


if __name__ == "__main__":
    import sys
    done, miss = import_maps(sys.argv[1], sys.argv[2].split(","), sys.argv[3] if len(sys.argv) > 3 else ".",
                             sys.argv[4] if len(sys.argv) > 4 else None,
                             confirm=lambda mid: sys.stdin.isatty() and input(f"备份后替换 {mid}.json？输入 YES 确认：").strip()=="YES")
    for mid, o in done:
        print(mid, o["streetName"], o["name"], len(o["footholds"]), "fh", len(o["ladderRopes"]), "ladders",
              sorted({(m["id"], m.get("name", "")) for m in o["mobs"]}), o["canvasNote"])
    print("missing:", miss)
