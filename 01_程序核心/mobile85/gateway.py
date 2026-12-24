"""Loopback only. Publish through a private HTTPS proxy, never expose a LAN port."""
import hmac
import json
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


import hashlib
import os
import re
import sqlite3
from contextlib import closing
from http.cookies import SimpleCookie, CookieError

COOKIE = '__Host-AstraView'
MONTH = 30*86400


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def store_path():
    return Path(os.environ['LOCALAPPDATA'])/'AstraMobile85'/'trusted.sqlite3'


def issue(host):
    path = store_path()
    path.parent.mkdir(exist_ok=True)
    code = secrets.token_urlsafe(32)
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS trust(kind TEXT PRIMARY KEY, host TEXT, hash TEXT, until REAL)')
        db.execute('REPLACE INTO trust VALUES(?,?,?,?)', ('code',host,digest(code),time.time()+120))
    return code


def offer45(host):
    """One local offer shared by the QR and the six-digit entry."""
    path=store_path()
    path.parent.mkdir(exist_ok=True,parents=True)
    ticket=secrets.token_urlsafe(32)
    pin=f'{secrets.randbelow(1000000):06d}'
    uid=secrets.token_hex(12)
    with closing(sqlite3.connect(path,timeout=.5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS trust(kind TEXT PRIMARY KEY, host TEXT, hash TEXT, until REAL)')
        db.execute("""CREATE TABLE IF NOT EXISTS pairing45(
            uid TEXT PRIMARY KEY, host TEXT, qr TEXT, pin TEXT, expires REAL, tries INTEGER,
            claim TEXT, label TEXT, approved INTEGER)""")
        db.execute('DELETE FROM trust WHERE kind=?',('code',))
        db.execute('DELETE FROM pairing45')
        db.execute('INSERT INTO pairing45 VALUES(?,?,?,?,?,5,NULL,NULL,0)',
                   (uid,host,digest(ticket),digest(uid+pin),time.time()+120))
    return uid,ticket,pin


def local45(uid, choice='read', label=None):
    with closing(sqlite3.connect(store_path(),timeout=.25)) as db, db:
        if choice=='cancel':
            db.execute('DELETE FROM pairing45 WHERE uid=?',(uid,))
            return
        if choice=='approve':
            return db.execute("""UPDATE pairing45 SET approved=1
                WHERE uid=? AND label=? AND claim IS NOT NULL AND approved=0 AND expires>?""",
                (uid,label,time.time())).rowcount==1
        return db.execute('SELECT label,approved FROM pairing45 WHERE uid=? AND expires>?',
                          (uid,time.time())).fetchone()


def exchange45(host, value, poll=False):
    if not store_path().is_file():
        return 401,None
    with closing(sqlite3.connect(store_path(),timeout=.5)) as db, db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pairing45'").fetchone():
            return 401,None
        db.execute('BEGIN IMMEDIATE')
        now=time.time()
        row=db.execute('SELECT uid,qr,pin,tries,claim,approved FROM pairing45 WHERE host=? AND expires>? AND expires<=?',
                       (host,now,now+120)).fetchone()
        if not row:
            return 401,None
        uid,qr,pin,tries,claim,approved=row
        if poll:
            if not claim or not hmac.compare_digest(claim,digest(value)):
                return 401,None
            if not approved:
                return 202,None
            device=secrets.token_urlsafe(32)
            db.execute('INSERT INTO trust VALUES(?,?,?,?)',
                       ('device-'+secrets.token_hex(6),host,digest(device),now+MONTH))
            db.execute('DELETE FROM pairing45 WHERE uid=?',(uid,))
            return 204,device
        if claim:
            return 401,None
        if len(value)==6:
            if not re.fullmatch('[0-9]{6}',value):
                return 400,None
            if tries<=0:
                return 429,None
            if not hmac.compare_digest(pin,digest(uid+value)):
                db.execute('UPDATE pairing45 SET tries=tries-1 WHERE uid=?',(uid,))
                return (429 if tries==1 else 401),None
        elif not hmac.compare_digest(qr,digest(value)):
            return 401,None
        handle=secrets.token_urlsafe(32)
        label=secrets.token_hex(3).upper()
        db.execute('UPDATE pairing45 SET qr=NULL,pin=NULL,claim=?,label=? WHERE uid=?',
                   (digest(handle),label,uid))
        return 202,dict(handle=handle,label=label)


def devices():
    path=store_path()
    if not path.exists():
        return []
    with closing(sqlite3.connect(path,timeout=.5)) as db:
        return db.execute("SELECT kind,until FROM trust WHERE kind!='code' AND until>? ORDER BY until DESC",(time.time(),)).fetchall()


def revoke(kind=None):
    if store_path().exists():
        with closing(sqlite3.connect(store_path(),timeout=1)) as db, db:
            if kind is None:
                db.execute('DELETE FROM trust')
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='pairing45'").fetchone():
                    db.execute('DELETE FROM pairing45')
            else:
                db.execute("DELETE FROM trust WHERE kind=? AND kind!='code'",(kind,))


def trusted(host, token, action='check'):
    if not token or not re.fullmatch('[A-Za-z0-9_-]{43}', token):
        return False
    try:
        path = store_path()
        if not path.is_file():
            return False
        with closing(sqlite3.connect(path,timeout=.25)) as db, db:
            if action=='pair':
                consumed = db.execute("DELETE FROM trust WHERE kind='code' AND host=? AND hash=? AND until>?",
                                      (host,digest(token),time.time()))
                if consumed.rowcount!=1:
                    return False
                device = secrets.token_urlsafe(32)
                db.execute('REPLACE INTO trust VALUES(?,?,?,?)', ('device-'+secrets.token_hex(6),host,digest(device),time.time()+MONTH))
                return device
            args = (host,digest(token))
            if action=='logout':
                db.execute("DELETE FROM trust WHERE kind!='code' AND host=? AND hash=?",args)
                return True
            record=db.execute("SELECT kind FROM trust WHERE kind!='code' AND host=? AND hash=? AND until>?",
                                   (*args,time.time())).fetchone()
            return (record[0] if record else None) if action=='identify' else bool(record)
    except (OSError,sqlite3.Error,KeyError):
        if action=='identify':
            raise
        return False


class Gateway(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, port, replay=False):
        self.page = Path(__file__).with_name('index.html').read_bytes()
        self.boot=secrets.token_hex(10)
        self.latest = None
        self.position = None
        self.secret = secrets.token_urlsafe(16)
        self.expires = time.monotonic()+28800
        self.replay = replay
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(('127.0.0.1',port), Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        request.settimeout(3)
        try:
            super().process_request(request,address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self,*args):
        try:
            super().process_request_thread(*args)
        finally:
            self.slots.release()

    def locate(self):
        row=self.position
        now=time.monotonic()
        if not row:
            return {}
        keys=('epoch','run','observed','configuredId','checking','mismatch','platform','location')
        data={k:row.get(k) for k in keys}
        age=(now-(row.get('frame') or 0))*1000
        if not 0<=now-(row.get('hudStamp') or 0)<2:
            return {}
        if not 0<=age<350 or data['checking'] or data['mismatch'] or not data['observed']:
            data.update(platform=None,location='等待新帧')
        else:
            data['ms']=int(age)+1
        return data

    def snapshot(self,view=False):
        row = self.latest
        now = time.monotonic()
        if not row or not 0 <= now-row['stamp'] <= 2:
            return dict(state='stale')
        result = row.copy()
        images=result.pop('images',{})
        image=result.pop('jpeg',None)
        if isinstance(view,str):
            image=images.get(view)
            if image:
                result['quality']=view
        result['age'] = round((now-result.pop('stamp'))*1000)
        frame = result.pop('frame',0)
        if frame:
            ms = (now-frame)*1000
            if view and image and 0<=ms<1500:
                result['jpeg']=image
            result['frameMs'] = int(ms)+1 if ms >= 0 else None
            if not 0 <= ms < 350:
                result['platform'] = None
                result['location'] = '等待新帧'
        for key in ('hud','hp','mp','currentExp'):
            stamp=result.pop(key+'Stamp',None)
            if stamp is None:
                continue
            remaining=int(2000-(now-stamp)*1000)
            if not 0<remaining<=2000:
                if key=='hud':
                    result.update(observed=None,mismatch=False,checking=False,platform=None,location='等待新帧')
                else:
                    result[key]=None
            else:
                result[key+'TTL']=remaining
        return result


def demo_scope(signal, client):
    """Ephemeral display permission only, in this gateway's private directory."""
    if not signal or not client.startswith('device-'):
        return None
    try:
        row = json.loads(signal.with_suffix('.demo').read_text('utf8'))
        left = row['until'] - time.monotonic()
        if row['device'] == client and 0 < left <= 300:
            scope = dict(id=row['id'], seconds=int(left))
            remaining = row.get('sim_end',0) - time.monotonic()
            if 1 <= remaining <= min(60,left) and re.fullmatch('[0-9a-f]{16}',row.get('sim_id','')):
                scope['simulation'] = dict(id=row['sim_id'], seconds=int(remaining))
            return scope
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


# Simulation receipts only. Nothing here imports desktop code or publishes commands.
AUDIT_ROWS = 4096
AUDIT_DAYS = 30


def _ledger(db):
    db.execute('''CREATE TABLE IF NOT EXISTS demo43(
        n INTEGER PRIMARY KEY AUTOINCREMENT, stamp REAL, device TEXT,
        batch TEXT, event TEXT, request TEXT UNIQUE, tab TEXT, context TEXT,
        revision INTEGER, result TEXT)''')


def _log43(db, device, batch, event, request=None, tab=None, context=None, revision=0, result=None):
    n = db.execute('INSERT INTO demo43 VALUES(NULL,?,?,?,?,?,?,?,?,?)',
        (time.time(), device, digest(batch), event, request, tab, context, revision, result)).lastrowid
    # This table shares a database with trust. Never vacuum or replace that database.
    # Keep the newest 1001 rows even across clock jumps (one complete active batch).
    db.execute("""DELETE FROM demo43 WHERE n <= (
        SELECT n FROM demo43 ORDER BY n DESC LIMIT 1 OFFSET ?
    ) OR (stamp < ? AND n <= (
        SELECT n FROM demo43 ORDER BY n DESC LIMIT 1 OFFSET 1001
    ))""", (AUDIT_ROWS,time.time()-AUDIT_DAYS*86400))
    return n


def audit_permission(device, batch, event):
    with closing(sqlite3.connect(store_path(),timeout=.4)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        _ledger(db)
        _log43(db, device, batch, event)


def recent_audit():
    if not store_path().exists():
        return []
    with closing(sqlite3.connect(store_path(),timeout=.4)) as db, db:
        _ledger(db)
        rows = db.execute('SELECT n,stamp,device,event,result FROM demo43 ORDER BY n DESC LIMIT 80').fetchall()
        if any(not isinstance(stamp,(int,float)) or not 0 <= stamp < 32503680000
               or not isinstance(device,str) or not isinstance(event,str)
               for _,stamp,device,event,_ in rows):
            raise ValueError('模拟记录格式异常')
        return rows


def context43(server, data):
    return digest(json.dumps([server.boot]+[data.get(k) for k in
        ('run','epoch','state','observed','configuredId','checking','mismatch')]))


def receipt43(server, host, cookie, body):
    fields = {'batch','tab','request','context','revision','event'}
    if (not isinstance(body,dict) or set(body)!=fields or
            type(body['revision']) is not int or not 0<=body['revision']<1000 or
            body['event'] not in ('start','pause','resume','stop') or
            any(not isinstance(body[k],str) or not re.fullmatch('[0-9a-f]{%d}'%size,body[k])
                for k,size in [('tab',32),('request',32),('batch',16),('context',64)])):
        return 400, {}
    if not cookie or not store_path().is_file():
        return 401, {}
    with closing(sqlite3.connect(store_path(),timeout=.45)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        record = db.execute("SELECT kind FROM trust WHERE host=? AND hash=? AND until>?",
                            (host,digest(cookie),time.time())).fetchone()
        if not record or not record[0].startswith('device-'):
            return 401, {}
        device = record[0]
        scope = demo_scope(getattr(server,'signal',None),device) or {}
        batch = body['batch']
        if scope.get('simulation',{}).get('id')!=batch:
            return 403, {}
        _ledger(db)
        history = db.execute('SELECT event,tab,context,revision,result FROM demo43 WHERE batch=? AND device=? ORDER BY n DESC LIMIT 1',
                             (digest(batch),device)).fetchone()
        if not history or history[0]=='revoke':
            return 403, {}
        snapshot = server.snapshot()
        ctx = context43(server,snapshot)
        event,tab,request = body['event'],digest(body['tab']),digest(body['request'])
        if (body['context']!=ctx or snapshot.get('state') not in ('running','paused','preview','idle')
                or (event in ('start','resume') and (snapshot.get('checking') or
                    snapshot.get('mismatch') or not snapshot.get('observed')))):
            return 409, {}
        old = db.execute('SELECT n,device,batch,event,tab,context,revision,result FROM demo43 WHERE request=?',(request,)).fetchone()
        revision = body['revision']+1
        if old:
            if old[1:7]!=(device,digest(batch),event,tab,ctx,revision):
                return 409, {}
            return 200, dict(receipt=old[0],revision=old[6],result=old[7],duplicate=True)
        if history[3]!=body['revision'] or (history[1] and history[1:3]!=(tab,ctx)):
            return 409, {}
        previous = history[4] or snapshot['state']
        transitions = {'running':{'pause':'paused','stop':'stopped'},
                       'paused':{'resume':'running','stop':'stopped'},
                       'stopped':{'start':'running'},'preview':{'start':'running'},'idle':{'start':'running'}}
        result = transitions.get(previous,{}).get(event)
        if not result:
            return 409, {}
        n = _log43(db,device,batch,event,request,tab,ctx,revision,result)
        # Recheck after storage work. Cancellation removes the marker before taking
        # the SQLite lock. A later cancellation cannot undo a committed audit event.
        final = demo_scope(getattr(server,'signal',None),device) or {}
        if final.get('simulation',{}).get('id') != batch:
            db.rollback()
            return 403, {}
        if context43(server,server.snapshot()) != ctx:
            db.rollback()
            return 409, {}
        return 200, dict(receipt=n,revision=revision,result=result,duplicate=False)


def current_control(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='control_grant5'").fetchone():
        return None
    now=time.time()
    return db.execute("""SELECT g.device,g.serial,g.expires FROM control_grant5 g
      JOIN trust t ON t.kind=g.device AND t.hash=g.binding
      WHERE g.slot=1 AND g.issued<=? AND g.expires>? AND g.expires<=t.until
      AND g.expires<=g.issued+?""",(now,now,MONTH)).fetchone()


def revoke_control():
    if not store_path().is_file():
        return
    with closing(sqlite3.connect(store_path(),timeout=.5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='control_grant5'").fetchone():
            db.execute('DELETE FROM control_grant5')


def live_actions(row):
    state=row.get('state')
    if state=='running':
        return ['pause','stop']
    if state=='manual':
        return ['stop']
    ok=(row.get('observed') and row.get('configured') and not row.get('checking')
        and not row.get('mismatch') and row.get('hudTTL',0)>0)
    if state=='paused':
        return ['resume','stop'] if ok else ['stop']
    return ['start'] if state=='preview' and ok else []


def live_offer(row,device):
    grant=row.pop('_live',None)
    if not grant or device!=grant['device'] or time.monotonic()>=grant['until']:
        return None
    return dict(ticket=grant['ticket'],actions=live_actions(row),
                seconds=int(grant['until']-time.monotonic()),notice=grant['notice'])


def submit_live(server,host,cookie,body):
    if (not isinstance(body,dict) or set(body)!={'ticket','action'} or
        not all(isinstance(v,str) for v in body.values())):
        return 400
    device=trusted(host,cookie,'identify')
    if not device or server.replay:
        return 403
    row=server.snapshot()
    serial=(row.get('_live') or {}).get('serial')
    grant=live_offer(row,device)
    if not grant or body['ticket']!=grant['ticket'] or body['action'] not in grant['actions']:
        return 409
    with closing(sqlite3.connect(store_path(),timeout=.25)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        current=current_control(db)
        if not current or current[:2]!=(device,serial):
            return 403
        if not db.execute('INSERT OR IGNORE INTO controls5 VALUES(?,?,?,?,?,?)',
            (digest(grant['ticket']),device,body['action'],time.monotonic(),time.time(),'pending')).rowcount:
            return 409
        db.execute('DELETE FROM controls5 WHERE rowid <= (SELECT max(rowid)-2048 FROM controls5) OR created<?',(time.time()-30*86400,))
    return 202


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,status,body=b'',kind='text/plain',cookie=None):
        self.send_response(status)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; img-src data:; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if cookie:
            self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(body)

    def device(self):
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get('Cookie',''))
        except CookieError:
            return ''
        return jar[COOKIE].value if COOKIE in jar else ''

    def do_POST(self):
        if self.path not in ('/api/v1/pair','/api/v1/pair-status','/api/v1/logout','/api/v1/control','/api/v1/demo-receipt') or self.server.replay:
            return self.reply(501)
        host = self.headers.get('Host','')
        if (not re.fullmatch(r'[a-zA-Z0-9.-]+\.ts\.net:8443',host)
                or self.headers.get('Origin')!='https://'+host
                or self.headers.get('X-Astra-View')!='1'):
            return self.reply(403)
        if self.path=='/api/v1/control':
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=256 or self.headers.get_content_type()!='application/json':
                    return self.reply(400)
                code=submit_live(self.server,host,self.device(),json.loads(self.rfile.read(size)))
            except (ValueError,TypeError):
                code=400
            except (OSError,sqlite3.Error):
                code=503
            return self.reply(code)
        if self.path=='/api/v1/demo-receipt':
            try:
                length = int(self.headers.get('Content-Length','0'))
                if not 0 < length <= 768 or self.headers.get_content_type()!='application/json':
                    return self.reply(400)
                body = json.loads(self.rfile.read(length))
                code, result = receipt43(self.server,host,self.device(),body)
            except (ValueError,TypeError,RecursionError):
                return self.reply(400)
            except (OSError,sqlite3.Error):
                return self.reply(503)
            return self.reply(code,json.dumps(result).encode(),'application/json')
        if self.path in ('/api/v1/pair','/api/v1/pair-status'):
            polling=self.path.endswith('-status')
            size=self.headers.get('Content-Length')
            if size not in (('43',) if polling else ('6','43')):
                return self.reply(400)
            value=self.rfile.read(int(size)).decode('ascii','replace')
            if len(value)!=int(size):
                return self.reply(400)
            try:
                status,token=exchange45(host,value,polling)
                if status==401 and not polling and size=='43':
                    token=trusted(host,value,'pair')
                    status=204 if token else 401
            except (OSError,sqlite3.Error):
                return self.reply(503)
            if status!=204:
                return self.reply(status,json.dumps(token or {}).encode(),'application/json')
            ttl = MONTH
        else:
            if not trusted(host,self.device(),'logout'):
                return self.reply(401)
            token,ttl = '',0
        self.reply(204,cookie=f'{COOKIE}={token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={ttl}')

    def do_GET(self):
        if self.path == '/':
            return self.reply(200,self.server.page,'text/html')
        if self.path == '/jsQR.js':
            return self.reply(200,Path(__file__).with_name('jsQR.js').read_bytes(),'text/javascript')
        if self.path == '/app.js':
            return self.reply(200,Path(__file__).with_name('app.js').read_bytes(),'text/javascript')
        profile={'/api/v1/view':'standard','/api/v1/view/eco':'eco','/api/v1/view/hd':'hd'}.get(self.path)
        view=bool(profile)
        position=self.path=='/api/v1/position'
        if not view and not position and self.path != '/api/v1/status':
            return self.reply(404)
        client='temporary-'+self.server.boot
        if (time.monotonic() >= self.server.expires or not hmac.compare_digest(
                self.headers.get('Authorization','').encode(), ('Bearer '+self.server.secret).encode())):
            if self.server.replay or 'Authorization' in self.headers:
                return self.reply(401)
            try:
                client=trusted(self.headers.get('Host',''),self.device(),'identify')
            except (OSError,sqlite3.Error):
                return self.reply(503)
            if not client:
                return self.reply(401)
        if position:
            return self.reply(200,json.dumps(dict(boot=self.server.boot,**self.server.locate())).encode(),'application/json')
        if view and getattr(self.server,'signal',None):
            try:
                self.server.signal.with_suffix('.'+profile).touch()
            except OSError:
                return self.reply(503)
        data = dict(v=1,boot=self.server.boot,client=client,replay=self.server.replay,**self.server.snapshot(profile or False))
        live=live_offer(data,client)
        if live and not self.server.replay:
            data['control5']=live
        scope = demo_scope(getattr(self.server,'signal',None), client)
        if scope and not self.server.replay:
            if 'simulation' in scope:
                scope['simulation']['context'] = context43(self.server,data)
            data['demo41'] = scope
        return self.reply(200,json.dumps(data,allow_nan=False).encode(),'application/json')


def serve(port,replay,signal=None):
    with Gateway(port,replay) as server:
        server.signal=signal
        print('Astra V8.5 只读服务 http://127.0.0.1:%d/   8 小时访问密钥（请勿分享）'%server.server_port,flush=True)
        print(server.secret,flush=True)
        worker = threading.Thread(target=server.serve_forever,args=(.1,),daemon=True)
        worker.start()
        if signal:
            signal.with_suffix('.ready').touch()
        try:
            for line in sys.stdin.buffer:
                if time.monotonic() >= server.expires:
                    server.secret = secrets.token_urlsafe(16)
                    server.expires = time.monotonic()+28800
                    print('只读密钥已更新，请重新连接',flush=True)
                    print(server.secret,flush=True)
                row=json.loads(line)
                server.position=row
                if not row.get('position'):
                    server.latest=row
        finally:
            server.latest = None
            server.shutdown()
            worker.join()


if __name__=='__main__':
    serve(int(sys.argv[1]),'--replay' in sys.argv,Path(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2]!='--replay' else None)
