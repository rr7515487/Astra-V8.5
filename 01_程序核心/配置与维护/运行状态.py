"""Lifetime fences for desktop callbacks and capture workers."""
import threading, math, time
from copy import deepcopy


def snapshot(cfg):
    # In particular, lists of skills and route dictionaries belong to the editor.
    return deepcopy(cfg)


def _pending(ui, stage, exc):
    ui._deferred80 = True
    ui._apply_error85 = stage
    ui._config_status85 = 'read_failed' if stage == '读取配置' else 'apply_rolled_back'
    ui.log(f"设置已保存，{stage}失败（{type(exc).__name__}）。请核对后重试生效。")
    return False


def _check_context(ui, cfg):
    if vars(ui).get('_closing') or vars(ui).get('mode') == 'bot':
        raise RuntimeError('当前不能应用设置')
    for attr, key in (('plan','PLAN'),('profile','PROFILE')):
        if key in cfg and attr in vars(ui) and cfg[key] != vars(ui)[attr]:
            raise ValueError('当前方案或角色已改变')


def commit_saved(ui, bot, cfg, *, refresh):
    """只在同一方案与角色中提交，失败时连同派生参数和检测器一起恢复。"""
    from 配置与维护 import 配置存储 as store
    stage = "校验配置"
    previous = {}
    missing = set()
    detectors = ('player_det', 'ladder_finder', '_mob_locator')
    refs = {k: vars(ui)[k] for k in detectors if k in vars(ui)}
    try:
        _check_context(ui, cfg)
        values = store.runtime_values(cfg, vars(bot))
        keys = set(values) | set(bot.MODE_SKILL_KEYS)
        for mapping in bot.MODE_OVERRIDES.values():
            keys.update(mapping)
        previous = {k: vars(bot)[k] for k in keys if k in vars(bot)}
        missing = keys.difference(previous)
        applied = snapshot(cfg)
        stage = "应用参数"
        ui.apply_config(cfg)
        if refresh:
            stage = "刷新模板"
            ui._template_cfg85 = cfg
            try:
                if ui._reload_templates() is False:
                    raise RuntimeError("模板未载入")
            finally:
                vars(ui).pop('_template_cfg85', None)
        stage = "复核方案"
        _check_context(ui, cfg)
    except Exception as exc:
        vars(bot).update(previous)
        for key in missing:
            vars(bot).pop(key, None)
        for key in detectors:
            if key in refs:
                setattr(ui, key, refs[key])
            else:
                vars(ui).pop(key, None)
        return _pending(ui, stage, exc)
    ui._applied80 = applied
    ui._deferred80 = False
    ui._apply_error85 = None
    ui._config_status85 = 'applied'
    return True


def retry_saved(ui, bot, path):
    """只读最新档案，不把编辑中的控件写回磁盘。"""
    from 配置与维护 import 配置存储 as store
    if not getattr(ui, '_deferred80', False):
        return True
    if getattr(ui, 'mode', None) == 'bot':
        return False
    try:
        cfg = store.normalize(store.read(path), strict=True)
    except Exception as exc:
        return _pending(ui, "读取配置", exc)
    return commit_saved(ui, bot, cfg, refresh=True)


def hold_workers(ui, token, bot):
    """在引擎交还所有权前保存真实句柄，关窗不依赖消息泵。"""
    motion = getattr(bot, 'motion', None)
    candidates = (
        ('感知', getattr(getattr(bot, 'per', None), '_athread', None)),
        ('扫描', getattr(motion, '_sthread', None)),
        ('辅助', getattr(motion, '_lie_thread80', None)),
        ('引擎', vars(ui).get('engine')),
    )
    ui._retiring85 = dict(token=token, since=time.monotonic(),
                          report=getattr(bot, '_shutdown85', None),
                          handles=[(k,t) for k,t in candidates if isinstance(t, threading.Thread)])


