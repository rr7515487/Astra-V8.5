"""后台扫描会话。保留 Motion 的兼容字段，锁与线程只有一个管理者。"""
import threading
import time


def freeze_result(stamp, visible, image, confirmed):
    """复制轨迹标量。画面和框沿用原引用。"""
    return (stamp,
            tuple((t.tid, *t.feet, t.last_update, t.misses) for t in visible),
            image, confirmed,
            tuple((t.tid, getattr(t, 'vx', 0)) for t in visible if not t.misses))


def session(owner):
    current = vars(owner).get('_scanner85')
    if current is None:
        current = vars(owner).setdefault('_scanner85', ScanSession())
    return current


class ScanSession:
    """不持有 Motion。短锁保护状态切换与发布，等待退出在锁外。"""
    def __init__(self):
        self.gate = threading.RLock()
        self.loading = None
        self.ready85=threading.Condition(self.gate)

    @staticmethod
    def _clear(owner):
        owner._direct_player_frame = None
        owner._mob_result = None
        owner._route_frames = ()
        owner.player_view = None
        owner.drops_seen = (0, None)
        owner.drops_world = []
        owner._nav_player = None
        owner._overlay60 = None
        owner._decision70 = None
        owner.mob_result_captured_at = None

    def start(self, owner):
        with self.gate:
            if getattr(owner, '_sthread', None) is not None or self.loading is not None:
                return
            self.loading = ticket = object()
        try:
            detector = owner._mob_detector()
        except BaseException:
            with self.gate:
                self.loading = None
            raise
        with self.gate:
            cancelled = self.loading is not ticket
            self.loading = None
            if cancelled or detector is None:
                return
            self._clear(owner)
            owner._slock = threading.Lock()
            owner._sstop = False
            try:
                worker = threading.Thread(target=self._run, args=(owner,), daemon=True)
                owner._sthread = worker
                worker.start()
            except BaseException:
                owner._sstop = True
                if not getattr(owner, '_sthread', None) or not owner._sthread.is_alive():
                    owner._sthread = None
                raise

    def _run(self, owner):
        try:
            owner._scan_loop()
        finally:
            with self.gate:
                if owner._sthread is threading.current_thread():
                    owner._sstop = True
                    self._clear(owner)

    def stop(self, owner):
        from 配置与维护.运行状态 import retire
        with self.gate:
            if self.loading is not None:
                self.loading = False  # 等旧加载完成后才允许再次启动
            worker = getattr(owner, '_sthread', None)
            owner._sstop = True
            self._clear(owner)
        if retire(worker):
            with self.gate:
                if getattr(owner, '_sthread', None) is worker:
                    owner._sthread = None

    def active(self, owner, stop):
        worker = getattr(owner, '_sthread', None)
        return (not owner._sstop and not stop.is_set()
                and (worker is None or worker is threading.current_thread()))

    def put(self, owner, stop, valid, **fields):
        with self.gate:
            if not self.active(owner, stop) or not valid():
                return False
            result=fields.get('_mob_result')
            if result is not None:
                old=getattr(owner,'_mob_result',None)
                if old is not None and result[0]<=old[0]:return False
                # Timestamped decision packets include a confirmation field.
                if len(result)>=4 and not 0<=time.monotonic()-result[0]<.350:return False
            vars(owner).update(fields)
            if result is not None:self.ready85.notify_all()
            return True

    def wait_result85(self,owner,previous,timeout=.025):
        # A wakeup only requests another decision cycle, never authorizes an action.
        def changed():
            result=getattr(owner,'_mob_result',None)
            return (result is not None and result is not previous
                    and 0<=time.monotonic()-result[0]<.350)
        with self.ready85:
            return self.ready85.wait_for(changed,timeout)

    def pose(self, owner, stop, valid, stamp, frame, pose):
        from 配置与维护.运行状态 import publish
        with self.gate:
            return (self.active(owner, stop) and valid()
                    and publish(owner, stamp, frame, pose))



def drop_writer(owner, stop):
    """同步预览继续原地更新。后台计算耗时不占会话锁，提交时复核来源。"""
    from .观测发布 import source
    scanner = vars(owner).get('_scanner85')
    if scanner is None or getattr(owner, '_sthread', None) is None:
        return vars(owner).update
    per = getattr(owner, 'per', None)
    origin = source(per)

    def valid():
        return getattr(owner, 'per', None) is per and source(per) == origin

    def write(**fields):
        return scanner.put(owner, stop, valid, **fields)

    return write
