"""Optional desktop publisher. No network or pipe writes on Tk."""
import json
import queue
import tempfile
import base64
import unicodedata
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from 配置与维护.运行状态 import duration85


def experience(es):
    if not es or es.start is None or es.last is None:
        return None
    points = []
    # Select the last confirmed sample per 10-second bucket. Retain gaps.
    for stamp, value, _ in reversed(es.hist):
        age = es.last.t - stamp
        if age > 600:
            break
        if age < 0:
            return None
        if not points or age >= points[-1][0]+10:
            points.append([round(age, 1), int(value)])
    lag = time.time()-es.last.t
    return dict(sampleAge=round(lag,2), windowSeconds=round(max(0,es.last.t-es.hist[0][0])) if es.hist else 0, average=es.rate_hour(), sampleSeconds=int(es.elapsed()), total=int(es.total()), uncertain=int(es.unconfirmed), pct=es.last.pct,
                exp=es.last.exp, r5=es.rate_window(300), r10=es.rate_window(600),
                eta=es.eta_sec(), points=points[::-1], gaps=es.gaps, delayed=not 0 <= lag <= 5)


def hud(ui, md, now):
    import re
    label = str(getattr(md,'name','') or '')[:64]
    mid = str(md.id)[:32] if md else ''
    output = dict(configured=label, configuredId=mid, observed=None, mismatch=False,
                  hp=None, mp=None, currentExp=None)
    record = vars(ui).get('_mobile_hud32')
    if not record:
        return output
    source,owner,label,data = record
    if (source[0]!=ui.mode or source[2]!=getattr(ui,'_source_epoch',0)
            or source[3]!=mid or owner is not vars(ui).get('_status85')):
        return output
    output['configured'] = str(label or output['configured'])[:64]
    stamp = data.get('_stamp60')
    if not isinstance(stamp,(int,float)) or not 0 <= now-stamp < 2:
        return output
    output['hudStamp'] = stamp
    if data.get('map'):
        output['observed'] = str(data['map'])[:64]
        output['mismatch'] = bool(data.get('checked60'))
    for k in ('HP','MP','EXP'):
        pair = data.get(k)
        if not isinstance(pair,(tuple,list)) or len(pair)!=2:
            continue
        ts = data.get('_read'+k,stamp)
        if not isinstance(ts,(float,int)) or not 0 <= now-ts < 2:
            continue
        if k=='EXP':
            if re.fullmatch(r'[0-9]{1,14}\s+[0-9]{1,3}(?:\.\d+)?%',str(pair[1])):
                output['currentExp'] = pair[1]
                output['currentExpStamp'] = ts
            continue
        match = re.fullmatch(r'(\d{1,7})/(\d{1,7})(?:\s+.*)?',str(pair[1]))
        if match:
            n,total=map(int,match.groups())
            if 0<=n<=total and total:
                output[k.lower()]=[n,total,k in data.get('_cached85',())]
                output[k.lower()+'Stamp']=ts
    return output


def location(ui,epoch,now,stamp=None):
    out=dict(platform=None,location='等待新帧',frame=stamp or 0)
    if not getattr(ui,'latest_lock',None) or not ui.latest_lock.acquire(False):
        return out
    try:
        if (not ui.latest or ui.latest[0] is None or
                getattr(ui,'_position_epoch85',None)!=epoch):
            return out
        if stamp is None:
            stamp=getattr(ui,'last_arrival',0)
        elif ui._observed_arrival!=(ui.engine,stamp):
            engine,arrival=ui._observed_arrival
            if engine is not ui.engine or arrival<=stamp or arrival!=getattr(ui,'last_arrival',None):
                return out
            stamp=arrival
        out['frame']=stamp
        if not 0<=now-stamp<.35:
            return out
        st=ui.latest[1]
        if not getattr(st,'ok',False):
            out['location']='定位中'
        elif getattr(st,'on_ladder',False):
            out['location']='梯子'
        elif st.platform is not None and st.pid is not None:
            out.update(platform=str(st.pid)[:16],location='平台')
        else:
            out['location']='空中'
        return out
    finally:
        ui.latest_lock.release()


