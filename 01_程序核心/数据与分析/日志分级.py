"""View-only event classification. Never suppress the writer or screenshot pipeline."""
import re
import time
from collections import deque
from dataclasses import dataclass

LEVELS = ('精简','普通','详细','开发者')
CLOCK = re.compile(r'^(\d{2}:\d{2}:\d{2})\s*')
ERROR = re.compile('失败|崩溃|异常退出|错误|Traceback|Exception|❌|🚨|断开|断线|掉线|死亡|无法|停用|丢弃|溢出|未写入|Error')
WARN = re.compile('⚠|警告|不存在|未写入|已停用|已中断|无响应|未连接|超时|长间隔|掉台|暂停|丢失|保护离站|不匹配|受阻|卡住|未确认，清除|未匹配到本人|测谎|出图|异常(?! *[：:]? *0(?:\\D|$)|前后画面)')
RECOVER = re.compile('已恢复|恢复采集|重新连接成功|重连成功|定位恢复|连接恢复|采样恢复|恢复正常|恢复挂机')
PERF = re.compile('双通道|识别性能|路线统计|性能统计|相似度|排队耗时|帧龄=')
DETAIL = re.compile('巡逻交接|巡逻选位|巡逻提前|巡逻停手|巡逻边缘|巡逻转向|到站复核|抓绳重新|组合诊断|已存问题截图|异常前后画面|^P\\d+ |^↔|^⚔|^\\[操作 ')
NAV = re.compile('巡逻|离绳|→P|寻路|平台|导航|起跳|抓绳|梯子|落地|走位')
FIGHT = re.compile('攻击|技能|施法|魔法|战斗|怪物|打怪')
BENEFIT = re.compile('经验|收益|升级|掉落|拾取')
GROUP = re.compile('巡逻交接|巡逻选位|巡逻提前|巡逻长间隔|巡逻停手|双通道|识别性能|路线统计|到站复核|定位复查')
PLATFORM = re.compile(r'\bP\d+\b')
TOPICS = [('position','定位|人物丢失'),('connection','连接|断线|掉线|断开|重连'),('sample','采样'),('map','地图'),('storage','日志|写入|磁盘|存储|保存'),('capture','截图|抓图|采集')]
TOPICS = [(k,re.compile(v)) for k,v in TOPICS]

@dataclass(frozen=True)
class Event:
    no:int
    at:float
    clock:str
    raw:str
    body:str
    category:str
    tag:str
    level:int
    group:str
    scope:int
    topic:str

    def text(self):
        return f'{self.clock}  [{self.category}]  {self.body}'

class Book:
    def __init__(self):
        self.rows=deque(maxlen=20000)
        self.serial=0
        self.scope=0
        self.open={}
        self.notices=deque(maxlen=12)

    def reset_session(self):
        self.scope+=1
        self.open.clear()
        self.notices.clear()

    def add(self,raw,at=None):
        now=time.monotonic() if at is None else at
        match=CLOCK.match(raw)
        clock=match[1] if match else time.strftime('%H:%M:%S')
        body=raw[match.end():] if match else raw
        body=' ↳ '.join(body.strip().splitlines())
        category,tag,level='系统','regular',0
        topic=''
        if ERROR.search(body):category,tag='错误','error'
        elif RECOVER.search(body):category,tag='恢复','event'
        elif WARN.search(body):category,tag='提醒','warning'
        elif any(k in body for k in ('开始挂机','挂机启动','停止挂机','结束挂机','挂机结束','停止运行','开始运行','切换地图')):tag='event'
        elif '[操作 ' in body:category,tag,level='按键','detail',3
        elif PERF.search(body):category,tag,level='性能','detail',2
        elif DETAIL.search(body):category,tag,level='明细','detail',2
        elif BENEFIT.search(body):category,tag='收益','gain'
        elif NAV.search(body):category,tag,level='导航','nav',1
        elif FIGHT.search(body):category,level='战斗',1
        elif '开始挂机' in body or '连接成功' in body:tag='event'
        if category in ('错误','提醒','恢复'):
            topic=next((k for k,p in TOPICS if p.search(body)),'other')
            if topic!='other':
                tod=sum(int(v)*unit for v,unit in zip(clock.split(':'),(3600,60,1))) if match else None
                if category=='恢复':
                    start=self.open.pop(topic,None)
                    if start is not None:
                        elapsed=max(0,now-start[0])
                        if tod is not None and start[1] is not None:
                            span=(tod-start[1])%86400
                            if abs(span-elapsed)<60:elapsed=span
                        body+=f' · 距首次告警 {elapsed:.1f} 秒'
                else:self.open.setdefault(topic,(now,tod))
        self.serial+=1
        if topic:
            code=(topic,category)
            if not self.notices or self.notices[-1][1:]!=code or now-self.notices[-1][0]>=30:
                self.notices.append((now,*code))
        group=GROUP.search(body)
        key=body
        if group and tag!='error':
            p=PLATFORM.search(body)
            key=group[0]+(p[0] if p else '')
        event=Event(self.serial,now,clock,raw,body,category,tag,level,key,self.scope,topic)
        self.rows.append(event)
        return event

