"""UI-7 离线界面验证。每个场景独立进程，临时配置和输出目录互相隔离。"""
import sys, shutil, tempfile, subprocess, unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]

class UI7(unittest.TestCase):
    def exercise(self, scenario, dpi=96):
        from 配置与维护 import 目录布局 as layout
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            dst = Path(tmp)
            for pattern in ['icon*', '地图数据/101030112.json', 'map_names*.json', 'map_regions*.json']:
                for source, rel in layout.fixtures(pattern):
                    if source.is_file():
                        target = dst / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(layout.locate(source), target)
            for source in CORE.glob('*/*.py'):
                if source.parent.name.startswith('.') or source.parent.name in ('回归测试', '离线验证'):
                    continue
                target = dst / source.relative_to(CORE)
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, target)
            for step in range(2 if scenario == "legacy" else 1):
                cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                       str(OUT), scenario, str(step), str(dpi)]
                result = subprocess.run(cmd, cwd=dst, timeout=60, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, encoding="utf8", errors="replace")
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_theme(self):
        self.exercise("theme", 96)

    def test_navigation(self):
        self.exercise("navigation", 96)

    def test_overview(self):
        self.exercise("overview", 96)

    def test_settings(self):
        self.exercise("settings", 96)

    def test_dialogs(self):
        self.exercise("dialogs", 96)

    def test_legacy(self):
        self.exercise("legacy", 96)

    def test_dpi125(self):
        self.exercise("dpi125", 120)

    def test_dpi150(self):
        self.exercise("dpi150", 144)

    def test_dpi200(self):
        self.exercise("dpi200", 192)

