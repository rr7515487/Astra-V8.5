"""V2.3 desktop state, deliberately separate from game configuration."""
from 配置与维护 import 目录布局 as _layout
import json, time, copy, re
from pathlib import Path
from 配置与维护.运行会话 import atomic

MODES={'定点挂机':'fixed','平台巡逻':'platform','全图巡逻':'full','抢怪模式':'grab'}
PAGES={
 '角色方案':('共用·人物定位',[
 ('SPEED_PCT','面板移速 %',100,140),('JUMP_PCT','跳跃力 %',100,123),('SPEED_BONUS','额外移速修正',0,40),
 ('AUTO_PHYSICS','按面板自动计算移动参数'),('PLAYER_BY_YOLO','使用模型定位角色'),
 ('MOB_SOURCE','怪物识别',{'自动补充':'auto','仅 YOLO':'yolo','仅 OpenCV':'cv'})]),
 '地图管理':('共用·基本设定',[]),
 '挂机模式':('全图巡逻',[('HOME_PLATFORM','定点平台',1,9999),('PLAT_PLATFORM','巡逻平台',1,9999),('PLAT_ONLY_MOBS','只识别当前巡逻平台'),('SMART_PATROL','全图智能换层'),('PATROL_SKIP_EMPTY_TIMED','空站确认后提前换站')]),
 '技能管理':('平台巡逻',[]),
 '拾取管理':('共用·捡掉落物',[('LOOT_ON_DROP','看到目标掉落后拾取'),('LOOT_ONLY_SCROLL','只捡卷轴'),('LOOT_DROP_CONF','掉落置信度',0.,1.),('LOOT_SCROLL_CONF','卷轴置信度',0.,1.),('BARRACK_SCROLL','定点模板匹配'),('BARRACK_THRESHOLD','模板相似度',.75,1.),('BARRACK_FRAMES','连续确认帧',2,6),('BARRACK_SAVE','保留最近 100 张截图')]),
 '自动补给':('共用·按键喝水',[('USE_HP_CHECK','启用血量检查'),('HP_POT_BELOW','HP 阈值（0 至 1）',0.,1.),('MP_POT_BELOW','MP 阈值（0 至 1）',0.,1.),('AMMO_ENABLED','启用会员补给'),('AMMO_START','启动时检查'),('AMMO_ALERT','识别缺弹提示'),('AMMO_MINUTES','检查间隔（分钟）',1,240),('AMMO_WAIT_MS','操作间隔（毫秒）',500,3000),('AMMO_RETRIES','画面复核重试',0,5)]),
 '增益管理':('快速开始',[('FLOWER_ENABLED','开启接花'),('FLOWER_RANGE','在有效范围内接花'),('FLOWER_CROSS62','单平台允许跨层接花'),('FLOWER_AUTO','估算出发时间'),('FLOWER_LEVEL','神圣祈祷等级（0 未设置）',0,30),('FLOWER_DURATION','放花周期（秒）',30,3600),('FLOWER_GRACE','到点等待上限（秒）',1,30)]),
 '智能学习':('共用·进阶',[]),'数据中心':('共用·进阶',[]),
 '系统设置':('共用·进阶',[('FPS_POLICY','采集帧率',{'自适应':'自适应','节能 15 FPS':'15','均衡 30 FPS':'30','45 FPS':'45','60 FPS':'60'}),('YOLO_DEVICE','推理设备',{'自动':'auto','DirectML':'directml','CUDA':'cuda','CPU':'cpu'})])
}
MAP_KEYS={'HOME_X','HOME_PLATFORM','PLAT_PLATFORM','SMART_PATROL','PLAT_STYLE','FLOWER_POINT','LOOT_ROUTE','RECOVERY_PATH','MODE','PLAT_ONLY_MOBS','PATROL_SKIP_EMPTY_TIMED'}|{row[0] for row in PAGES['拾取管理'][1]}
RUNTIME_KEYS={'RUN_MODE','PREVIEW_FPS','FPS_POLICY','YOLO_DEVICE','MOB_SOURCE'}
class State:
 def __init__(self,root):
    self.path=_layout.locate(Path(root)/'工作台.json')
    try:
        obj=json.loads(self.path.read_text(encoding='utf8'))
        self.data=obj if isinstance(obj,dict) and obj.get('schema')==1 else {}
    except (ValueError,OSError):self.data={}
    self.data['schema']=1
 def save(self):
    atomic(self.path,self.data)
 def recent(self,fn):
    self.data['recent']=([fn]+[f for f in self.data.get('recent',[]) if f!=fn])[:12]
    self.save()
 def favorite(self,fn):
    fav=self.data.setdefault('stars',[])
    if fn in fav:fav.remove(fn)
    else:fav.append(fn)
    self.save()
 def capture(self,a,kind):
    cfg=a.collect_config()
    if kind=='map' and not a.md:raise ValueError('请先选择地图')
    key=str(a.md.id) if kind=='map' else 'runtime'
    data={k:cfg[k] for k in (MAP_KEYS if kind=='map' else RUNTIME_KEYS) if k in cfg}
    if kind=='map':
        for k in ('FULL_PATROL_ROUTES','FULL_PATROL_DWELLS'):
            data[k]=cfg.get(k,{}).get(key,[])
    self.data.setdefault('sets',{})[key]=copy.deepcopy(data)
    self.save()
 def restore(self,a,kind):
    key=str(a.md.id) if kind=='map' and a.md else 'runtime' if kind=='runtime' else ''
    src=self.data.get('sets',{}).get(key)
    if not src:raise ValueError('还没有保存这组参数')
    old=copy.deepcopy(a.collect_config());new=copy.deepcopy(old)
    for k in (MAP_KEYS if kind=='map' else RUNTIME_KEYS):
        if k in src:new[k]=copy.deepcopy(src[k])
    if kind=='map':
        for k in ('FULL_PATROL_ROUTES','FULL_PATROL_DWELLS'):
            if k in src:new.setdefault(k,{})[key]=copy.deepcopy(src[k])
    try:
        a._apply_loaded(new);a._mode_heads_refresh();a._full_route_refresh()
        if kind=='runtime' and old.get('RUN_MODE')!=new.get('RUN_MODE'):a._run_mode_changed()
        a.dirty=True
    except Exception:
        a._apply_loaded(old);raise

def grouped(lines,query='',errors=False):
    out=[];last=None;count=0
    for s in lines:
        if query.casefold() not in s.casefold():continue
        if errors and not any(t in s for t in ('失败','错误','异常','⚠','超时','未到达','中断','❌')):continue
        k=re.sub(r'^\d\d:\d\d:\d\d\s*','',s)
        if k==last:
            count+=1;out[-1]=s+f'    ×{count}'
        else:out.append(s);count=1;last=k
    return '\n'.join(out[-200:])