def pending_workers(ui):
    batch = vars(ui).get('_retiring85')
    if not batch:
        return []
    names = [k for k,t in batch['handles'] if t.is_alive()]
    report = batch['report']
    if isinstance(report, dict):
        report['pending'] = names
        report['threads_exited'] = not names
        ui._last_shutdown85 = report
    if not names:
        ui._retiring85 = None
    return names


def _run_gate(ui):
    return vars(ui).setdefault('_finish_gate85', threading.Lock())


def begin_run(ui):
    """Tk 取得新代次。引擎启动失败时也只能撤销本代。"""
    with _run_gate(ui):
        if vars(ui).get('_closing') or vars(ui).get('_active_run80') is not None or vars(ui).get('_retiring85'):
            return None
        from 配置与维护.状态快照 import Channel
        ui._active_run80 = object()
        ui._status85 = Channel(ui._active_run80,getattr(ui,'_source_epoch',0))
        return ui._active_run80


def claim_run(ui, token):
    """引擎只领取一次结束任务。关窗时仍须移交子线程。"""
    with _run_gate(ui):
        if token is None or vars(ui).get('_active_run80') is not token or vars(ui).get('_claimed85') is token:
            return False
        ui._claimed85 = token
        return True


def release_run(ui, token):
    with _run_gate(ui):
        if token is None or vars(ui).get('_active_run80') is not token:
            return False
        channel = vars(ui).get('_status85')
        if channel is not None and channel.token is token:
            channel.close()
        ui._active_run80 = None
        vars(ui).pop('_claimed85', None)
        return True


def finish(ui, token, report, show, *, ended=None):
    if token is None:
        return
    if getattr(ui, "_active_run80", None) is not token or vars(ui).get('_closing'):
        return
    batch = vars(ui).get('_retiring85')
    if batch and (batch['token'] is not token or batch.get('scheduled')):
        return
    pending = pending_workers(ui)
    if pending:
        def poll():
            if vars(ui).get('_retiring85') is batch:
                batch['scheduled'] = False
                finish(ui, token, report, show, ended=ended)
        batch['scheduled'] = True
        ui.root.after(100, poll)
        if not batch.get('notified'):
            batch['notified'] = True
            ui.log("任务已返回，等待线程退出 · " + "、".join(pending))
            ui._sync_start_controls()
        return
    if not release_run(ui, token):
        return
    (ui._bot_ended if ended is None else ended)()
    if report and getattr(ui,"_active_run80",None) is None and not vars(ui).get('_closing'):
        show(ui, report)


def retire(thread, timeout=.45):
    if not isinstance(thread, threading.Thread):
        return True
    if thread is threading.current_thread():
        return False
    if thread.is_alive():
        thread.join(timeout)
    return not thread.is_alive()


def publish(motion, stamp, frame, pose):
    lock=vars(motion).setdefault("_pose_lock80",threading.Lock())
    with lock:
        prev=vars(motion).get("_direct_player_frame")
        if vars(motion).get("_sstop",False) or (prev and stamp<prev[0]):
            return False
        if not math.isfinite(stamp):
            return False
        if not prev or stamp != prev[0]:
            motion.observation_id85 = vars(motion).get("observation_id85",0)+1
        motion._direct_player_frame=(stamp,frame,pose)
        return True

# Process-wide native calls can outlive their originating detector or connection.
from weakref import WeakSet
_native85 = WeakSet()
_native_gate85 = threading.Lock()


def launch85(thread):
    with _native_gate85:
        thread.start()
        if isinstance(thread.ident, int):
            _native85.add(thread)
    return thread


def outstanding85():
    with _native_gate85:
        return [t for t in _native85 if t.is_alive()]


def duration85(ui):
    start = vars(ui).get('_session_mono85')
    if start is not None:
        return max(0., time.monotonic()-start)
    wall = vars(ui).get('session_start')
    return max(0., time.time()-wall) if wall else 0.


def close_step85(ui, name, callback):
    try:
        callback()
    except Exception as exc:
        vars(ui).setdefault('_close_errors85', []).append((name,type(exc).__name__))
        try:
            ui.log(f"退出清理失败 · {name} · {type(exc).__name__}")
        except Exception:
            pass
