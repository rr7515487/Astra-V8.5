"""Astra 离线体检和运行诊断。"""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import time
import numpy as np
import cv2


def startup_platform_problem(md, mode, style, home, grab=None, patrol=None, route=()):
    """Reject an explicitly invalid station or route before any config save or input."""
    valid={p.id for p in md.platforms}
    if not valid:
        return "这张地图没有可用平台，请重新选图。"
    if mode=="platform" and style=="full":
        import 地图与寻路.平台分析 as platform63
        try:
            md=platform63.preview(md)
        except (ValueError,TypeError,OSError) as exc:
            return f"平台用途读取失败，请核对设置：{exc}"
        if not any(platform63.station(md,i) for i in (route or valid) if i in valid) and not set(route or ()).difference(valid):
            return "没有可用战斗站，请检查通行、禁入和避让设置。"
        missing=[str(pid) for pid in route if pid not in valid]
        if valid.issubset(getattr(md,"avoid50",())):return "当前地图所有平台均设置了避让。"
        if set(route or ()).intersection(getattr(md,"avoid50",())):return "巡逻站与避让平台冲突，请修改路线。"
        return ("全图巡逻路线包含本图没有的平台：P"+"、P".join(missing)+"。请重新选站。") if missing else ""
    if mode not in ("fixed","grab","platform"):
        return ""
    if mode=="grab":
        name, pid = "抢怪站位", home if grab in (None,"") else grab
    elif mode=="platform":
        name, pid = "平台巡逻", patrol
    else:
        name, pid = "定点挂机", home
    try:pid=int(pid) if pid not in ("",None) else None
    except (ValueError,TypeError):pid=None
    if pid in valid:return ""
    return f"{name}未选有效平台"+(f"：本图没有 P{pid}" if pid is not None else "")+"。请在快速开始重新选择。"

def audit(md, route, details=False):
    import 战斗与巡逻.核心运行 as bot
    from 地图与寻路.寻路层 import NavGraph
    graph = NavGraph(md,bot.physics(md),bot.EXIT_ABOVE,layer_cost=float(bot.LAYER_COST),tele=bot.teleport_skill())
    graph.risk = bot.Motion._load_risk(bot.Motion.__new__(bot.Motion),md)
    # Match the engine: automatic sweeps use one visit per platform.
    ids = list(route) or list(dict.fromkeys(it["p"] for it in graph.auto_patrol()))
    platforms = {p.id:p for p in md.platforms}
    if len(ids)<2:
        return ["不足两个站点，无法检查循环。"]
    report=[]
    for i,(a,b) in enumerate(zip(ids,ids[1:]+ids[:1])):
        leg=f"{i+1}. P{a} → P{b}"
        if a not in platforms or b not in platforms:
            report.append(leg+" 平台不存在")
            continue
        if a==b:
            report.append(leg+" 重复站点")
            continue
        edges=graph.path(("P",a),b,platforms[a].center_x,prefer_safe_transfers=True)
        if not edges:
            report.append(leg+" 未找到可达路径")
            continue
        via=[f"{e.to[0]}{e.to[1]}" for e in edges[:-1]]
        if via:leg+=" 经 "+"、".join(via)
        if len(edges)>4:leg+="（多段中转）"
        if len(ids)>2 and ids[(i+2)%len(ids)]==a:leg+="（下一站折返）"
        risks=[str(e) for e in edges if graph.risk.get(str(e),0)>0]
        import 地图与寻路.地形分析 as astra_terrain
        for edge in edges:
            sample=astra_terrain.arc(graph,edge)
            if sample and sample[1]<3:
                leg+=f"  L{edge.to[1]} 轨迹命中 {sample[1]}/3"
        if risks:leg+=" 历史风险 "+"、".join(risks)
        report.append(leg)
    import 地图与寻路.地形分析 as astra_terrain
    if not details:return report
    report.extend(astra_terrain.coverage(md,ids)[1])
    report.extend(astra_terrain.stats(md.id))
    return report


