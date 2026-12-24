from 配置与维护 import 目录布局 as _layout
import time, threading, re
from pathlib import Path
import 战斗与巡逻.弹药商店 as ammo_shop


def shortage(text):
    text = re.sub(r'\s+', '', text)
    if re.search(r'(?:补充|充值)(?:完毕|成功|完成)|(?:已|无需|不必|不用)(?:补充|充值)',text):
        return False
    return bool(re.search(r'(子弹|飞镖|弹药|手里剑).{0,5}(不足|用完|耗尽|不够|补充|充值)|(没有|不足|请补充|缺少).{0,6}(子弹|飞镖|弹药|手里剑)',text.replace(' ','')))


def audit_crops(frame,state,point):
    x,y=state['exit']
    s=state.get('_scale',1.)
    def roi(a,b,c,d):
        return frame[max(0,round(b)):round(d),max(0,round(a)):round(c)].copy()
    return (roi(x+52*s,point[1]+1*s,x+80*s,point[1]+20*s),
            roi(x+161*s,y+44*s,x+244*s,y+62*s))

def audit_values(before,after):
    a,m=before
    b,n=after
    return (b-a if None not in (a,b) and 0<=a<b<=9999 else None,
            m-n if None not in (m,n) and 0<n<=m and m-n<=10000000 else None)

def audit_rows(pairs,b):
    try:
        from rapidocr_onnxruntime import RapidOCR
        import cv2
        ocr=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
        def number(img):
            if not img.size:return None
            rows,_=ocr(cv2.resize(img,None,fx=3,fy=3),use_det=False,use_cls=False)
            for row in rows or []:
                txt=str(row[-2]).replace(',','').strip()
                if txt.isascii() and txt.isdigit() and float(row[-1])>=.9:return int(txt)
        for left,right in pairs:
            inc,cost=audit_values([number(img) for img in left],[number(img) for img in right])
            b.log(f"会员补给 · 画面估算 本组增加 {inc or '未确认'}，金币支出 {cost if cost is not None else '未确认'}")
            if getattr(b,'journal',None):b.journal.event('补给读数',increase=inc,cost=cost)
    except Exception as exc:
        b.log(f"会员补给 · 读数未确认 {type(exc).__name__}，不重复充值")