def run_case(u, scenario, i, dpi):
    if not __debug__ or Path.cwd().parent != u or not Path.cwd().name.startswith("tmp"):
        raise RuntimeError("测试仅可在子进程临时目录中执行")
    sys.path.insert(0, str(Path.cwd()))
    import tkinter as tk, win32gui, win32ui, ctypes
    from tkinter import ttk
    from PIL import Image
    from 主窗口与设置.主窗口 import App
    from 界面组件 import 主题设计 as theme, 系统托盘
    系统托盘.Tray = lambda *a, **k: None
    for key in ('refresh_windows', 'start_preview', '_start_hotkeys', '_reload_templates', '_reload_map', '_pump85', '_tick'):
        setattr(App, key, lambda *a, **k: None)

    v = scenario+"-"+str(dpi)
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *e: errors.append(str(e[1]))
    root.geometry('+0+0')

    def shot(name, root=root):
        root.update_idletasks()
        hwnd = root.winfo_id()
        (w, h) = (root.winfo_width(), root.winfo_height())
        dc = win32gui.GetDC(hwnd)
        src = win32ui.CreateDCFromHandle(dc)
        mem = src.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(src, w, h)
        mem.SelectObject(bmp)
        assert ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 3)
        im = Image.frombytes('RGB', (w, h), bmp.GetBitmapBits(True), 'raw', 'BGRX')
        assert any((hi - lo > 50 for (lo, hi) in im.getextrema()))
        im.save(u / (v + name + '.png'))
        with Image.open(u / (v + name + '.png')) as saved:
            assert saved.size == (w, h)
            saved.verify()
        mem.DeleteDC()
        src.DeleteDC()
        win32gui.ReleaseDC(hwnd, dc)
        win32gui.DeleteObject(bmp.GetHandle())
    from unittest.mock import patch

    root.tk.call('tk', 'scaling', dpi / 72)
    assert abs(root.winfo_fpixels("1i") - dpi) < 2
    import 主窗口与设置.主窗口 as main
    import 界面组件.状态面板 as panel
    assert Path.cwd().parent==u.resolve() and Path.cwd().name.startswith('tmp')
    main.CONFIG_PATH=str(Path.cwd()/'ui7h-test-config.json')
    panel.PREF=Path.cwd()/'ui7h-test-ui.json'
    assert Path(main._layout.locate(Path(main.CONFIG_PATH))).resolve().parent==Path.cwd()
    a = App(root)
    root.update()

    root.geometry('1280x720+0+0')
    root.update()
    def bounds(w, host):
        x = w.winfo_rootx() - host.winfo_rootx()
        y = w.winfo_rooty() - host.winfo_rooty()
        assert w.winfo_viewable() and 0 <= x <= host.winfo_width() - w.winfo_width() and (0 <= y <= host.winfo_height() - w.winfo_height()), (w, x, y, w.winfo_geometry(), host.winfo_geometry())

    from 主窗口与设置.技能设置 import _wait_label85
    from 配置与维护 import 方案管理 as plans
    if i:
        assert a.plan=='第三军营 · 巡逻' and len(a.plans)==5 and '样例新方案' in a.plans and '更名副本' not in a.plans
        assert 'wait' not in a.plans[a.plan]['SKILLS'][0]
        assert not errors,errors
        root.destroy()
        return

    def theme_case():
        from 界面组件.界面基础 import switch
        var = tk.BooleanVar(root, False)
        win = tk.Toplevel(root)
        bar = switch(win, '梯子', var)
        bar.pack()
        cv = bar.winfo_children()[0]
        win.update()
        cv.focus_force()
        root.update()
        assert root.focus_get() == cv
        for (key, val) in [('<space>', True), ('<Return>', False)]:
            cv.event_generate(key)
            root.update()
            assert var.get() == val
        assert a.btn_start.cget('text') == '▶ 开始挂机'
        assert theme.symbol(root, '快速开始') is theme.symbol(root, '快速开始')
        assert theme.symbol(root, '快速开始') is not theme.symbol(root, '抢怪模式')
        st = ttk.Style(root)
        assert st.lookup('Blue.TButton', 'background') == '#0969D7'
        assert st.lookup('Blue.TButton', 'background', ['disabled']) == theme.PALETTE['btn']
        assert st.lookup('TEntry', 'bordercolor', ['invalid']) == theme.PALETTE['red_t']
        assert st.lookup('TEntry', 'bordercolor', ['focus']) == theme.PALETTE['cyan']
        win.destroy()

    def navigation():
        a.show_home()
        root.update()
        tree = a.tree55
        for geom in ['1280x720']:
            root.geometry(geom + '+0+0')
            root.update()
            for w in [a.btn_start, a.btn_pause, a.btn_stop, a.more_tools, a.save85, a.expand55, a.logtoggle60, tree.fold, tree.search, a.map55, a.rail_switch]:
                bounds(w, root)
            assert tree.hint.winfo_reqwidth() + 4 <= tree.search.winfo_width()
            shot('-' + geom)
            compact = tree.compact
            tree.fold.invoke()
            root.update()
            assert tree.compact != compact
            assert tree.buttons['快速配置'].winfo_viewable()
            shot('-nav' + geom)
            if not a.txt_log.winfo_viewable():
                raise AssertionError('log')
            sp = a.home_split
            sp.sashpos(0, sp.winfo_height() - 175)
            root.update()
            old = sp.sashpos(0)
            rail = a.show_topology.get()
            a.expand55.invoke()
            root.update()
            assert not a.sidebar55.winfo_viewable() and (not a.txt_log.winfo_viewable())
            shot('-focus' + geom)
            a.expand55.invoke()
            root.update()
            assert a.sidebar55.winfo_viewable() and a.txt_log.winfo_viewable()
            assert abs(sp.sashpos(0) - old) <= 2 and a.show_topology.get() == rail
            assert tree.compact != compact
            tree.fold.invoke()
            root.update()
            a.logtoggle60.invoke()
            root.update()
            a.expand55.invoke()
            root.update()
            a.expand55.invoke()
            root.update()
            assert not a.txt_log.winfo_viewable()
            a.logtoggle60.invoke()
            root.update()
            assert a.txt_log.winfo_viewable()
            tree.search.focus_force()
            root.update()
            root.event_generate('<Control-k>')
            root.update()
            assert root.focus_get() == tree.search
            tree.search.event_generate('<Escape>')
            a.btn_start.focus_set()
            root.update()
            assert not errors, errors

    def overview():
        a.show_home()
        root.geometry('1480x870+0+0')
        root.update()
        from 配置与维护.状态快照 import Channel, Status
        import time
        for geometry in ['1480x870']:
            root.geometry(geometry + '+0+0')
            root.update()
            for w in [a.session85, *a.overview_values85, a.expand55, a.overview_toggle85, a.logtoggle60]:
                bounds(w, root)
            if a.bars85.winfo_viewable():
                for item in a.bars85.find_all():
                    if a.bars85.type(item) == 'text':
                        assert a.bars85.bbox(item)[2] <= a.bars85.winfo_width() + 1
            shot('-' + geometry)
            saved = a.canvas.winfo_height()
            a.overview_toggle85.invoke()
            root.update()
            assert not a.session85.winfo_viewable() and a.canvas.winfo_height() >= saved
            shot('-fold' + geometry)
            a.overview_toggle85.invoke()
            root.update()
            assert a.session85.winfo_viewable()
            a.expand55.invoke()
            root.update()
            assert a.session85.winfo_viewable()
            a.expand55.invoke()
            root.update()
            assert not errors, errors
        if dpi == 96:
            a.prefs['overview_dock85'] = True
            a.layout85()
            root.update()
            assert a.session85.winfo_viewable()
            a.prefs['overview_dock85'] = False
            a.layout85()
            root.update()
            a.show_topology.set(False)
            root.update()
            assert a.session85.winfo_viewable()
            a.show_topology.set(True)
            root.update()
            ch = Channel(object(), getattr(a, '_source_epoch', 0))
            a._status85 = ch
            a._active_run80 = ch.token
            ch.rows.append(Status(1, time.monotonic(), ch.epoch))
            a.mode = 'bot'
            a._update_stats()
            a._dashboard_exp85 = (ch, a.exp_stats, 128640, 93902)
            a.s_session.configure(text='01:22:12')
            data = dict(name='离线样例', job='冰雷', level=128, map='演示地图', HP=(0.86, '86%'), MP=(0.68, '68%'), EXP=(0.42, '42%'))
            with patch.object(a.bars85, 'delete', wraps=a.bars85.delete) as clear, patch.object(a.overview_values85[1], 'configure', wraps=a.overview_values85[1].configure) as write:
                for _ in range(20):
                    a.character85(data, '')
                    a.update_overview85('98%')
                assert clear.call_count == 1 and write.call_count == 1, (clear.call_count, write.call_count)
                assert a.overview_values85[1].cget('text') == '+128,640'
                a._dashboard_exp85 = (ch, a.exp_stats, 128640, 93902)
                a.exp_stats.curve_pts.clear()
                a.exp_stats.curve_pts.extend([(i * 10, k * 1000, False) for (i, k) in enumerate([28, 45, 41, 68, 51, 74, 66, 82, 65, 83, 78, 95, 88, 102])])
                a.s_exp_avg.configure(text='93,902')
                a.s_exp_1m.configure(text='102,000')
                from 地图与寻路.地图数据 import MapData
                a.md = MapData(str(next(Path.cwd().rglob('101030112.json'))))
                (a.topo_base, _) = a.md.render_topology(0.3, show_minimap=True, return_origin=True)
                a._draw_topo(None)
                assert hasattr(a, '_topo_photo')
                a._draw_exp_curve()
                root.update_idletasks()
                shot('-demo')
                a.overview_toggle85.invoke()
                root.update()
                write.reset_mock()
                for _ in range(20):
                    a.update_overview85('35%')
                assert not write.called
                a.overview_toggle85.invoke()
                root.update()
                a._dashboard_status85 = (ch, Status(2, time.monotonic() - 5, ch.epoch))
                a.update_overview85('70%')
                assert a.overview_values85[3].cget('text') == '—'
                ch.close()
                a.update_overview85('99%')
                assert a.overview_values85[1].cget('text') == '—'
                a.mode = 'idle'
                a._status85 = None
                a._view_snapshot()
                assert a._view_opt['topo']
                a.prefs['fold85'] = ['地图拓扑']
                a.layout85()
                root.update()
                a._view_snapshot()
                assert not a._view_opt['topo']
                with patch.object(a, '_compose_topo', return_value=None) as compose:
                    for _ in range(20):
                        a._draw_topo(None)
                    assert not compose.called
                a.prefs['fold85'] = []
                a.layout85()
                root.update()
                a.show_page('快速开始')
                root.update()
                clear.reset_mock()
                write.reset_mock()
                for i in range(20):
                    a.character85(dict(data, level=i), '')
                    a.update_overview85(str(i))
                assert not clear.called and (not write.called)
        assert not errors, errors

    def settings():
        def key(k):
            a.index_entry85.focus_force()
            root.update()
            a.index_entry85.event_generate('<' + k + '>')
            root.update()

        def fits(w, host):
            x = w.winfo_rootx() - host.winfo_rootx()
            y = w.winfo_rooty() - host.winfo_rooty()
            return w.winfo_viewable() and x >= 0 and (y >= 0) and (x + w.winfo_width() <= host.winfo_width()) and (y + w.winfo_height() <= host.winfo_height())
        assert fits(a.q_start, a.page_canvas)
        a.v_dry.set(True)
        root.update()
        assert fits(a.q_start, a.page_canvas) and fits(a.q_details_toggle, a.page_canvas)
        a.v_dry.set(False)
        a.index_query.set('notFoundxyz')
        root.update()
        assert not a.index_items
        key('Escape')
        assert not a.index_query.get()
        a.index_query.set('进阶设置 CROSS_RUNUP')
        root.update()
        assert a.index_items
        key('Down')
        assert a.index_list.curselection() == (0,)
        key('Return')
        draft = a.draft_fields85
        w = draft.fields['CROSS_RUNUP'][0][1]
        assert a._cur_page == '共用·进阶'
        assert fits(w, a.page_canvas)
        assert root.focus_get() == w
        var = a.vars['CROSS_RUNUP'][0]
        old = var.get()
        var.set(99999)
        root.update()
        assert '待修正' in draft.status.cget('text')
        shot('-invalid')
        var.set(old)
        root.update()
        assert '待修正' not in draft.status.cget('text')
        key('Escape')
        a.show_page('共用·基本设定')
        root.update()
        for opened in (True, False):
            draft.expert.set(opened)
            draft.toggle()
            root.update()
            assert all((bool(rows[0].winfo_manager()) == (opened or section.initial_open85) for (section, (_, _, rows)) in a._folds.items()))

    def plan_window():
        a.plans = {n: dict(PROFILE=role, MODE=mode, MAP_JSON=mp + '.json', SKILLS=[dict(name='普通攻击', key='A')]) for (n, role, mode, mp) in [('冰雪峡谷 · 日常', '冰雷法师', 'platform', '冰雪峡谷 II'), ('暮光森林 · 采集', '冰雷法师', 'fixed', '暮光森林'), ('第三军营 · 巡逻', '龙骑士', 'platform', '第三军营'), ('森林 · 备用', '勇士', 'fixed', '暮光森林')]}
        a.plan = list(a.plans)[0]
        a.stars = {a.plan}
        a.dirty = False
        a._plan_refresh_combo()

        def children(w):
            for x in w.winfo_children():
                yield x
                yield from children(x)

        def one(w, cls, name=None):
            return next((x for x in children(w) if isinstance(x, cls) and (name is None or x.cget('text') == name)))
        from tkinter import messagebox
        root.after(42000, root.destroy)
        a.index_query.set('进阶设置 CROSS_RUNUP')
        root.update()
        a._index_jump(None)
        root.update()
        assert a.draft_fields85.fields['CROSS_RUNUP'][0][1].winfo_viewable()
        a.index_query.set('')
        a.show_page('快速开始')
        a.q_plan.focus_force()
        root.update()
        w = plans.show(a, True)
        root.update()
        shot('-plans', w)
        w.geometry('800x540+0+0')
        root.update()
        shot('-small', w)
        table = one(w, ttk.Treeview)
        search = one(w, ttk.Entry)

        def bounds(x, container):
            dx = x.winfo_rootx() - container.winfo_rootx()
            dy = x.winfo_rooty() - container.winfo_rooty()
            assert x.winfo_viewable() and 0 <= dx <= container.winfo_width() - x.winfo_width() and (0 <= dy <= container.winfo_height() - x.winfo_height()), (x, x.winfo_geometry(), dx, dy, container.winfo_geometry())
        for x in children(w):
            if isinstance(x, (ttk.Button, ttk.Entry, ttk.Radiobutton, ttk.Treeview)):
                bounds(x, w)

        def answer(name, action='取消', text=None, conflict=False):

            import time
            mapped_at = None
            def go():
                nonlocal mapped_at
                dialog = next((x for x in children(root) if isinstance(x, tk.Toplevel) and x != w and x.winfo_viewable()), None)
                if not dialog:
                    return root.after(50, go)
                # 顶层已映射时，子控件仍可能处于 Tk 的 1x1 初始布局。
                # 只等待首次布局，超时后仍执行全部原始断言。
                if mapped_at is None:
                    mapped_at = time.monotonic()
                if time.monotonic()-mapped_at < .8 and any(
                        not widget.winfo_viewable() or widget.winfo_width() <= 1 or widget.winfo_height() <= 1
                        for widget in children(dialog) if isinstance(widget, (ttk.Button, ttk.Entry))):
                    return root.after(20, go)
                try:
                    if text is not None:
                        e = one(dialog, ttk.Entry)
                        e.delete(0, 'end')
                        e.insert(0, text)
                        assert bool(e.instate(['invalid'])) == conflict
                        if conflict:
                            e.event_generate('<Return>')
                            assert dialog.winfo_exists()
                    for x in children(dialog):
                        if isinstance(x, (ttk.Button, ttk.Entry)):
                            bounds(x, dialog)
                    shot('-' + name, dialog)
                    if action.startswith('<'):
                        dialog.event_generate(action)
                    else:
                        one(dialog, ttk.Button, action).invoke()
                except Exception as ex:
                    errors.append(repr(ex))
                    if dialog.winfo_exists():
                        dialog.destroy()
            root.after(140, go)

        def click(name):
            one(w, ttk.Button, name).invoke()
            root.update()
            assert not errors, errors
        return w, table, search, one, answer, click, messagebox

    def dialogs():
        w, table, search, one, answer, click, messagebox = plan_window()
        table.focus_force()
        root.update()
        answer('conflict', '<Escape>', list(a.plans)[1], True)
        table.event_generate('<F2>')
        root.update()
        assert root.focus_get() == table, (root.focus_get(), errors)
        answer('delete', '<Escape>')
        table.event_generate('<Delete>')
        root.update()
        assert len(a.plans) == 4
        answer('empty', '取消', ' ', True)
        click('当前另存为')
        answer('new', '取消', a.plan)
        click('新建角色方案')
        a.mode = 'bot'
        w.reload60()
        root.update()
        assert one(w, ttk.Button, '删除').instate(['disabled'])
        a.mode = 'idle'
        a.dirty = True
        w.reload60()
        root.update()
        search.insert(0, '第三')
        root.update()
        answer('switch', '取消')
        click('使用选中方案')
        assert a.plan == list(a.plans)[0]
        w.reload60()
        root.update()
        old = a.plan
        with patch('主窗口与设置.主窗口.astra_store.update', side_effect=OSError('offline')), patch.object(messagebox, 'showerror') as error:
            answer('rename', '保存名称', '测试失败')
            click('改名')
            assert a.plan == old and error.called and (a._config_status85 == 'save_failed')
            shot('-failure', w)
        w.event_generate('<Escape>')
        root.update()
        assert not w.winfo_exists() and root.focus_get() == a.q_plan, (root.focus_get(), errors)
        for (label, result) in [('放弃更改', False), ('取消', None), ('保存并退出', True)]:
            answer('exit', label)
            assert plans.prompt(root, '未保存的设置', '关闭前保存？', '保存并退出', discard=True) is result
        assert not errors, errors

    def legacy():
        w, table, search, one, answer, click, messagebox = plan_window()
        messagebox.showerror = lambda *args, **kw: errors.append(str(args))
        template = {k: v for (k, v) in a.collect_config().items() if k not in ('PLANS', 'PROFILES', 'PLAN')}
        for cfg in a.plans.values():
            cfg['MAP_JSON'] = None
            for (k, val) in template.items():
                cfg.setdefault(k, val)
        w.reload60()
        root.update()
        w.focus_force()
        root.update()
        w.event_generate('<Control-f>')
        root.update()
        assert w.focus_get() == search
        search.insert(0, '无结果xyz')
        root.update()
        assert not table.get_children()
        w.reload60()
        root.update()
        answer('create-ok', '创建方案', '样例新方案')
        click('当前另存为')
        assert a.plan == '样例新方案'
        table.focus_force()
        root.update()
        answer('copy-ok', '创建副本', '测试副本')
        table.event_generate('<Control-d>')
        root.update()
        assert a.plan == '测试副本', (a.plan, errors)
        answer('rename-ok', '保存名称', '更名副本')
        click('改名')
        assert a.plan == '更名副本'
        answer('overwrite-ok', '确认覆盖')
        click('覆盖保存')
        answer('delete-ok', '删除方案')
        click('删除')
        assert '更名副本' not in a.plans
        search.insert(0, '第三')
        root.update()
        answer('use-ok', '确认切换')
        click('使用选中方案')
        assert not errors,errors
        assert a.plan == '第三军营 · 巡逻' and (not w.winfo_exists())
        assert not errors, errors
        assert 'wait' not in a.plans[a.plan]['SKILLS'][0]
        assert _wait_label85(None) == '未设置' and _wait_label85('') == '未设置'
        assert _wait_label85(0) == '0s' and _wait_label85('0.65') == '0.65s'
        assert _wait_label85('bad') == '格式异常'

    if scenario.startswith('dpi'):
        settings()
        a.show_page('快速开始')
        root.update()
        dialogs()
    else:
        {'navigation':navigation,'overview':overview,'theme':theme_case,'settings':settings,
         'dialogs':dialogs,'legacy':legacy}[scenario]()
    assert not errors,errors
    root.destroy()

if __name__ == "__main__":
    OUT = Path(sys.argv[1]).resolve() / "ui7" if len(sys.argv)==2 else Path(sys.argv[1]).resolve()
    if len(sys.argv)==2:
        sys.path.insert(0, str(CORE))
        OUT.mkdir(exist_ok=True)
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(UI7))
        sys.exit(0 if result.wasSuccessful() else 1)
    run_case(OUT,sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
