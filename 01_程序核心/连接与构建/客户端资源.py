# -*- coding: utf-8 -*-
"""
直接读官方怀旧服（Unity 版）客户端里的地图资料（只读）。
地图存在 StreamingAssets/aa/w/json_*.bundle 里，每张地图是一个 MonoBehaviour，内容是 WZJS 二进位树：
  节点表（每个 32 bytes：种类、名称、值索引、第一个子节点、子节点数、父节点、路径、排序索引）
  + 各型别的值池 + 名称字串表 + 路径字串表 + 字串值表。
解出来变成跟 WZ .img 一样的巢状 dict，再转成视觉系的地图格式（和 mxd_import 一样）。
"""
from 配置与维护 import 目录布局 as _layout
import glob
import os
import struct

from 连接与构建.资源包解析 import read_bundle

KIND_DIR, KIND_STR = 2, 11
_POOL_FMT = {4: "h", 5: "H", 6: "i", 7: "q", 8: "f", 9: "d"}     # 种类 → 值池的格式（种类 4~13 各一个池）


def _strings(w, n, data_off, offs_off):
    offs = struct.unpack_from("<%di" % (n + 1), w, offs_off)
    return [w[data_off + offs[i]:data_off + offs[i + 1]].decode("utf-8", "replace") for i in range(n)]


def parse_wzjs(w):
    """WZJS 资料（从 'WZJS' 开始，配上前面的标头）→ 巢状 dict。w：从 MonoBehaviour 名称之后到结尾的 bytes。"""
    i = w.find(b"WZJS")
    if i < 0:
        raise ValueError("没有 WZJS 资料")
    hdr = struct.unpack_from("<36i", w, i - 144)
    body = w[i:]
    n_node, node_off = hdr[0], hdr[1]
    pools = {}
    for k in range(10):                                       # 种类 4~13 的值池 (位置, 个数)
        off, cnt = hdr[5 + 2 * k], hdr[6 + 2 * k]
        pools[4 + k] = (cnt, off)
    n_name, name_d, name_o = hdr[26], hdr[27], hdr[28]
    n_str, str_d, str_o = hdr[32], hdr[33], hdr[34]
    names = _strings(body, n_name, name_d, name_o)
    svals = _strings(body, n_str, str_d, str_o) if n_str > 0 else []
    recs = [struct.unpack_from("<8i", body, node_off + 32 * j) for j in range(n_node)]

    def value(kind, idx):
        if kind == KIND_STR:
            return svals[idx] if 0 <= idx < len(svals) else ""
        fmt = _POOL_FMT.get(kind)
        if fmt is None or idx < 0:
            return None
        cnt, off = pools[kind]
        if idx >= cnt:
            return None
        return struct.unpack_from("<" + fmt, body, off + struct.calcsize(fmt) * idx)[0]

    def build(j):
        kind, nm, vi, first, cnt = recs[j][:5]
        if kind == KIND_DIR:
            return {names[recs[c][1]]: build(c) for c in range(first, first + cnt)} if first >= 0 else {}
        if kind == 14:                                          # 向量（lt / rb / origin）：浮点池里连续两个
            cnt, off = pools[8]
            try:
                x, y = struct.unpack_from("<ff", body, off + 8 * vi)
                return (int(round(x)), int(round(y)))
            except struct.error:
                return None
        if kind == 18:                                          # 图片（小地图原图在别的包，这里不读）
            return {"_canvas": True}
        return value(kind, vi)

    return build(0)


def find_bundles(client_root):
    """官方客户端资料夹（D:\\MXD 或里面的 mxdclassic）→ json_*.bundle 清单（小的在前）。"""
    pats = [os.path.join(client_root, "mxdclassic", "Maplestory_Classic_Data", "StreamingAssets", "aa", "w"),
            os.path.join(client_root, "Maplestory_Classic_Data", "StreamingAssets", "aa", "w"),
            os.path.join(client_root, "StreamingAssets", "aa", "w"), client_root]
    for d in pats:
        fs = glob.glob(os.path.join(d, "json_*.bundle"))
        if fs:
            return sorted(fs, key=os.path.getsize)
    return []


def _objects(sf):
    """序列化档里的 MonoBehaviour：产生 (名称, 名称之后的 bytes 起点, 物件 bytes)。"""
    p = 48
    p = sf.index(b"\0", p) + 1 + 5
    data_off = struct.unpack_from(">Q", sf, 32)[0]
    n_types = struct.unpack_from("<i", sf, p)[0]
    p += 4
    for _ in range(n_types):
        cid = struct.unpack_from("<i", sf, p)[0]
        p += 7 + (16 if cid == 114 else 0) + 16
    n = struct.unpack_from("<i", sf, p)[0]
    p += 4
    for _ in range(n):
        p = (p + 3) // 4 * 4
        _, off, size, _ = struct.unpack_from("<qQIi", sf, p)
        p += 24
        o = data_off + off
        nl = struct.unpack_from("<i", sf, o + 28)[0]
        if not 0 < nl < 128:
            continue
        name = sf[o + 32:o + 32 + nl].decode("utf-8", "replace")
        yield name, sf[o:o + size]


