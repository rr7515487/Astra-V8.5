"""路线格式转换。兼容旧编号列表和字典列表，保持输入顺序。"""


def normalize_route(route):
    """把巡图路线统一成 [{"p": int, "x": int|None, "dwell": float|None}, ...]。旧格式 [7,6,4] 也能读。"""
    out = []
    for it in route or []:
        try:
            if isinstance(it, dict):
                p = int(it.get("p"))
                x = it.get("x")
                d = it.get("dwell")
                out.append({"p": p, "x": None if x in (None, "") else int(x),
                            "dwell": None if d in (None, "") else float(d)})
            else:
                out.append({"p": int(it), "x": None, "dwell": None})
        except (TypeError, ValueError):
            continue
    return out
