import re
from pathlib import Path

def feedback_lines(d):
    fb=d.get('feedback85')
    if not fb:return []
    counts=d.get("counts") or {}
    return [f"单次输入关联反馈 {counts.get('单次输入关联反馈','—')} · 持续长按反馈 {counts.get('持续长按反馈',0)} · 重叠窗口不归因，未确认不计为空挥",
            f"换层诊断 · 动态离站 {counts.get('动态离站',0)} · 保护离站 {counts.get('保护离站',0)} · 途中复核 {counts.get('途中复核',0)} · 恢复到站 {counts.get('恢复到站',0)} · 落点同步 {counts.get('落点同步',0)}",
            f"攻击按键受理 {fb.get('已受理',0)}    血条下降相关 {fb.get('血量相关',0)}    经验相关 {fb.get('经验相关',0)}    未确认 {fb.get('未确认',0)}",
            f"重叠信号 {fb.get('重叠信号',0)}    待观察 {fb.get('待观察',0)}    长按按一次输入计，时间相关性不能证明命中或空挥。",
            f"首次见血条 {counts.get('首次攻击血条',0)}    血条下降事件 {counts.get('攻击后血量下降',0)}    飘字候选采样（限频） {counts.get('飘字候选采样','—')}",
            f"疑似伤害飘字 {counts.get('疑似伤害飘字',0)}    推定击杀 {counts.get('推定击杀',0)}    飘字仅作辅助，不计入已确认命中。"]

def efficiency(d):
    t=d['times']
    lines=['效率分析（按采样估算，攻击仅代表按住技能键）']
    active=sum(v for k,v in t.items() if k not in ('暂停或中断','只看不按'))
    if active:
        lines.append('  '.join(f'{k} {t.get(k,0):.1f}秒/{t.get(k,0)/active:.0%}'
                              for k in ('攻击','移动','寻路','观察','补给')))
        if t.get('观察',0)>active*.3 and active>=30:
            lines.append('观察占比较高，建议回看是否有空等刷新或漏识别。')
    quality=d.get('quality',{})
    if t.get('定位异常'):
        lines.append('定位异常细分  '+'  '.join(f'{k} {quality.get(k+"秒",0):.1f}秒' for k in ('画面过期','未定位','滚屏未复核')))
    waits=[f'{k[5:]} {v:.1f}秒' for k,v in quality.items() if k.startswith('决策细分·')]
    if waits:lines.append('已定位观察细分（按最近阶段）  '+'  '.join(waits))
    lines.extend(feedback_lines(d))
    for pid,rec in (d.get('platforms') or {}).items():
        sec=rec.get('驻留',0)
        if sec>=30:
            lines.append(f"P{pid} 驻留 {sec:.1f}秒 · 攻击占比 {rec.get('攻击',0)/sec:.0%} · 驻留经验/分 {rec.get('经验',0)*60/sec:.0f}（不含往返）")
    pulse=d.get('pulse85')
    if pulse:
        metrics=pulse['counts']
        lines.append('状态诊断 · '+'  '.join(f'{k} {v}' for k,v in metrics.items()))
        lines.append(f"画面过期或缺失 {pulse['stale']}/{metrics.get('采样',0)} 次采样 · 飘字与血量交叉佐证 {d.get('counts',{}).get('飘字与血量交叉佐证',0)} 次")
        if metrics.get('最长移动无位移秒',0)>=2:
            lines.append('持续移动但坐标未变化，请对照平台边缘、受击或定位停滞。')
        if metrics.get('移速中位绝对偏差',0)>.1*metrics.get('实测移速中位数',0):
            lines.append('移速离散较大，暂不建议按中位数校准。')
    observed=d.get('counts',{}).get('攻击后血量下降',0)
    if observed:lines.append(f'攻击后观察到血量下降 {observed} 次（可能含队友伤害，不等于命中数）')
    alerts=d.get('counts',{}).get('连续施放未见经验增加',0)
    if alerts:
        lines.append(f'连续施放未见经验增加 {alerts} 次。请核对怪物血量、攻击范围和经验读数，不能据此判定未命中。')
    flower=d.get('flowers',{})
    known=flower.get('有花秒',0)+flower.get('无花秒',0)
    if known:
        lines.append(f"神圣祈祷可判读时段覆盖率 {flower.get('有花秒',0)/known:.1%} · 可判读 {known:.1f}秒 · 未知 {flower.get('未知秒',0):.1f}秒")
    if flower.get('出发'):
        n=flower['出发']
        wins=flower['返回成功'] if '返回成功' in flower else 0
        lines.append(f"专程接花确认 {flower['确认']}/{n}（{flower['确认']/n:.1%}） 平均总耗时 {flower['总秒']/n:.1f}秒")
        if flower.get('返程'):
            lines.append(f"返回成功 {wins}/{flower['返程']}"+(f" 平均往返 {flower['往返秒']/wins:.1f}秒" if wins else ""))
    routes=d.get('transfers',{})
    if routes:
        counts={k:sum(row.get(k,0) for row in routes.values())
                for k in ("到达","未到达","中断","到达未复核")}
        eligible=counts["到达"]+counts["未到达"]
        lines.append(f"整段换层 · 到达 {counts['到达']}/{eligible}（仅计有结论的行程）  中断 {counts['中断']}  未复核 {counts['到达未复核']}")
        total85=eligible+counts['中断']+counts['到达未复核']
        if total85:
            lines.append(f"含中断的全部行程 · 确认到达 {counts['到达']}/{total85}（中断不直接判失败）")
        lines.append('换层耗时（按确认到达均时降序，等待与在途只计完整样本）')
    def avg(item):
        r=item[1]
        return r.get('合计',0)/r['到达'] if r.get('到达') else -1
    for key,r in sorted(routes.items(),key=avg,reverse=True):
        n=r.get('完整',0)
        timing=(f"均时 {avg((key,r)):.2f}秒 最长 {r['最长']:.2f}秒" if r.get('到达') else '')
        split=(f"平均等待 {r['等待']/n:.2f}秒 在途 {r['在途']/n:.2f}秒（{n}次）" if n else '分段样本不足')
        lines.append(f"{key}  到达 {r.get('到达',0)} 未到达 {r.get('未到达',0)} 中断 {r.get('中断',0)} 未复核 {r.get('到达未复核',0)}  {timing}  {split}")
        if r.get('未到达',0)>=2:
            lines.append(f'建议回看 {key} 失败前的落点和爬梯记录。')
        elif n>=3 and r['等待']/n>1:
            lines.append(f'建议检查 {key} 决定换层后是否仍在等待动作结束。')
    return lines

