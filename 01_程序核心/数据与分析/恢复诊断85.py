"""会话内的旁路观测。仅后台线程写文件，绝不注入动作。"""
import json
import sys
import threading
import time
from collections import deque
from pathlib import Path


def note(owner, event, *data):
    try:
        watch = getattr(owner, '_recovery85', None)
        if watch is not None:
            watch.record(event, *data)
    except Exception:
        pass


class Watch:
    def __init__(self, root, sid):
        self.path = Path(root) / '恢复诊断' / (sid + '.jsonl')
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.run, daemon=True, name='恢复诊断85')
        self.owner = threading.get_ident()
        self.queue = deque(maxlen=4096)
        self.beats = {}
        self.warned = set()
        self.pending = None
        self.last = None
        self.ladder = False
        self.serial = self.consumed = self.dropped = self.errors = 0
        self.lock = threading.Lock()

    def record(self, event, *data):
        with self.lock:
            if self.stop.is_set():
                return
            tid = threading.get_ident()
            if event in ('decision','action','route') and tid != self.owner:
                return
            now = time.monotonic()
            if event in ('capture','scan','route'):
                self.beats[event] = (now,tid)
                return
            self.serial += 1
            self.queue.append((self.serial,now,event,data))

    def finish(self, reason, now):
        row = self.pending
        self.pending = None
        if row:
            row['end'] = reason
            row['total_ms'] = round((now-row['start'])*1000,3)
            if reason == 'accepted':
                for stage in ('pose','snapshot','decision'):
                    row[stage+'_to_action_ms'] = round((now-row[stage])*1000,3)
            self.write(row)

    def consume(self, seq, now, event, data):
        if seq != self.consumed+1:
            self.dropped += seq-self.consumed-1
            self.reset('overflow',now)
        self.consumed = seq
        if event == 'reset':
            self.reset('interrupted',now)
            return
        if event == 'pose':
            world, pid, ladder, found, stamp, frame = data
            if self.last != world:
                self.reset('map',now)
                self.last = world
            exit_ladder = self.ladder and not ladder and pid is not None
            if ladder or pid is not None:
                self.ladder = ladder
            if ladder:
                self.finish('ladder',now)
                return
            if exit_ladder or not found:
                if exit_ladder or (self.pending and 'pose' in self.pending):
                    self.finish('lost_again',now)
                if not self.pending:
                    self.pending = dict(kind='exit' if exit_ladder else 'lost',
                                        map=world, pid=pid, start=now, start_frame=frame)
            if found and self.pending and 'pose' not in self.pending and 0<=now-stamp<.350:
                self.pending.update(pose=now, stamp=stamp, frame=frame, pid=pid)
            return
        row = self.pending
        if not row or 'pose' not in row:
            return
        if event == 'snapshot':
            stamp, = data
            if stamp>=row['stamp'] and 0<=now-stamp<.350:
                row.setdefault('snapshot',now)
                row.setdefault('first_stamp',stamp)
        elif event == 'decision':
            stamp, trusted = data
            if trusted and 'snapshot' in row and stamp is not None and stamp>=row['first_stamp'] and 0<=now-stamp<.350:
                row.setdefault('decision',now)
                row['used_stamp'] = stamp
            else:
                row.pop('used_stamp',None)
        elif event == 'action' and 'used_stamp' in row and 0<=now-row['used_stamp']<.350:
            row.update(action=data[0],accepted=now)
            self.finish('accepted',now)

    def reset(self, reason, now):
        self.finish(reason,now)
        self.ladder = False
        self.last = None

    def inspect(self, now):
        beats = self.beats.copy()
        for name,(stamp,tid) in beats.items():
            if now-stamp < 3:
                self.warned.discard(name)
            elif name not in self.warned:
                self.warned.add(name)
                stacks = {}
                for ident,frame in sys._current_frames().items():
                    lines = stacks[str(ident)] = []
                    while frame and len(lines)<16:
                        lines.append((Path(frame.f_code.co_filename).name,frame.f_code.co_name,frame.f_lineno))
                        frame = frame.f_back
                self.write(dict(kind='stall',thread=name,at=now,beats=beats,stacks=stacks))
        if self.pending and now-self.pending['start']>=10:
            self.finish('timeout',now)

    def write(self, row):
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            if self.path.exists() and self.path.stat().st_size>=2*1024*1024:
                self.path.replace(self.path.with_suffix('.prev'))
            with self.path.open('a',encoding='utf8') as f:
                f.write(json.dumps(dict(row,wall=time.time()),ensure_ascii=False,default=str)+'\n')
        except Exception:
            self.errors += 1

    def run(self):
        due = 0
        while True:
            done = self.stop.wait(.2)
            try:
                for _ in range(len(self.queue)):
                    self.consume(*self.queue.popleft())
                now = time.monotonic()
                if done:
                    self.finish('stop',now)
                    self.write(dict(kind='stop',dropped=self.dropped,errors=self.errors))
                    return
                self.inspect(now)
                if now>=due:
                    self.write(dict(kind='pulse',at=now,beats=self.beats.copy(),dropped=self.dropped,errors=self.errors))
                    due = now+10
            except Exception:
                self.errors += 1
                self.pending = None
                if done:
                    return

    def close(self):
        with self.lock:
            self.stop.set()
        self.worker.join(.4)