def details(ui,md,epoch,now,stamp=None):
    info=hud(ui,md,now)
    info.update(location(ui,epoch,now,stamp))
    def normalized(text):
        return ''.join(unicodedata.normalize('NFKC',text).split()).casefold()
    observed,configured=info['observed'],info['configured']
    info['checking']=bool(observed and configured and not configured.isdigit()
                          and normalized(observed)!=normalized(configured) and not info['mismatch'])
    if info['checking']:
        info.update(platform=None,location='地图核对中')
    if info['mismatch']:
        info.update(platform=None,location='请核对地图')
    return info


def capture(ui, now):
    if getattr(ui,'_closing',False):
        return dict(state='closed',stamp=now)
    if ui.mode=='preview':
        epoch=getattr(ui,'_source_epoch',0)
        return dict(state='preview',stamp=now,epoch=epoch,
                    **details(ui,getattr(ui,'md',None),epoch,now))
    if ui.mode != 'bot':
        return dict(state='idle',stamp=now)
    channel,row = ui._dashboard_status85
    if (channel is None or not channel.current(ui) or not row or
            row.epoch != channel.epoch or not row.fresh(now) or not row.engine):
        return dict(state='stale',stamp=now)
    runner = ui.bot_obj
    md = getattr(runner,'md',None)
    summary = vars(ui).get('_dashboard_exp85')
    xp = experience(ui.exp_stats) if (summary and summary[0] is channel
                                        and summary[1] is ui.exp_stats) else None
    if not channel.current(ui) or runner is not ui.bot_obj:
        return dict(state='stale',stamp=now)
    return dict(stamp=row.stamp,seq=row.seq,epoch=row.epoch,
                state='manual' if row.manual else 'paused' if row.paused else 'running',
                mode=row.mode,elapsed=int(duration85(ui)),**details(ui,md,row.epoch,now,row.frame),
                mapName=str(md.name or '')[:64] if md else '',
                mapId=str(md.id)[:32] if md else '',xp=xp,
                queue=row.queue,paint=round(row.paint_ms,2),
                render=row.render,errors=channel.errors)


def frame_ref(ui,msg):
    # Only the active game feed. Do not capture a desktop or wait for a producer.
    if not msg.get('frame') or not ui.latest_lock.acquire(False):
        return None
    try:
        if (ui.latest and ui._position_epoch85==msg.get('epoch') and
                ui.last_arrival==msg['frame'] and getattr(ui,'_source_epoch',0)==msg['epoch']):
            return ui.latest[0]
    finally:
        ui.latest_lock.release()


PROFILES={'eco':(540,338,58,.85),'standard':(720,450,68,.45),'hd':(960,600,78,.30)}


def thumbnail(frame,profile='standard'):
    import cv2
    if frame.ndim!=3 or frame.shape[2]!=3 or frame.dtype.name!='uint8':
        return None
    h,w=frame.shape[:2]
    width,height,quality,_=PROFILES[profile]
    ratio=min(1,width/w,height/h)
    if ratio<1:
        frame=cv2.resize(frame,(max(1,int(w*ratio)),max(1,int(h*ratio))),interpolation=cv2.INTER_LINEAR)
    ok,data=cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,quality])
    if ok and data.size<=180000:
        return base64.b64encode(data).decode('ascii')


