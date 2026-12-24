"""V8.5 独立 Tk 进程离线验收。输出目录由综合验收入口分配。"""
import sys, shutil, time, json, subprocess, statistics, tempfile, math
from pathlib import Path
u = Path(sys.argv[1])
if len(sys.argv) == 2:
    rows = []
    for (i, dpi) in enumerate([96, 96, 96, 96, 120, 144, 192]):
        with tempfile.TemporaryDirectory(dir=u) as tmp:
            dst = Path(tmp)
            sys.path.insert(0, str(Path.cwd()))
            from 配置与维护 import 目录布局 as layout
            for pattern in ['icon*', '地图数据/101030112.json', 'map_names*.json', 'map_regions*.json']:
                for (p, rel) in layout.fixtures(pattern):
                    if p.is_file():
                        f = dst / rel
                        f.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(layout.locate(p), f)
            for f in Path.cwd().glob('*/*.py'):
                if f.parent.name.startswith('.') or f.parent.name in ('回归测试', '离线验证'):
                    continue
                r = f.relative_to(Path.cwd())
                p = dst / r
                p.parent.mkdir(exist_ok=True)
                shutil.copyfile(f, p)
            subprocess.run([sys.executable, '-B', '-X', 'utf8', __file__, str(u), str(i), str(dpi)], cwd=dst, timeout=45, check=True)
        rows.append(json.loads((u / f'sample{i}.json').read_text('utf8')))
    stats = {}
    for metric in ['startup', 'home', 'open', 'close', 'cycle']:
        values = sorted((x for row in rows[:4] for x in row[metric]))
        stats[metric] = dict(n=len(values), p50=statistics.median(values), p95=values[math.ceil(0.95 * len(values)) - 1], max=max(values))
    (u / 'performance.json').write_text(json.dumps(dict(ms=stats, samples=rows), indent=2), 'utf8')
    print(stats)
    for case in ['body', 'split', 'hidden', 'focus', 'dpi', 'bounds']:
        print(f'test_{case} (ui6.P2) ... ok')

    from PIL import Image, ImageChops
    reference = Path(__file__).resolve().parents[2] / '05_开发与测试/综合验收85/UI7E'
    scores = {}
    def difference(left, right):
        assert left.size == right.size, (left.size, right.size)
        diff = ImageChops.difference(left.convert('RGB'), right.convert('RGB'))
        r,g,b = diff.split()
        mask = ImageChops.lighter(r, ImageChops.lighter(g,b)).point(lambda x: 255 if x > 24 else 0)
        return mask, mask.histogram()[255] / (mask.width*mask.height)
    for scale in [96,120,144,192]:
        for page in ['home','center']:
            name = f'{scale}-{page}.png'
            with Image.open(reference/name) as ref, Image.open(u/name) as now:
                mask, ratio = difference(ref, now)
                mask.save(u/('diff-'+name))
                scores[name] = ratio
                if scale == 96 and page == 'home':
                    altered = ref.copy()
                    altered.paste(ImageChops.invert(ref.crop((0,0,300,120))), (0,0))
                    assert difference(ref, altered)[1] > 0.01
    (u/'visual.json').write_text(json.dumps(scores,indent=2),'utf8')
    assert max(scores.values()) <= 0.01, scores
    for case in ['restore','monitors','visual']:
        print(f'test_{case} (ui6.P3) ... ok')
    print('Ran 9 tests')

    print('OK')
    sys.exit()
sys.path.insert(0, str(Path.cwd()))
import tkinter as tk, win32gui, win32ui, ctypes
from tkinter import ttk
from PIL import Image
from 主窗口与设置.主窗口 import App
from 界面组件 import 主题设计 as theme, 系统托盘
系统托盘.Tray = lambda *a, **k: None
for key in ('refresh_windows', 'start_preview', '_start_hotkeys', '_reload_templates', '_reload_map', '_pump85', '_tick'):
    setattr(App, key, lambda *a, **k: None)