def report(d):
    c=d['counts']; t=d['times']; n=max(.01,d['seconds'])
    lines=[f"运行 {d['id']}    地图 {d['key'][0]}    {n:.1f} 秒    "+('已结束' if d['done'] else '阶段快照'),
           '状态耗时（按采样估算）']
    lines[1:1]=efficiency(d)
    quality=d.get('quality',{})
    if quality.get('采样帧'):
        lines.insert(1,f"小地图定位成功 {quality['定位成功']/quality['采样帧']:.1%}   采样 {quality['采样帧']} 帧   最长连续丢失 {quality['最长丢失秒']} 秒")
    if quality.get("事件未入队"):
        lines.append(f"事件记录不完整，缺失 {quality['事件未入队']} 条，时间线仅供参考")
    if quality.get("人物采样次数"):
        samples=quality["人物采样次数"]
        fresh=quality.get("人物新鲜次数",0)
        lines.insert(1,f"人物新鲜画面覆盖 {fresh/samples:.1%}（{fresh}/{samples} 次采样）   最长无直接确认 {quality.get('最长无直接确认秒',0):.1f} 秒")
    if quality.get("人物帧"):
        lines.insert(1,f"人物直接确认率 {quality['人物确认']/quality['人物帧']:.1%}（{quality['人物确认']}/{quality['人物帧']} 个有效采样，不含预测，非人工核验准确率）")
    lines.extend(f"{k} {v:.1f} 秒" for k,v in quality.items() if k.startswith("观察·"))
    lines.extend(f'{k}  {v:.1f} 秒    {v/n:.1%}' for k,v in t.items())
    a=c.get('到达',0); b=c.get('未到达',0)
    if a+b:lines.append(f'导航单步成功率 {a/(a+b):.1%}    未到达 {b} 次')
    edges=d.get('edges',{})
    if isinstance(edges,dict) and edges:
        lines.append('关键路线（按失败次数排序；耗时仅统计成功）')
        for key,row in sorted(edges.items(),key=lambda kv:kv[1]['try_count']-kv[1]['success'],reverse=True)[:12]:
            wins,total=row['success'],row['try_count']
            avg=f"{row['success_seconds']/wins:.2f}s" if wins else '—'
            reason='、'.join(f"{k}×{v}" for k,v in sorted(row['reasons'].items(),key=lambda kv:-kv[1]))
            lines.append(f"{key}  {wins}/{total}  {avg}"+(f"  {reason}" if reason else ""))
    if t.get('定位异常',0)>.1*n:lines.append('建议检查名牌、小地图、画面延迟及暂停记录。')
    lines.append('平台    驻留秒    按住攻击秒    可归属经验    经验/分')
    for p,r in d['platforms'].items():
        v=r['驻留']; xp=r['经验']
        rate=str(round(xp*60/v)) if v>=10 else '样本少'
        lines.append(f"P{p}    {v:.1f}    {r['攻击']:.1f}    {xp}    {rate}")
    lines.append('跨平台、读数断档的经验不计入平台估算。')
    if d.get('launches'):
        lines.append('起跳点  成功/尝试（10 像素分组）')
        for key,(wins,total) in sorted(d['launches'].items(),key=lambda x:x[1][0]-x[1][1])[:20]:
            lines.append(f'{key}  {wins}/{total}')
    perf=d.get('performance',[])
    if perf:
        _,_,g,m,h,_=perf[-1]
        lines.append(f'最近抓图 {g} ms    怪物 {m} ms    人物 {h} ms    近期超龄帧 {sum(x[5] for x in perf)}')
    if d.get('review85'):
        from 数据与分析.证据复盘 import lines as review_lines
        try:
            lines.extend(review_lines(d))
        except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
            lines.append('复盘字段异常，保留原报告')
    lines.extend(['','  '.join(f'{k} {v}' for k,v in c.items()),'','最近事件'])
    for e in reversed(d['events']):
        lines.append(f"{e['t']:7.2f}s  {e['event']}  "+' '.join(f'{k}={v}' for k,v in e.items() if k not in ('t','event') and v is not None))
    return '\n'.join(lines)

def trim(folder):
    """保留兼容入口；运行结束不再自动删除报告。"""
    return None
