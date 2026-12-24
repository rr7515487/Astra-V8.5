"""Unity 经典服地图 WZJS 解码器。

只依赖 UnityPy 读取 bundle；不调用闭源套件。
已验证：地图 40000 解出 95 段 foothold，与套件的 foothold_count 一致。
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np

log = logging.getLogger("maple_auto.wzjs")

MAGIC = b"WZJS"
NODE_SIZE = 32


def _find_runs(raw: bytes, min_len: int = 20, max_val: int = 200000):
    arr = np.frombuffer(raw[:len(raw) // 4 * 4], dtype="<i4")
    runs = []
    i = 0
    n = len(arr)
    while i < n - min_len:
        if 0 <= int(arr[i]) < max_val:
            j = i + 1
            while j < n and 0 <= int(arr[j]) < max_val and int(arr[j]) >= int(arr[j - 1]):
                j += 1
            if j - i >= min_len:
                runs.append((i * 4, j - i, arr[i:j].astype(np.int64)))
                i = j
            else:
                i += 1
        else:
            i += 1
    return runs


def _pool_base(raw: bytes, table_off: int, offsets: np.ndarray,
               hint: Optional[bytes] = None, exact: bool = False) -> int:
    approx = table_off - int(offsets[-1])
    best, best_score = approx, -1.0
    for delta in range(-12, 13):
        base = approx + delta
        if base < 0 or base >= len(raw):
            continue
        blob = raw[base:base + int(offsets[-1])]
        if hint and hint not in blob:
            continue
        score = sum(1 for b in blob if 32 <= b < 127 or b == 0) / max(1, len(blob))
        if hint:
            pieces = [raw[base + int(offsets[i]):base + int(offsets[i + 1])]
                      for i in range(len(offsets) - 1)]
            if exact:
                score += 5.0 * sum(1 for p in pieces if p.startswith(hint))
            else:
                score += 1.0 if hint in blob else 0.0
        if score > best_score:
            best, best_score = base, score
    return best


def _decode_pool(raw: bytes, table_off: int, offsets: np.ndarray,
                 hint: Optional[bytes] = None,
                 exact: bool = False) -> tuple[int, list[bytes]]:
    base = _pool_base(raw, table_off, offsets, hint, exact)
    out = []
    for i in range(len(offsets) - 1):
        s, e = int(offsets[i]), int(offsets[i + 1])
        out.append(raw[base + s:base + e])
    return base, out


class WzjsMap:
    def __init__(self, raw: bytes, name: str = ""):
        self.raw = raw
        self.map_name = name
        self.magic_at = raw.find(MAGIC)
        if self.magic_at < 0:
            raise ValueError("不是 WZJS 数据")
        self.version = int.from_bytes(raw[self.magic_at + 4:self.magic_at + 8], "little")

        self.node_start = self.magic_at + 8
        self.node_count = int.from_bytes(raw[self.node_start + 6 * 4:self.node_start + 7 * 4],
                                         "little", signed=True)
        if not (10 <= self.node_count <= 100000):
            raise ValueError(f"节点数无效：{self.node_count}")
        self.node_end = self.node_start + self.node_count * NODE_SIZE
        self.value_base = self.node_end
        self.nodes = np.frombuffer(raw[self.node_start:self.node_end],
                                   dtype="<i4").reshape(-1, 8)

        runs = _find_runs(raw)
        # 名称表：300~400 项且池内含 foothold
        self.name_table_off = None
        self.names: list[str] = []
        for off, ln, offsets in runs:
            if 200 <= ln <= 900:
                base, pool = _decode_pool(raw, off, offsets, b"foothold", exact=True)
                decoded = [p.decode("utf-8", "replace") for p in pool]
                if "foothold" in decoded and "x1" in decoded:
                    self.name_table_off = off
                    self.names = decoded
                    break
        # 路径表：长度接近节点数
        self.path_table_off = None
        self.paths: list[str] = []
        for off, ln, offsets in runs:
            if abs(ln - (self.node_count + 2)) <= 4 and ln > 100:
                base, pool = _decode_pool(raw, off, offsets, b"foothold/", exact=True)
                decoded = [p.decode("utf-8", "replace") for p in pool]
                if any(p.startswith("foothold/") for p in decoded):
                    self.path_table_off = off
                    self.paths = decoded
                    break
        # 字符串表：尾部，通常 20~100 项
        self.str_table_off = None
        self.strings: list[str] = []
        for off, ln, offsets in reversed(runs):
            if 10 <= ln <= 200 and off > self.node_end:
                base, pool = _decode_pool(raw, off, offsets, b"Bgm", exact=True)
                if not any(p.startswith(b"Bgm") for p in pool):
                    base, pool = _decode_pool(raw, off, offsets)
                if any(len(p) and all(32 <= b < 127 for b in p) for p in pool[:8]):
                    self.str_table_off = off
                    self.strings = [p.decode("utf-8", "replace") for p in pool]
                    break

        # 少数地图的名称池带一个前导空串（如 50000），节点里的
        # name_idx 仍按“无空串”的旧表编号；这里做一次整体偏移。
        self._name_shift = (
            1 if len(self.names) >= 2 and self.names[0] == "" and self.names[1] == self.map_name
            else 0
        )
        self._by_name = {}
        for i, row in enumerate(self.nodes):
            self._by_name.setdefault(int(row[1]), []).append(i)

    # ---- 基础读取 ----
    def value(self, vi: int) -> int:
        vi = int(vi)
        if vi < 0:
            return 0
        pos = self.value_base + vi * 4
        if pos + 4 > len(self.raw):
            return 0
        return int.from_bytes(self.raw[pos:pos + 4], "little", signed=True)

    def string(self, vi: int) -> str:
        vi = int(vi)
        if 0 <= vi < len(self.strings):
            return self.strings[vi]
        return ""

    def name(self, idx: int) -> str:
        idx = int(idx) + getattr(self, "_name_shift", 0)
        return self.names[idx] if 0 <= idx < len(self.names) else f"name_{idx}"

    def foothold_expected(self) -> int:
        return sum(1 for p in self.paths if p.startswith("foothold/") and p.endswith("/x1"))

    def indices_by_name(self, name: str) -> list[int]:
        return [i for i in range(self.node_count)
                if self.name(int(self.nodes[i, 1])) == name]

    def node_values(self, node_idx: int) -> dict[str, tuple[int, int]]:
        """返回该节点下所有叶子字段 -> (type, value_idx)。"""
        row = self.nodes[node_idx]
        first, count = int(row[3]), int(row[4])
        out = {}
        for k in range(first, first + count):
            if not (0 <= k < self.node_count):
                continue
            child = self.nodes[k]
            nm = self.name(int(child[1]))
            out[nm] = (int(child[0]), int(child[2]))
        return out

    # ---- 具体实体 ----
    def footholds(self, expected: Optional[int] = None) -> list[dict]:
        from wzjs_footholds import footholds_auto
        return footholds_auto(self, expected or self.foothold_expected() or None)

    def portals(self) -> list[dict]:
        out = []
        seen = set()
        for par in range(self.node_count):
            vals = self.node_values(par)
            if "x" not in vals:
                continue
            ykey = next((k for k in ("y", "l2", "l1", "l0") if k in vals), None)
            namekey = next((k for k in ("portal", "pn") if k in vals), None)
            if ykey is None or namekey is None:
                continue
            def sval(key):
                if key not in vals:
                    return ""
                typ, vi = vals[key]
                return self.string(vi) if typ == 11 else self.value(vi)
            def ival(key, default=0):
                if key not in vals:
                    return default
                typ, vi = vals[key]
                return self.value(vi) if typ != 11 else default
            pn = sval(namekey)
            pt = ival("pt", ival("pn"))
            tm = ival("tm", ival("pt"))
            tn = sval("tn") or sval("tm")
            x, y = self.value(vals["x"][1]), self.value(vals[ykey][1])
            key = (x, y, str(pn))
            if key in seen:
                continue
            seen.add(key)
            out.append({"x": x, "y": y, "pn": pn, "pt": pt, "tm": tm, "tn": tn})
        return out

    def ladders(self) -> list[dict]:
        out = []
        fields = {"x", "y1", "y2", "l", "page", "uf"}
        for par in self.indices_by_name("ladderRope"):
            row = self.nodes[par]
            first, count = int(row[3]), int(row[4])
            for k in range(first, first + count):
                vals = self.node_values(k)
                if not fields.issubset(vals):
                    continue
                out.append({
                    "x": self.value(vals["x"][1]),
                    "y1": self.value(vals["y1"][1]),
                    "y2": self.value(vals["y2"][1]),
                    "l": self.value(vals["l"][1]),
                    "page": self.value(vals["page"][1]),
                    "uf": self.value(vals["uf"][1]),
                })
        return out

    def info(self) -> dict:
        # info 节点的 name 索引为 2（完整名称表含 map id 与 "0"）
        out = {}
        for par in self.indices_by_name("info"):
            vals = self.node_values(par)
            for k, v in vals.items():
                typ, vi = v
                out[k] = self.string(vi) if typ == 11 else self.value(vi)
        return out

    def minimap(self) -> dict:
        out = {}
        for par in self.indices_by_name("miniMap"):
            vals = self.node_values(par)
            for k, v in vals.items():
                typ, vi = v
                out[k] = self.string(vi) if typ == 11 else self.value(vi)
        return out

    def summary(self) -> dict:
        return {
            "name": self.map_name,
            "version": self.version,
            "nodes": self.node_count,
            "names": len(self.names),
            "paths": len(self.paths),
            "strings": len(self.strings),
            "footholds": len(self.footholds()),
            "portals": len(self.portals()),
            "ladders": len(self.ladders()),
        }