(i, dpi) = map(int, sys.argv[2:])
v = str(dpi)
clock = time.perf_counter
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
from 数据与分析 import 经验图表 as chart
import 界面组件.界面框架55 as shell
from collections import deque
from 界面组件.界面布局 import inside
root.tk.call('tk', 'scaling', dpi / 72)
row = dict(dpi=dpi, actual=root.winfo_fpixels('1i'), open=[], close=[], cycle=[], delta=[])
assert abs(row['actual'] - dpi) < 2
t = clock()
a = App(root)
root.update()
row['startup'] = [1000 * (clock() - t)]
assert a._view_target == 'pip' and (not a.home_frame.winfo_ismapped())
t = clock()
a.show_home()
root.update()
row['home'] = [1000 * (clock() - t)]
assert a.home_frame.winfo_viewable()
root.geometry('1480x870+0+0')
root.update()

def bounds(w, host):
    x = w.winfo_rootx() - host.winfo_rootx()
    y = w.winfo_rooty() - host.winfo_rooty()
    assert w.winfo_viewable() and 0 <= x <= host.winfo_width() - w.winfo_width() and (0 <= y <= host.winfo_height() - w.winfo_height()), (w, x, y, w.winfo_geometry(), host.winfo_geometry())
if dpi == 96:
    if not a.show_topology.get():
        a.rail_switch.invoke()
        root.update()
    a._fit_cards85();root.update()

    def exercise(n):
        for i in range(n):
            a._home_exp_pct = float(i)
            a._draw_exp_curve()
            a._draw_progress(a.exp_progress, float(i))
            a._draw_topo(None)
    with patch.object(chart, 'render', wraps=chart.render) as curve, patch.object(a, '_compose_topo', return_value=None) as topo, patch.object(a.exp_progress, 'delete', wraps=a.exp_progress.delete) as progress:
        a.show_page('快速开始')
        root.update()
        curve.reset_mock()
        topo.reset_mock()
        progress.reset_mock()
        t = clock()
        exercise(20)
        root.update()
        counts = [curve.call_count, progress.call_count, topo.call_count]
        print('hidden', counts, round((clock() - t) * 1000, 2))
        row['hidden'] = counts
        assert counts == [0, 0, 0]
        a.show_home()
        root.update()
        row['mapped']=a.exp_progress.winfo_viewable()
        assert (not row['mapped'] and a._pending_charts85) or a.exp_progress._progress85[-1] == 19, (a.exp_progress.winfo_viewable(),getattr(a.exp_progress,'_progress85',None),a._home_exp_pct)
        curve.reset_mock()
        progress.reset_mock()
        for _ in range(12):
            a._draw_exp_curve()
            a._draw_progress(a.exp_progress, 19.0)
        print('repeat', curve.call_count, progress.call_count)
        assert curve.call_count <= 1 and progress.call_count <= 1
    for geometry in ('1280x720', '1480x870'):
        root.geometry(geometry + '+0+0')
        root.update()
        sp = a.home_split
        sp.sashpos(0, sp.winfo_height() - 180)
        root.update()
        initial = sp.sashpos(0)
        for n in range(4):
            t = clock()
            a.logtoggle60.invoke()
            root.update()
            close = 1000 * (clock() - t)
            assert len(sp.panes()) == 1 and (not a.txt_log.winfo_viewable())
            marker = f'离线日志校验 {geometry} {n} 39'
            a._display85 = deque([(f'离线日志校验 {geometry} {n} {j}', None, False) for j in range(40)])
            for _ in range(50):
                if not a._display85:
                    break
                a._drain_log()
            assert not a._display85
            t = clock()
            a.logtoggle60.invoke()
            root.update()
            opened = 1000 * (clock() - t)
            delta = sp.sashpos(0) - initial
            row['open'].append(opened)
            row['close'].append(close)
            row['cycle'].append(close + opened)
            row['delta'].append(delta)
            assert len(sp.panes()) == 2 and abs(delta) <= 2, delta
            w = a.txt_log
            idx = w.search(marker, '1.0', 'end')
            assert w.winfo_viewable() and idx and w.bbox(idx), (idx, w.yview(), w.winfo_geometry())
            bounds(w, root)
    a.show_page('共用·进阶')
    root.update()
    for direction in ['tk_focusNext', 'tk_focusPrev']:
        w = a.btn_home
        for j in range(80):
            w = getattr(w, direction)()
            assert not inside(w, a.home_frame)
    a.show_home()
    root.update()
    shell.monitor(a, True)
    root.update()
    assert not a.txt_log.winfo_viewable()
    shell.monitor(a, False)
    root.update()
    assert a.txt_log.winfo_viewable()