class LiveControl:
    """Only the desktop owns the grant. Never restore a command after restart."""
    def __init__(self,device):
        from mobile85.gateway import store_path,MONTH,sqlite3,closing
        if not device.startswith('device-'):
            raise ValueError('需要配对设备')
        with closing(sqlite3.connect(store_path(),timeout=.3)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            now=time.time()
            row=db.execute('SELECT hash,until FROM trust WHERE kind=? AND until>?',(device,now)).fetchone()
            if not row:
                raise ValueError('设备已失效')
            db.execute('CREATE TABLE IF NOT EXISTS controls5(ticket TEXT UNIQUE,device TEXT,action TEXT,stamp REAL,created REAL,result TEXT)')
            db.execute('''CREATE TABLE IF NOT EXISTS control_grant5(
                slot INTEGER PRIMARY KEY CHECK(slot=1), device TEXT, binding TEXT,
                serial TEXT, issued REAL, expires REAL)''')
            db.execute('''CREATE TRIGGER IF NOT EXISTS forget_control5 AFTER DELETE ON trust
                BEGIN DELETE FROM control_grant5 WHERE device=OLD.kind; END''')
            serial=secrets.token_hex(16)
            expires=min(row[1],now+MONTH)
            db.execute('INSERT OR REPLACE INTO control_grant5 VALUES(1,?,?,?,?,?)',
                       (device,row[0],serial,now,expires))
        self._init(device,serial,expires)

    @classmethod
    def restore(cls):
        from mobile85.gateway import store_path,current_control,sqlite3,closing
        if not store_path().is_file():
            return None
        with closing(sqlite3.connect(store_path(),timeout=.25)) as db:
            saved=current_control(db)
        if saved:
            grant=cls.__new__(cls)
            grant._init(*saved)
            return grant

    def _init(self,device,serial,expires):
        self.device=device
        self.serial=serial
        self.expires=expires
        self.until=time.monotonic()+max(0,expires-time.time())
        self.context=None
        self.notice='电脑已授权'
        self.block=0

    def publish(self,ui,msg,now):
        from mobile85.gateway import store_path,digest,live_actions,current_control
        from contextlib import closing
        import sqlite3
        if now>=self.until or getattr(ui,'_closing',False):
            return False
        runner=getattr(ui,'bot_obj',None)
        state=msg['state']
        ctx=tuple(msg.get(k) for k in ('epoch','run','state','observed','configuredId','configured','checking','mismatch'))+(getattr(ui,'plan',None),id(runner))
        if ctx!=self.context:
            self.context=ctx
            self.ticket=secrets.token_urlsafe(24)
        with closing(sqlite3.connect(store_path(),timeout=0)) as db, db:
            valid=current_control(db)
            if not valid or valid[:2]!=(self.device,self.serial):
                return False
            command=db.execute("SELECT action,stamp FROM controls5 WHERE ticket=? AND result='pending'",(digest(self.ticket),)).fetchone()
            if not command:
                msg['_live']=dict(ticket=self.ticket,serial=self.serial,device=self.device,until=self.until,notice=self.notice)
                return True
            action,stamp=command
            db.execute('BEGIN IMMEDIATE')
            if current_control(db)!=valid:
                return False
            row=dict(msg,hudTTL=2000-1000*(now-(msg.get('hudStamp') or 0)))
            ok=(0<=now-stamp<1.5 and now>=self.block and now<self.until and action in live_actions(row)
                and 0<=now-msg['stamp']<2 and not getattr(ui,'_checking85',None)
                and getattr(ui,'_cd_job',None) is None)
            if action=='start':
                ok=ok and ui.mode=='preview' and not ui.v_dry.get() and getattr(ui,'md',None) is not None
            elif action in ('pause','resume'):
                ok=ok and runner is not None and bool(runner.motion.paused)==(action=='resume')
            else:
                ok=ok and ui.mode=='bot' and runner is not None
            db.execute('UPDATE controls5 SET result=? WHERE ticket=?',('dispatch' if ok else 'rejected',digest(self.ticket)))
        self.context=None
        self.notice='未执行，请检查电脑状态'
        if ok:
            self.block=now+2
            self.notice='已交给电脑，请核对运行状态'
            ui.log('手机授权操作 · '+action)
            if action=='start':
                ui.start_bot()
            elif action=='stop':
                ui.stop_bot()
            else:
                ui.toggle_pause()
        return True


class Bridge:
    def __init__(self, port=18785, replay=False, *, quiet=False):
        self.live=None
        self.next_at = 0
        self.channel = None
        self.mode = None
        self.run = None
        self.errors = 0
        self.slot = queue.Queue(maxsize=1)
        self.stop = threading.Event()
        args = [sys.executable,'-I','-B','-X','utf8',str(Path(__file__).with_name('gateway.py')),str(port)]
        self.demand=tempfile.TemporaryDirectory(prefix='astra-view-')
        self.signal=Path(self.demand.name)/'requested'
        self.until=0
        self.profile='standard'
        self.fast_at=0
        self.leases={}
        self.first_view=threading.Event()
        args.append(str(self.signal))
        if replay:
            args.append('--replay')
        options = {}
        if quiet:
            options.update(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            self.child = subprocess.Popen(args,stdin=subprocess.PIPE,bufsize=0,**options)
        except Exception:
            self.demand.cleanup()
            raise
        self.thread = threading.Thread(target=self._send,name='Astra只读发布',daemon=True)
        try:
            self.thread.start()
        except Exception:
            self.child.stdin.close()
            self.child.wait(timeout=3)
            raise

    def tick(self, ui):
        now = time.monotonic()
        channel = vars(ui).get('_status85')
        if self.stop.is_set():
            return
        urgent=self.first_view.is_set()
        if urgent:
            self.first_view.clear()
        if not urgent and channel is self.channel and now < self.next_at and self.mode == ui.mode:
            if now>=self.fast_at and ui.mode in ('preview','bot') and self.slot.empty():
                self.fast_at=now+.1
                try:
                    epoch=getattr(ui,'_source_epoch',0)
                    if ui.mode=='bot' and (not channel or not channel.current(ui) or channel.epoch!=epoch):
                        return
                    md=getattr(ui if ui.mode=='preview' else ui.bot_obj,'md',None)
                    info=details(ui,md,epoch,now)
                    self.slot.put_nowait(dict(position=True,epoch=epoch,run=self.run if ui.mode=='bot' else None,
                        **{k:info.get(k) for k in ('frame','location','platform','observed','configuredId','checking','mismatch','hudStamp')}))
                except Exception:
                    self.errors+=1
            return
        self.mode = ui.mode
        self.next_at = now+(PROFILES[self.profile][3] if now<self.until else .45)
        try:
            if channel is not self.channel:
                self.channel = channel
                self.run = secrets.token_hex(8) if channel else None
            msg = capture(ui,now)
            if now<self.until and msg.get('frame') and 0<=now-msg['frame']<.35:
                msg['_image']=frame_ref(ui,msg)
            if 'seq' in msg:
                msg['run'] = self.run
                book=vars(ui).get('log_book85')
                if book is not None and vars(ui).get('_log_owner85')==id(getattr(ui,'bot_obj',None)):
                    msg['logEvents']=[[round(t*1000),code,level] for t,code,level in book.notices
                                      if 0<=now-t<=60]
        except Exception:
            self.errors += 1
            msg = dict(state='stale',stamp=now)
        try:
            self.slot.get_nowait()
        except queue.Empty:
            pass
        if getattr(self,'live',None):
            try:
                import sqlite3
                if not self.live.publish(ui,msg,now):
                    self.live=None
            except sqlite3.OperationalError:
                self.errors+=1
            except Exception:
                self.live=None
                self.errors+=1
        self.slot.put_nowait(msg)

    def _send(self):
        try:
            with self.child.stdin as pipe:
                while not self.stop.is_set():
                    try:
                        msg = self.slot.get(timeout=.1)
                    except queue.Empty:
                        continue
                    frame=msg.pop('_image',None)
                    try:
                        now=time.monotonic()
                        for profile in PROFILES:
                            flag=self.signal.with_suffix('.'+profile)
                            if flag.exists():
                                flag.unlink()
                                fresh=self.leases.get(profile,0)<=now
                                self.leases[profile]=now+3
                                if fresh:
                                    self.first_view.set()
                        active=[k for k,v in self.leases.items() if v>now]
                        if active:
                            self.profile=min(active,key=lambda k:PROFILES[k][3])
                            self.until=max(self.leases.values())
                        if frame is not None and 0<=now-msg['frame']<.35:
                            msg['images']={k:thumbnail(frame,k) for k in active}
                    except Exception:
                        self.errors+=1
                    finally:
                        del frame
                    try:
                        data = json.dumps(msg,allow_nan=False,ensure_ascii=False).encode()+b'\n'
                    except (ValueError,TypeError):
                        self.errors += 1
                        continue
                    while data:
                        n = pipe.write(data)
                        if not n:
                            raise BrokenPipeError()
                        data = data[n:]
        except OSError:
            print('移动只读服务已断开，桌面继续运行。')
        finally:
            self.stop.set()

    def close(self):
        self.stop.set()
        self.thread.join(.5)
        try:
            self.child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.child.terminate()
            self.child.wait(timeout=2)
        self.thread.join(1)
        self.demand.cleanup()
        return not self.thread.is_alive() and self.child.returncode == 0