class Supply:
    def __init__(self,c):
        self.next=time.monotonic()+(0 if c.AMMO_START else 60*max(1,c.AMMO_MINUTES))
        self.scan=0
        self.need=False
        self.busy=False
        self.last=False
        self.remote_retry_at=0.0
        self.remote_notice=None

    def _wait_for_agent(self,b,now,reason):
        self.remote_retry_at=now+10.0
        if self.remote_notice!=reason:
            self.remote_notice=reason
            b.log('会员补给 · '+reason+'；未发送补给操作，约 10 秒后重新检查')
        return False

    def watch(self,frame,log):
        try:
            if not hasattr(self,'ocr'):
                from rapidocr_onnxruntime import RapidOCR
                self.ocr=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
            rows,_=self.ocr(frame,use_cls=False)
            hit=any(float(r[2])>.8 and shortage(r[1]) for r in rows or [])
            if hit and not self.last:self.need=True
            self.last=hit
        except Exception as e:
            self.scan=float('inf')
            log(f'缺弹提示识别不可用，仍按时补给 {e}')
        finally:self.busy=False

    def tick(self,b,c,st):
        m=b.motion
        def abort():
            return (c.STOP_EVENT.is_set() or m.paused or m._lie_hit
                    or getattr(m,'lie_active',False) or getattr(m,'manual_takeover',False))
        if b.kb.dry or abort() or st.platform is None or st.on_ladder:return False
        now=time.monotonic()
        if now<self.remote_retry_at:
            return False
        if now<self.next and not (self.need and c.AMMO_ALERT):
            if c.AMMO_ALERT and now>=self.scan and not self.busy and b.per.frame is not None:
                f=b.per.frame
                h,w=f.shape[:2]
                self.scan=now+3
                self.busy=True
                threading.Thread(target=self.watch,args=(f[int(.76*h):int(.91*h),:int(.55*w)].copy(),b.log),daemon=True).start()
            return False
        # Refresh the read-only connection first. A reconnect may advertise a
        # new capability; never send shop input to an incompatible agent,
        # even when OCR found a shortage.
        try:
            link=c.remote_link(b.log)
            if link:
                link.call('ping')
                if int(link.info.get('ammo_shop',0) or 0)<6:
                    return self._wait_for_agent(b,now,'游戏机代理不支持会员弹药补给，请换支持补给的 Astra 代理')
        except Exception as exc:
            from 连接与构建.远程连接 import RemoteError
            if not isinstance(exc,(RemoteError,OSError,RuntimeError,ValueError,TypeError)):
                raise
            return self._wait_for_agent(b,now,'无法确认游戏机代理的补给支持')
        self.remote_retry_at=0.0
        self.remote_notice=None
        if abort():
            return False
        b.log('会员补给 · '+('发现缺弹提示' if self.need else '到时检查'))
        self.need=False
        retry_entry=False
        from 战斗与巡逻.控制入口 import phase
        phase(b,"补给")
        try:
            b._release_patrol_attack()
            b.kb.release_all()
            audit=[]
            screen={}
            capture=FreshScreen()
            initial_map=b.per.md
            initial_id=getattr(initial_map,'id',None)
            def changed():
                return b.per.md is not initial_map or getattr(b.per.md,'id',None)!=initial_id
            def read():
                if abort():raise RuntimeError('补给中断')
                b.per.read()
                f=b.per.frame
                if f is None or changed() or not capture.accept(getattr(b.per,'frame_captured_at',None)):
                    return {}
                if m.lie and m.lie.seen(f):
                    m._lie_hit=True
                    raise RuntimeError('出现测谎')
                state=ammo_shop.inspect(f,progress=True)
                screen.update(frame=f,state=state)
                pending=screen.get('pending')
                if pending and 'exit' in state and 'tab' not in state and '_scale' in state:
                    pos,prior=pending
                    if 'charge' not in state or abs(state['charge'][1]-pos[1])>5:
                        audit.append((prior,audit_crops(f,state,pos)))
                        screen.pop('pending',None)
                return state
            def send(a,p):
                if a=='charge' and '_scale' in screen.get('state',{}):
                    screen['pending']=(p,audit_crops(screen['frame'],screen['state'],p))
                if abort():raise RuntimeError('补给中断')
                if changed() or not capture.ready() or not m._game_focused():
                    raise RuntimeError('未确认新画面、原地图或游戏前台，未执行补给操作')
                if not capture.consume():
                    raise RuntimeError('前台确认时画面已过期，未执行补给操作')
                b.log('会员补给 · 准备复核：'+dict(expand='展开',member='会员',open='打开杂货店',tab='消耗',up='向上翻页',down='向下翻页',charge='充值',confirm='回车确认',exit='离开商店')[a])
                if link:link.call('ammo_step',action=a,point=p,hwnd=b.per.grabber.hwnd)
                else:ammo_shop.perform(b.per.grabber,b.kb,a,p,abort)
                b.log(f'会员补给 · 已执行：{a}，等待界面复核')
                # 翻页时代理已完成移开光标，立即抓图；旧帧只复查，不重复点击。
                if a not in ('down','up'):
                    c.STOP_EVENT.wait(max(.5,min(3,c.AMMO_WAIT_MS/1000)))
            count=run(read,send,max(0,min(5,c.AMMO_RETRIES)),b.log)
            if getattr(b,'journal',None):b.journal.event('补给复核',groups=count)
            if audit:threading.Thread(target=audit_rows,args=(audit,b),daemon=True).start()
            b.log(f'会员补给 · 确认界面变化 {count} 组，未核实库存' if count else
                  '会员补给 · 未识别到可充值项，无法确认库存是否已满')
        except Exception as e:
            if not c.STOP_EVENT.is_set():
                if str(e).startswith('识别会员入口：') and not getattr(self,'entry_retried',False) and not abort():
                    self.entry_retried=retry_entry=True
                    b.log('会员补给 · 未找到入口，未发送操作，5 秒后在站稳时重试一次')
                    return True
                if not m.paused or getattr(m,"manual_takeover",False):m.toggle_pause()
                b.log(f'会员补给暂停 · {e}，请检查商店后手动继续')
                if c.AMMO_SHOT and b.per.frame is not None:
                    try:
                        folder=_layout.locate(Path('日志/会员补给'))
                        folder.mkdir(exist_ok=True,parents=True)
                        c.cvio.imwrite(str(folder/time.strftime('%Y%m%d_%H%M%S.jpg')),b.per.frame)
                    except Exception as err:b.log(str(err))
                c.alert_beep()
        finally:
            if retry_entry:
                self.next=time.monotonic()+5
            else:
                self.entry_retried=False
                self.next=time.monotonic()+60*max(1,c.AMMO_MINUTES)
                self.scan=max(self.scan,time.monotonic()+60)
            try:m.reset_transient('会员补给')
            finally:phase(b,'重新感知','补给结束')
        return True


