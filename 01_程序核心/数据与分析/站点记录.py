"""只格式化站点与巡图记录。状态变更、截图、事件和日志节流由 Bot 负责。"""


def action_change(previous, action, reason):
    return f"    巡逻状态：{previous or '待机'} → {action or '待机'}（{reason}）"


def resume(pid, st, previous):
    return f"    巡逻恢复出手：P{pid} ({st.x},{st.y})，此前={previous}"


def pause(reason, pid, st, view):
    player = ("推算" if view.get("predicted") else "可见") if view else "无新结果"
    pos = f"({st.x},{st.y})" if st.ok else "小地图未定位"
    return f"    巡逻停手：{reason}｜目标 P{pid}｜位置 {pos}｜主画面人物={player}"


def tour(pid, st, seen, filename):
    return (f"  📸 巡图 P{pid}：位置 ({st.x},{st.y})，画面上的掉落物 "
            + (("、".join(seen[:8]) + ("…" if len(seen) > 8 else "")) if seen else "没有")
            + (f"　截图：{filename}" if filename else ""))
