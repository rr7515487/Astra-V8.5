"""会话收尾。调用者保留主异常，结果表仅含阶段和错误类别。"""


def finish_session(release, stop_scanner, stop_capture, *, retire, log, summary,
                   get_journal, phase_totals, report=None):
    """先释放输入，独立步骤各一次。收尾后才传播首个非容错错误。"""
    if report is None:
        report = {}
    steps = report['steps'] = {}
    errors = report['errors'] = []
    report.update(resources='unconfirmed', storage='unconfirmed')
    first = None
    failed = object()

    def attempt(name, callback, *, soft=False):
        nonlocal first
        try:
            result = callback()
        except Exception as exc:
            steps[name] = 'failed'
            errors.append((name, type(exc).__name__))
            if not soft and first is None:
                first = exc
            return failed
        if result is False:
            steps[name] = 'unconfirmed'
            errors.append((name, 'False'))
        else:
            steps[name] = 'ok'
        return result

    def emit(name, message):
        if steps.get('logger') == 'failed':
            steps[name] = 'skipped'
            return
        if attempt(name, lambda: log(message)) is failed:
            steps['logger'] = 'failed'

    for name, close in (('release', release), ('scanner', stop_scanner), ('capture', stop_capture)):
        result = attempt(name, close, soft=True)
        if result is failed or result is False:
            label = getattr(close, '__name__', 'unknown')
            if result is False:
                emit(name + '_log', '停止清理未确认 ' + label)
            else:
                emit(name + '_log', f'停止清理异常 {label} {errors[-1][1]}')

    attempt('retire', retire)
    if all(steps[key] == 'ok' for key in ('release', 'scanner', 'capture', 'retire')):
        report['resources'] = 'callbacks_completed'

    if summary is None:
        steps['summary'] = steps['log'] = 'skipped'
    else:
        text = attempt('summary', lambda: f'动作调用统计（非命中） {summary()}')
        if text is failed:
            steps['log'] = 'skipped'
        else:
            emit('log', text)

    journal = attempt('journal', get_journal)
    if journal is None or journal is failed or journal is False:
        if journal is None:
            report['storage'] = 'absent'
        for name in ('phase', 'totals', 'end', 'flush'):
            steps[name] = 'skipped'
    else:
        totals = attempt('phase', phase_totals)
        if totals is None or totals is failed:
            steps['totals'] = 'skipped'
        else:
            attempt('totals', lambda: journal.event('状态汇总', seconds85=totals))
        attempt('end', lambda: journal.event('结束'))
        saved = attempt('flush', lambda: journal.flush(True))
        detail = attempt('storage_detail', lambda: getattr(journal, '_storage85', None), soft=True)
        if isinstance(detail, dict):
            report['storage_steps'] = detail.copy()
        if saved is failed:
            report['storage'] = 'failed'
        elif saved is not False:
            status = attempt('storage', lambda: (
                getattr(journal, '_final_save85', None), getattr(journal, 'error', None)))
            if status is not failed:
                final, historical = status
                if final is False:
                    report['storage'] = 'failed'
                    errors.append(('storage', 'write_failed'))
                    steps['storage'] = 'failed'
                elif final is True:
                    report['storage'] = 'saved'
                elif historical is True:
                    errors.append(('storage', 'prior_error'))
                    steps['storage'] = 'unconfirmed'
                else:
                    report['storage'] = 'returned'
    if first is not None:
        raise first