class MapStore:
    """官方客户端的地图：先找出放地图的资源包，读进记忆体（58MB 左右，约 5 秒）。"""

    def __init__(self, client_root, log=print):
        self.blobs = {}
        for path in find_bundles(client_root):
            if os.path.getsize(_layout.locate(path)) > 120 * 1024 * 1024:    # 太大的是别的资料（物品/技能），跳过
                continue
            try:
                nodes = read_bundle(path)
            except Exception as e:
                log(f"   ⚠ 读不了 {os.path.basename(path)}：{e}")
                continue
            found = {}
            for sf in nodes.values():
                try:
                    for name, blob in _objects(sf):
                        if name.isdigit() and len(name) == 9 and b"WZJS" in blob[:400]:
                            found[name] = blob
                except Exception:
                    continue
            if len(found) > 100:                              # 这个包就是地图包
                self.blobs = found
                self.bundle = path
                break

    def ids(self):
        return sorted(self.blobs, key=int)

    def tree(self, mid):
        b = self.blobs.get(str(mid).zfill(9))
        return None if b is None else parse_wzjs(b)


def to_mxd_dict(mid, m):
    """WZ 树 → 跟 maps_json.zip 一样的栏位（给 mxd_import.convert() 用）。"""
    def _i(v, d=0):
        try:
            return int(v)
        except (TypeError, ValueError):
            return d
    info = m.get("info") or {}
    fhs = {}
    for layer, groups in (m.get("foothold") or {}).items():
        for gid, segs in (groups or {}).items():
            for fid, f in (segs or {}).items():
                if isinstance(f, dict):
                    fhs[str(fid)] = {"id": _i(fid), "next": _i(f.get("next")), "prev": _i(f.get("prev")),
                                     "piece": _i(f.get("piece")), "x1": _i(f.get("x1")), "x2": _i(f.get("x2")),
                                     "y1": _i(f.get("y1")), "y2": _i(f.get("y2")),
                                     "layerId": _i(layer), "groupId": _i(gid)}
    lr = [{"id": _i(k), "x": _i(l.get("x")), "y1": _i(l.get("y1")), "y2": _i(l.get("y2")),
           "isLadder": bool(_i(l.get("l"))), "page": _i(l.get("page")), "uf": _i(l.get("uf"))}
          for k, l in sorted((m.get("ladderRope") or {}).items(), key=lambda kv: _i(kv[0])) if isinstance(l, dict)]
    portals = [{"index": _i(k), "portalName": p.get("pn", ""), "toName": p.get("tn", ""), "type": _i(p.get("pt")),
                "toMap": _i(p.get("tm")), "x": _i(p.get("x")), "y": _i(p.get("y"))}
               for k, p in sorted((m.get("portal") or {}).items(), key=lambda kv: _i(kv[0])) if isinstance(p, dict)]
    mobs, npcs = [], []
    for k, l in sorted((m.get("life") or {}).items(), key=lambda kv: _i(kv[0])):
        if not isinstance(l, dict):
            continue
        e = {"index": _i(k), "id": _i(l.get("id")), "x": _i(l.get("x")), "y": _i(l.get("y")),
             "footholdId": _i(l.get("fh")), "walkAreaX1": _i(l.get("rx0")), "walkAreaX2": _i(l.get("rx1")),
             "hidden": bool(_i(l.get("hide"))), "flip": bool(_i(l.get("f"))), "mobTime": _i(l.get("mobTime")),
             "_raw": {"cy": _i(l.get("cy", l.get("y")))}}
        if l.get("type") == "m":
            mobs.append(e)
        elif l.get("type") == "n":
            npcs.append(e)
    mm = m.get("miniMap") or {}
    mini = {"centerX": _i(mm.get("centerX")), "centerY": _i(mm.get("centerY")), "width": _i(mm.get("width")),
            "height": _i(mm.get("height")), "magnification": _i(mm.get("mag"))} if mm else {}
    return {"mapId": int(mid), "source": {"format": "MapleStory Classic WZJS（官方客户端直读）"},
            "mapInfo": {k: v for k, v in info.items() if not isinstance(v, dict)},
            "backgroundMusic": info.get("bgm", ""), "returnMap": _i(info.get("returnMap")),
            "isTown": bool(_i(info.get("town"))), "mapMark": info.get("mapMark", ""),
            "mobRate": info.get("mobRate", 1.0), "miniMap": mini, "footholds": fhs, "ladderRopes": lr,
            "portals": portals, "npcs": npcs, "mobs": mobs}
