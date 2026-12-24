"""按世界坐标范围自动判别字段的 foothold 解析器（替换固定字段名版本）。"""
from __future__ import annotations

from typing import Optional, Iterable


def footholds_auto(wz, expected: Optional[int] = None) -> list[dict]:
    """从 WZJS 节点里找出所有 foothold。

    不同地图序列化时字段顺序/字段名会变（40000 用 x1/y1/x2/y2，
    105040312 用 foothold/y1/x1/x2），因此用 info 的 VR 边界判定：
    - 两个值落在 [VRLeft, VRRight]  => x1, x2
    - 两个值落在 [VRTop, VRBottom]  => y1, y2
    - 其余小整数                    => prev, next
    """
    try:
        inf = wz.info()
        vl, vr = float(inf.get("VRLeft", 0)), float(inf.get("VRRight", 0))
        vt, vb = float(inf.get("VRTop", 0)), float(inf.get("VRBottom", 0))
        if not (vl < vr and vt < vb):
            raise ValueError
    except Exception:
        vl, vr, vt, vb = -1e9, 1e9, -1e9, 1e9

    def classify(vals: dict) -> Optional[dict]:
        def v(k):
            return wz.value(vals[k][1]) if k in vals else 0
        if all(k in vals for k in ("foothold", "y1", "x1", "x2", "prev", "y2")):
            xv = sorted([v("foothold"), v("y1")])
            return {"x1": xv[0], "y1": v("x1"), "x2": xv[1], "y2": v("x2"),
                    "prev": v("prev"), "next": v("y2")}
        if all(k in vals for k in ("x1", "y1", "x2", "y2")):
            xv = sorted([v("x1"), v("x2")])
            return {"x1": xv[0], "y1": v("y1"), "x2": xv[1], "y2": v("y2"),
                    "prev": v("prev"), "next": v("next")}
        items = [(k, wz.value(vi)) for k, (typ, vi) in vals.items()]
        xs = [(k, v) for k, v in items if vl <= v <= vr]
        ys = [(k, v) for k, v in items if vt <= v <= vb]
        rest = [(k, v) for k, v in items if (k, v) not in xs and (k, v) not in ys]
        if len(xs) < 2 or len(ys) < 2:
            return None
        xv = sorted([v for _, v in xs[:2]])
        yv = [v for _, v in ys[:2]]
        if yv[0] > yv[1]:
            yv = sorted(yv)
        pv = rest[0][1] if len(rest) > 0 else 0
        nv = rest[1][1] if len(rest) > 1 else 0
        if not (0 <= pv <= max(expected or 500, 500) and 0 <= nv <= max(expected or 500, 500)):
            pv = nv = 0
        return {"x1": xv[0], "y1": yv[0], "x2": xv[1], "y2": yv[1],
                "prev": pv, "next": nv}

    out: list[dict] = []
    for par in range(wz.node_count):
        path = wz.paths[int(wz.nodes[par, 6])] if 0 <= int(wz.nodes[par, 6]) < len(wz.paths) else ""
        parts = path.split("/")
        if len(parts) < 4 or parts[0] != "foothold":
            continue
        if not parts[-1].isdigit():
            continue
        vals = wz.node_values(par)
        if len(vals) < 5:
            continue
        item = classify(vals)
        if item is None:
            continue
        if item["x1"] == item["x2"] and item["y1"] == item["y2"]:
            continue
        out.append(item)
    if expected and len(out) == expected:
        return out
    return out