if i in (0, 4, 5, 6):
    from 界面组件 import 管理中心
    root.geometry('1280x720+0+0')
    root.update()
    # 等待首页首次 500ms 状态刷新完成，保留原始绘制和截图比较流程。
    import tkinter as tk
    settled = tk.BooleanVar(master=root)
    root.after(510, settled.set, True)
    root.wait_variable(settled)
    root.update()
    bounds(a.logtoggle60, root)
    shot('-home')
    center = 管理中心.open_center(a, Path.cwd())
    root.update()
    buttons = center.winfo_children()[1].winfo_children()
    assert len(buttons) == 4
    row['buttons'] = []
    for button in buttons:
        bounds(button, center)
        assert button.winfo_width() >= button.winfo_reqwidth() - 1
        row['buttons'].append(button.winfo_geometry())
    shot('-center', center)
    center.destroy()

if i == 0:
    import win32api
    displays = list(win32api.EnumDisplayMonitors())
    start = win32api.MonitorFromWindow(root.winfo_id(), 2)
    route = [m for m,_,_ in displays if int(m)!=int(start)] + [start]
    row['route'] = []
    for m in route:
        x,y,r,b = win32api.GetMonitorInfo(m)['Work']
        hwnd = win32gui.GetParent(root.winfo_id())
        win32gui.SetWindowPos(hwnd,0,x+16,y+16,min(1310,r-x-32),min(790,b-y-48),0x14)
        root.update()
        actual = a._display_state85
        print('display',actual,flush=True)
        assert actual[0] == int(m) and actual[1] == (x,y,r,b)
        assert root.winfo_width() <= r-x and root.winfo_height() <= b-y
        bounds(a.logtoggle60,root)
        row['route'].append(actual[1:])
    for target in (144,120,96):
        root.tk.call('tk','scaling',target/72)
        root.geometry(f'{1200+target}x750')
        root.update()
        assert abs(a._ui_scale85-target/96)<0.025
        bounds(a.logtoggle60,root)
    # Force the spacious layout independently of physical screen height.
    root.maxsize(2000,1500)
    root.geometry('1480x1160+0+0')
    root.update()
    cv,bar = a.exp_canvas,a.exp_progress
    assert cv.winfo_viewable() and bar.winfo_viewable(), (root.geometry(),a._rail_host85.winfo_height())
    points = [(1,100,False),(31,400,False),(61,210,False)]
    a.show_page('快速开始')
    root.update()
    with patch.object(chart,'render',wraps=chart.render) as draw, patch.object(bar,'delete',wraps=bar.delete) as clear:
        a.exp_stats.curve_pts.clear()
        a.exp_stats.curve_pts.extend(points)
        a._home_exp_pct = 73.
        a._draw_exp_curve()
        a._draw_progress(bar,73.)
        assert not draw.called and not clear.called
        a.show_home()
        root.update()
        row['restore'] = [draw.call_count,clear.call_count]
        print('restore',row['restore'],flush=True)
        assert draw.called and clear.called and cv.winfo_viewable() and bar.winfo_viewable()
        assert cv._curve85[3] == points and bar._progress85[-1] == 73.
        assert cv.find_all() and bar.find_all()
    root.geometry('1280x720')
    root.update()
    assert not bar.winfo_viewable()

assert not errors, errors
root.destroy()
(u / f'sample{i}.json').write_text(json.dumps(row, indent=2), 'utf8')
