"""One set of findings for quick settings and formal startup."""
from 配置与维护 import 目录布局 as _layout
import time,os
from collections import Counter
import tkinter as tk
from tkinter import ttk,messagebox
from 界面组件.界面公共组件 import APP_DIR,bot,C
from 配置与维护.启动体检 import startup_platform_problem
from 配置与维护.设置审查 import invalid_loot85
from 配置与维护.设置草稿 import area

BASIC='共用·基本设定'
LOC='共用·人物定位'
QUICK='快速开始'
def results(a):
    from 数据与分析.学习记录 import settings
    def get(k,default=''):
        try:return a.vars[k][0].get()
        except (tk.TclError,KeyError):return default
    rows=[]
    def add(level,title,page,key=''):
        rows.append((level,title,page,key))
    md=a.md
    mode=get('MODE')
    style=get('PLAT_STYLE')
    full=mode=='platform' and style=='full'
    page={'grab':'抢怪模式','platform':'平台巡逻'}.get(mode,'定点挂机')
    with a.latest_lock:
        latest=a.latest
        fresh=latest is not None and latest[0] is not None and 0<=time.monotonic()-getattr(a,'last_arrival',0)<2
        st=latest[1] if fresh else None
    if get('RUN_MODE')=='双机':
        import 连接与构建.远程连接 as remote
        ok=bool(getattr(getattr(remote,'_link',None),'sock',None))
        try:
            remote.validate_lan(get('REMOTE_HOST'),get('REMOTE_PORT'),get('REMOTE_TOKEN'))
        except (TypeError,ValueError):
            add(2,'请核对双机地址、端口与连线码',BASIC,'REMOTE_HOST')
        else:
            add(0 if ok else 1,'双机已连接' if ok else '双机连接待确认',BASIC,'REMOTE_HOST')
    add(0 if fresh else 1,'游戏画面正常' if fresh else '游戏画面尚未更新',BASIC,'WINDOW_KEYWORD')
    add(0 if getattr(st,'ok',False) else 1,'定位正常' if getattr(st,'ok',False) else '定位待确认，请检查小地图',LOC,'NAMETAG_PATH')
    model=bool(getattr(a,'player_det',None) is not None or get('PLAYER_BY_YOLO') and os.path.isfile(str(get('YOLO_MODEL'))))
    add(0 if model else 2,'人物识别可用' if model else '人物名牌或模型未就绪',LOC,'YOLO_MODEL')
    ladder=bot.pick_file(get('LADDER_TEMPLATE') or '',"通用梯子.png","ladder.png")
    if not os.path.isfile(_layout.locate(ladder)):add(2,'未找到梯子模板',LOC,'LADDER_TEMPLATE')
    if not md:add(2,'尚未载入地图',QUICK,'MAP_JSON')
    else:
        add(0,'地图 · '+str(getattr(md,'name','') or md.id),QUICK,'MAP_JSON')
        problem=startup_platform_problem(md,mode,style,get('HOME_PLATFORM',None),get('GR_HOME_PLATFORM',None),
                        get('PLAT_PLATFORM',None),a.full_patrol_routes.get(str(md.id),[]))
        key={'fixed':'HOME_PLATFORM','grab':'GR_HOME_PLATFORM'}.get(mode,'PLAT_PLATFORM')
        if not problem and mode=='platform' and not full:
            try:area(a)
            except (ValueError,tk.TclError):
                problem='请核对平台左右界和站位'
                key='PLAT_X_MIN'
        add(2 if problem else 0,problem or ('全图路线可用' if full else '站位检查通过'),'全图巡逻' if full else page,key)
        if mode!='platform' and get('LOOT_ENABLED'):
            bad=invalid_loot85(md,a.route)
            add(2 if bad else 0,'巡图站点无效 '+'、'.join(bad) if bad else '巡图站点可用','共用·捡掉落物','LOOT_ENABLED')
    skills=[s for s in a.skills_by.get(mode,[]) if s.get('enabled',True) and str(s.get('key') or '').strip()]
    attack=any(s.get('type')!='teleport' for s in skills)
    add(0 if attack else 2,f'已绑定 {len(skills)} 招' if attack else '没有启用且已绑定按键的攻击技能',page,'skills')
    keys=Counter(str(s['key']).lower() for s in skills)
    dup=[k for k,v in keys.items() if v>1]
    if dup:add(1,'重复按键 '+'、'.join(dup),page,'skills')
    ids={str(s.get('cn_id')) for s in skills}
    if ids-{'None',''}:
        import 数据与分析.技能目录 as catalog85,数据与分析.国服数据 as cn_data
        warning=catalog85.check_version(cn_data.DB.parent)
        add(1 if warning else 0,warning or '本地技能库与导出版本一致',page,'skills')
    if ids & {'1311003','1311001'} and ids & {'1311004','1311002'}:
        add(1,'同时绑定枪和矛专属技能，请核对武器',page,'skills')
    if get('FLOWER_ENABLED'):
        point=getattr(a,'flower_point',None)
        ok=bool(md and point and bot.holy_symbol.valid(md,point))
        warning=bot.flower_warning62(md,get,point) if ok else '请设置本图接花点'
        add(1 if warning else 0,warning or '接花点可用',QUICK,'FLOWER_ENABLED')
    if get('USE_HP_CHECK'):
        add(0 if fresh else 1,'补给采样需核对血蓝条' if not fresh else '已启用血蓝采样','共用·按键喝水','USE_HP_CHECK')
    learning=settings(APP_DIR)[0]
    add(0 if learning!='自动学习' else 1,'学习模式 · '+learning,'智能学习')
    return sorted(rows,key=lambda row:-row[0])

def goto(a,page,key):
    if page=='智能学习':
        a.hub85.open('智能学习')
        return
    if page not in a.pages:page=QUICK
    target=None
    if key=='skills':
        target=a._sk_ed.get(a.vars['MODE'][0].get(),{}).get('lst')
    elif key=='PLAT_PLATFORM':target=a.cmb_plat
    elif key in a.vars:
        from 配置与维护.设置草稿 import widgets
        name=str(a.vars[key][0])
        target=next((w for w in widgets(a.pages[page]) if ('textvariable' in w.keys() and str(w.cget('textvariable'))==name) or ('variable' in w.keys() and str(w.cget('variable'))==name)),None)
    if target is None:a.show_page(page)
    else:
        a._goto_control(page,target)
        a.root.after_idle(target.focus_set)
    a.recheck85.pack(side='left')

def review(a,start=False):
    findings=results(a)
    hard=[txt for level,txt,*_ in findings if level==2]
    soft=[txt for level,txt,*_ in findings if level==1]
    if start and not hard:
        return not soft or messagebox.askyesno('需确认','\n'.join(soft)+'\n\n仍要启动吗？',parent=a.root,default='no')
    a.show_page(QUICK)
    a._set_quick_details(True)
    a._quick_next=0
    a._quick_update()
    a._goto_control(QUICK,a.q_check_list)
    if hard:a.log('启动检查 · '+' / '.join(hard))
    return False