def replay(mid,files):
    from types import SimpleNamespace
    from 界面组件.卷轴 import Scanner
    import 战斗与巡逻.核心运行 as bot
    scanner=Scanner(mid)
    results=[]
    for path in files:
        try:
            image=cv2.imdecode(np.fromfile(path,np.uint8),cv2.IMREAD_COLOR)
        except (OSError,cv2.error):
            image=None
        if image is None:
            results.append("无法读取  "+path.name)
            continue
        # 模板留图从目标左上方各扩展 36 像素。只统计原目标附近的候选。
        h,w=image.shape[:2]
        img=cv2.copyMakeBorder(image,0,80,0,0,cv2.BORDER_CONSTANT)
        p=SimpleNamespace(id=1,x_min=0,x_max=w,y=65,surface_y_at=lambda x:65)
        found=[v for v in scanner.detect(img,SimpleNamespace(platforms=[p]),0,0,bot.BARRACK_THRESHOLD)
               if abs(v[1]-min(36,w//2))<=12 and abs(v[2]-36)<=12]
        if not found:
            results.append("未匹配  "+path.name)
        else:
            v=max(found,key=lambda x:(x not in scanner.local,x[0]))
            results.append(f"{'局部' if v in scanner.local else '完整'} {v[-1]} {v[0]:.3f}  {path.name}")
    return results


def template_report(mid):
    import 数据与分析.掉落查询 as astra_drops
    rows=astra_drops.rows(mid)
    strict,active=astra_drops.selected(mid)
    groups={}
    missing=[]
    for i,name,kind,png in rows:
        if png:groups.setdefault(png,[]).append(name)
        else:missing.append(f"{name} ({i})")
    lines=[f"地图 {mid} · {len(rows)} 项 · {len(groups)} 种外观 · 启用 {len(active)} 种",
           "相似度仅用于排查混淆，不代表实机准确率。"]
    samples=[]
    for png,names in groups.items():
        if len(names)>1:lines.append("共用图标  "+"、".join(names))
        im=cv2.imdecode(np.frombuffer(png,np.uint8),-1)
        if im is None or im.ndim!=3 or im.shape[2]!=4 or (im[:,:,3]>200).sum()<32:
            lines.append("图标异常  "+names[0])
            continue
        image=cv2.resize(im,(32,32)).astype(np.float32)
        image[:,:,:3]*=image[:,:,3:]/255
        for name,other in samples:
            score=float(cv2.matchTemplate(image,other,cv2.TM_CCORR_NORMED)[0,0])
            if score>=.965:lines.append(f"相似 {score:.3f}  {name} / {names[0]}")
        samples.append((names[0],image))
    if missing:lines.append("无独立图标  "+"、".join(missing))
    files=sorted(_layout.locate(Path("掉落截图/地图模板")).glob(f"*_{int(mid)}_P*.png"))[-12:]
    lines.append(f"最近 {len(files)} 张本图模板留图 · 单帧复查，仅检查已存候选")
    if files:
        lines.extend(replay(mid,files))
    return lines


def preflight(frame,age,model,md,check_bars,bars):
    issues=[]
    if model and not Path(model).is_file():issues.append("模型文件不存在")
    if not md.platforms:issues.append("地图未读取到平台")
    if frame is None or age>2:
        issues.append("尚无最近两秒内的预览帧")
    elif frame.ndim!=3 or frame.shape[2]<3 or np.ptp(frame[::8,::8,:3])<5:
        issues.append("抓图画面为空或近乎单色")
    else:
        h,w=frame.shape[:2]
        if check_bars and any(not 0<=x<end<=w for x,end in bars):issues.append("血蓝采样超出画面")
        if (w,h)!=(1366,768):issues.append(f"画面 {w}×{h}，请核对原始游戏分辨率和掉落图标比例")
    return issues


def warn(motion,reason):
    now=time.monotonic()
    if now-getattr(motion,"_alarm_at",-100)<60:return
    motion._alarm_at=now
    motion.log("⚠ 运行异常 · "+reason)
    motion._pending_alarm=reason


def progress(motion, total, now, limit=180):
    """按相邻有效样本累计秒数。None 表示中断，本轮累计保留。"""
    if limit <= 0:
        motion._progress = None
        return
    prev = getattr(motion, "_progress", None)
    if total is None:
        if prev:
            motion._progress = (prev[0], prev[1], None, prev[3])
        return
    if not prev or total != prev[0]:
        if prev and prev[3]:
            motion.log("✓ 已记录新的经验，零增长告警解除")
        motion._progress = (total, 0., now, False)
        return
    _, elapsed, last, notified = prev
    if last is not None and 0 < now-last <= 3:
        elapsed += now-last
    fire = not notified and elapsed >= limit
    motion._progress = (total, elapsed, now, notified or fire)
    if fire:
        reason = f"有效挂机 {int(elapsed)} 秒经验零增长，请检查卡位、掉线或角色死亡"
        motion.log("⚠ 运行异常 · " + reason)
        motion._alarm_at = time.monotonic()
        motion._pending_alarm = reason
        return reason


def report(parent,title,lines):
    import tkinter as tk
    from tkinter import ttk
    win=tk.Toplevel(parent)
    win.title(title)
    win.geometry("650x440")
    scroll=ttk.Scrollbar(win)
    scroll.pack(side="right",fill="y")
    box=tk.Text(win,bg="#121c21",fg="#e0f5f2",font=("Microsoft YaHei UI",10),
                padx=16,pady=16,spacing3=6,wrap="word",yscrollcommand=scroll.set)
    scroll.configure(command=box.yview)
    box.pack(fill="both",expand=True)
    box.insert("end","\n".join(lines))
    box.configure(state="disabled")