class View:
    def __init__(self,mode='精简',category='全部',query='',keys=None,alerts=False):
        self.limit=LEVELS.index(mode) if mode in LEVELS else 1
        self.category=category
        self.query=query.strip().casefold()
        self.keys=keys
        self.alerts=alerts
        self.last=None
        self.count=0

    def accept(self,e):
        if self.alerts or self.category=='异常与警告':
            if not e.topic:return
        if self.keys and self.category!='异常与警告':
            if not any(k in e.raw for k in self.keys):return
        elif self.category not in ('全部','异常与警告') and self.category!=e.category:return
        if self.query and self.query not in e.raw.casefold():return
        if self.category=='全部' and not self.query and e.level>self.limit:return
        old=self.last
        fold=(self.limit<2 and not self.query and old is not None and
              old.scope==e.scope and old.group==e.group and old.tag==e.tag and
              0<=e.at-old.at<=10 and e.category!='恢复')
        self.last=e
        self.count=self.count+1 if fold else 1
        return fold,e.text()+(f'  ×{self.count}' if fold else ''),e.tag

def sessions(base):
    """On demand only. Exact evidence by SID; O6 files by time overlap."""
    from datetime import datetime
    from pathlib import Path
    import json
    base=Path(base)
    pieces=[]
    for path in (base/'日志').glob('*'):
        m=re.fullmatch(r'(截图|按键明细|运行日志)_(\d{8}_\d{6})_O6_[0-9a-f]{32}',path.name)
        if not m or path.is_symlink():continue
        try:
            start=datetime.strptime(m[2],'%Y%m%d_%H%M%S').timestamp()
            file=path/('运行日志.log' if m[1]=='运行日志' else '按键明细.txt')
            end=path.stat().st_mtime if m[1]=='截图' else file.stat().st_mtime
            pieces.append((start,end,m[1],path))
        except (OSError,ValueError):continue
    for p in sorted((base/'运行分析').glob('*.json'),reverse=True)[:100]:
        sid=p.stem
        if not re.fullmatch(r'\d{8}_\d{6}_[a-f0-9]{6}',sid) or p.is_symlink():continue
        items=[('会话摘要',p)]
        for label,f in [('复盘报告',p.with_suffix('.txt')),('增量证据',p.with_suffix('.x7')),('运行健康',base/'运行健康'/p.name)]:
            if f.exists() and not f.is_symlink():items.append((label,f))
        try:
            data=json.loads(p.read_bytes())
            start=float(data['wall_start85'])
            end=start+float(data['seconds'])
            items.extend((kind+' · 时间重叠',path) for t,u,kind,path in sorted(pieces) if t<=end+1 and u>=start-1)
        except (KeyError,ValueError,TypeError,OSError):pass
        yield sid,items