class FreshScreen:
    def __init__(self):
        self.last=self.current=None
    def accept(self,stamp,clock=time.monotonic):
        self.current=None
        if stamp is None or not 0<=clock()-stamp<=.5 or (self.last is not None and stamp<=self.last):
            return False
        self.last=self.current=stamp
        return True
    def ready(self,clock=time.monotonic):
        return self.current is not None and 0<=clock()-self.current<=.5
    def consume(self,clock=time.monotonic):
        ok=self.ready(clock)
        self.current=None
        return ok

def page_changed(old,new,direction):
    if "charge" in new and "charge" not in old:return True
    if direction not in new and "_list" not in old:return True
    start,end=old.get("_thumb"),new.get("_thumb")
    if start is not None and end is not None:
        delta=(end-start)*(1 if direction=="down" else -1)
        if delta>=2:return True
        if delta<=-2:return False
    if "_list" not in old or "_list" not in new:return False
    diff=ammo_shop.cv2.absdiff(old["_list"],new["_list"])
    return (diff>24).mean()>.03


def run(read,send,retries,log=lambda text:None):
    def wait(ok, stage):
        for n in range(retries+1):
            if n:time.sleep(.28)
            state=read()
            if ok(state):return state
        reason = "未识别到有效界面" if not state else "未出现预期控件或状态未变化"
        raise RuntimeError(f'{stage}：{reason}')
    state=wait(lambda s:'member' in s or 'expand' in s, '识别会员入口')
    if 'expand' in state:
        send('expand',state['expand'])
        state=wait(lambda s:'member' in s, '展开后识别会员')
    for key,nxt in [('member','open'),('open','tab'),('tab','exit')]:
        send(key,state[key])
        state=wait(lambda s:nxt in s and (nxt!='exit' or 'tab' not in s),
                   {'member':'检查会员面板','open':'检查商店','tab':'检查消耗栏'}[key])
    active=lambda s:'exit' in s and 'tab' not in s
    count=0
    scanning=False
    for _ in range(90):
        if not scanning and 'up' in state:
            direction='up'
        elif 'charge' in state:
            scanning=True
            pos=state['charge']
            same=lambda p: max(abs(a-b) for a,b in zip(pos,p))<=5
            send('charge',pos)
            dialog=wait(lambda s:'confirm' in s and same(s['confirm']), '检查充值确认框')
            send('confirm',dialog['confirm'])
            state=wait(lambda s:active(s) and not ('charge' in s and same(s['charge'])), '确认后复核')
            count+=1
            continue
        elif 'down' in state:
            scanning=True
            direction='down'
        else:
            send('exit',state['exit'])
            wait(lambda s:'member' in s or 'expand' in s, '退出商店后复核')
            return count
        before=state
        send(direction,before[direction])
        for check in range(retries+4):
            if check:time.sleep((.08,.16,.26)[check-1] if check<=3 else .28)
            state=read()
            if active(state) and page_changed(before,state,direction):
                log(f"会员补给 · 列表已移动 {before.get('_thumb')} → {state.get('_thumb')}，充值匹配 {state.get('_score')}")
                break
        else:
            raise RuntimeError(f"消耗栏点击 {direction} 后未确认移动，滑块 {before.get('_thumb')} → {state.get('_thumb')}，停止翻页")
    raise RuntimeError('翻页次数超限')
