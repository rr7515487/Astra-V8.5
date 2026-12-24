# -*- coding: utf-8 -*-
"""
打包前自检：python 离线验证/扩展自检.py
  1. 所有程式能编译、能 import
  2. 每张地图：平台、梯子读得到，任两个平台之间导航都找得到路
  3. 经验值读取（北斗截图）
  4. 神圣祈祷图示：认得到 / 黄字白字判断
  5. 技能清单选招逻辑、人物定位选择逻辑
  6. YOLO 模型（有设定模型才测）
全部通过 → 结束代码 0；有失败 → 1（打包会停下来）。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import glob
import json
import os
import py_compile
import sys
import time
import traceback

for _s in (sys.stdout, sys.stderr):          # Windows 下被别的程式呼叫时，输出编码可能不是 UTF-8，印 ✅ 会出错
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
sys.path.insert(0, HERE)
def _sources():
    return [p for d in ['主窗口与设置', '回归测试', '地图与寻路', '战斗与巡逻', '数据与分析', '界面组件', '离线验证', '视觉识别', '连接与构建', '配置与维护'] for p in glob.glob(_layout.locate(os.path.join(HERE,d,"*.py")))]
T = _layout.locate(os.path.join(HERE, "selftest"))
results = []


def check(name):
    def deco(fn):
        t0 = time.time()
        try:
            msg = fn() or ""
            results.append((True, name, msg, time.time() - t0))
        except Exception as e:
            results.append((False, name, f"{e}\n{traceback.format_exc(limit=3)}", time.time() - t0))
        return fn
    return deco


@check("编译所有程式")
def _compile():
    import tempfile
    bad = []
    tmp = tempfile.mkdtemp(prefix="vs_compile_")      # 编到暂存资料夹，不碰 __pycache__（残留的暂存档会撞名）
    for fn in sorted(_sources()):
        try:
            py_compile.compile(fn, cfile=os.path.join(tmp, os.path.basename(fn) + "c"), doraise=True)
        except py_compile.PyCompileError as e:
            bad.append(f"{os.path.basename(fn)}: {e.msg}")
    if bad:
        raise AssertionError("；".join(bad))
    return f"{len(_sources())} 个档案"


@check("检查用到但没定义的名称（少 import 之类）")
def _names():
    import builtins
    import symtable
    common = set()
    if os.path.exists("界面组件/界面公共组件.py"):
        src = open("界面组件/界面公共组件.py", encoding="utf-8").read()
        if "__all__ = " in src:
            common = set(eval(src.split("__all__ = ")[1].strip().split("\n")[0]))

    def walk(tb, out):
        for ch in tb.get_children():
            for sym in ch.get_symbols():
                if sym.is_global() and sym.is_referenced():
                    out.add((ch.get_name(), sym.get_name()))
            walk(ch, out)
    bad = []
    for fn in sorted(_sources()):
        src = open(_layout.locate(fn), encoding="utf-8").read()
        top = symtable.symtable(src, fn, "exec")
        names = {x.get_name() for x in top.get_symbols() if x.is_assigned() or x.is_imported() or x.is_namespace()}
        if "from 界面组件.界面公共组件 import *" in src:
            names |= common
        refs = set()
        walk(top, refs)
        for f, n in sorted(refs):
            if n not in names and not hasattr(builtins, n) and n != "__file__":
                bad.append(f"{os.path.basename(fn)} 的 {f}() 用到 {n}")
    if bad:
        raise AssertionError("；".join(bad))
    return "ok"


@check("版本号与使用说明")
def _docs():
    from 配置与维护.版本信息 import VERSION, release_notes
    from pathlib import Path
    base = Path(HERE)
    current = release_notes((_layout.locate(base / "更新日志.txt")).read_text(encoding="utf-8-sig"))
    template = (_layout.locate(base / "使用说明_原稿.txt")).read_text(encoding="utf-8-sig")
    assert "{版本}" in template and "{本版更新}" in template, "手册模板缺少占位符"
    manual = template.replace("{版本}", VERSION).replace("{本版更新}", current)
    assert manual == (_layout.locate(base / "使用说明.txt")).read_text(encoding="utf-8-sig"), "使用说明与模板或更新日志不同步"
    for name in ("快速上手.txt", "教程/使用手册.html"):
        assert VERSION in (_layout.locate(base / name)).read_text(encoding="utf-8-sig").splitlines()[0], name
    return f"当前版本 {VERSION}，日志、手册和快速上手一致"


@check("import 主要模组")
def _imports():
    import 战斗与巡逻.核心运行 as bot  # noqa: F401
    import 地图与寻路.寻路层 as nav  # noqa: F401
    import 地图与寻路.地图数据 as map_data  # noqa: F401
    import 视觉识别.经验识别 as exp_reader  # noqa: F401
    import 视觉识别.怪物跟踪 as mob_tracker  # noqa: F401
    import 连接与构建.图像解析 as wz_img  # noqa: F401
    import 连接与构建.客户端导入 as mxd_import  # noqa: F401
    return "ok"


@check("地图导航（每张地图任两个平台都要走得到）")
def _nav():
    import 战斗与巡逻.核心运行 as bot
    from 地图与寻路.地图数据 import MapData
    from 地图与寻路.寻路层 import NavGraph
    import 地图与寻路.地图库 as map_lib
    allm = sorted(f for f in os.listdir(map_lib.data_dir(HERE)) if f.endswith(".json") and f[:-5].isdigit())
    try:
        with open(_layout.locate(os.path.join(HERE, "config.json")), encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    used = map_lib.used_maps(cfg)
    maps = [f for f in allm if f[:-5] in used]           # 只严格检查在用的地图（地图库里的选用时才检查）
    if not maps:
        return "没有在用的地图档，跳过"
    out, bad = [], []
    for fn in maps:
        md = MapData(fn)
        ids = [p.id for p in md.platforms]

        def _miss(phys):
            g = NavGraph(md, phys, bot.EXIT_ABOVE)
            return [(a, b) for a in ids for b in ids if a != b and g.path(("P", a), b) is None]
        miss = _miss(bot.physics())
        note = ""
        if miss:
            # 移速 / 跳跃低的角色本来就有些平台跳不上去（不是程式错）：用高一点的数值再算一次，那样还到不了才算错
            sp, jp = bot.SPEED_PCT, bot.JUMP_PCT
            try:
                bot.SPEED_PCT, bot.JUMP_PCT = max(140, sp or 100), max(123, jp or 100)
                miss2 = _miss(bot.physics())
            finally:
                bot.SPEED_PCT, bot.JUMP_PCT = sp, jp
            if miss2:
                bad.append(f"{fn[:-5]} 有 {len(miss2)} 组平台到不了，例如 P{miss2[0][0]}→P{miss2[0][1]}")
            else:
                note = f"（移速{sp}%/跳跃{jp}% 时有 {len(miss)} 组跳不上去，属正常）"
        out.append(f"{fn[:-5]}:{len(ids)}台/{len(md.ladders)}梯" + note)
    if bad:
        raise AssertionError("；".join(bad))
    other = len(allm) - len(maps)
    return "　".join(out) + (f"　（另外 {other} 张没在用的没检查，开程式会搬进『地图库』）" if other else "")


@check("经验值读取")
def _exp():
    import cv2  # noqa: F401
    import 视觉识别.图像读写 as cvio
    from 视觉识别.经验识别 import ExpReader
    p = os.path.join(T, "exp_sample.png")
    if not os.path.exists(_layout.locate(p)):
        return "没有测试图，跳过"
    r = ExpReader().read(cvio.imread(p))
    assert r.exp == 5867645 and abs(r.pct - 52.09) < 0.01, f"读到 {r}"
    out = [f"{r.exp:,} / {r.pct}%"]
    p2 = os.path.join(T, "exp_mp_not_full.png")          # MP 没满（蓝条右边有灰色空槽）
    if os.path.exists(_layout.locate(p2)):
        im = cvio.imread(p2)
        r2 = ExpReader().read(im)
        assert r2.exp == 13188350, f"MP 没满时读到 {r2}"
        ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90,
                                            cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
        r3 = ExpReader().read(cv2.imdecode(buf, cv2.IMREAD_COLOR))
        assert r3.exp == 13188350, f"MP 没满＋双机压缩时读到 {r3}"
        out.append("MP 没满/双机压缩 也正确")
    return "；".join(out)


@check("神圣祈祷图示")
def _flower():
    import cv2  # noqa: F401
    import 视觉识别.图像读写 as cvio
    import 战斗与巡逻.核心运行 as bot
    icon = bot.BuffIcon(bot.pick_file(_layout.locate(os.path.join(HERE, "神圣祈祷图示.png")), _layout.locate(os.path.join(HERE, "buff_flower.png"))), 0.7)
    if not icon.ok:
        raise AssertionError("找不到 神圣祈祷图示.png")
    want = {"flower_sec.png": (True, True), "flower_sec_scaled.png": (True, True),
            "flower_min_scaled.png": (True, False), "flower_none.png": (False, None)}
    got = []
    for fn, (seen_w, sec_w) in want.items():
        p = os.path.join(T, fn)
        if not os.path.exists(_layout.locate(p)):
            continue
        img = cvio.imread(p)
        seen = icon.seen(img)
        assert seen == seen_w, f"{fn}：认得到={seen}（分数 {icon.last_score:.2f}），应该是 {seen_w}"
        if seen_w:
            sec = icon.seconds_phase()
            assert sec == sec_w, f"{fn}：剩不到一分钟={sec}，应该是 {sec_w}"
        got.append(f"{fn.split('.')[0]}={icon.last_score:.2f}")
    return "　".join(got)


@check("测谎侦测（只侦测、提醒）")
def _lie():
    import cv2  # noqa: F401
    import 视觉识别.图像读写 as cvio
    import 战斗与巡逻.核心运行 as bot
    lw = bot.LieWatch()
    if not lw.tpls:
        raise AssertionError("找不到任何『测谎*.png』模板")
    out = []
    for fn, want in (("lie_intro.jpg", True), ("lie_game.jpg", True), ("exp_sample.png", False),
                     ("yolo_sample.jpg", False), ("flower_none.png", False)):
        img = cvio.imread(os.path.join(T, fn))
        if img is None:
            continue
        got = lw.seen(img)
        assert got == want, f"{fn}：认到={got}（{lw.last_name} {lw.last_score:.2f}），应该是 {want}"
        out.append(f"{fn.split('.')[0]}={'有' if got else '无'}")
    return f"{len(lw.tpls)} 个模板　" + "　".join(out)


@check("技能清单选招")
def _skills():
    import 战斗与巡逻.核心运行 as bot

    class M:
        travel_dir = None
    b = bot.Bot.__new__(bot.Bot)
    b.skill_last = {}
    b.motion = M()
    old = bot.SKILLS
    try:
        bot.SKILLS = [
            {"name": "控场", "key": "q", "type": "control", "rx": 150, "ry": 60, "min": 3, "cd": 6, "wait": 0.8, "face": True},
            {"name": "群攻", "key": "w", "type": "aoe", "rx": 150, "ry": 60, "min": 1, "cd": 0, "wait": 0.7, "face": True},
            {"name": "单体", "key": "e", "type": "single", "rx": 100, "ry": 40, "min": 1, "cd": 0, "wait": 0.6, "face": True},
        ]
        # 左 2 只、右 1 只：控场要 3 只『同一边』→ 不放控场，放群攻朝左
        k, side, _ = b.pick_attack([(-60, 0), (-100, 0), (80, 0)])
        assert (k, side) == ("w", "left"), f"左2右1 → {k},{side}"
        # 右边 3 只 → 控场朝右；马上再选（冷却中）→ 群攻
        k, side, _ = b.pick_attack([(40, 0), (90, 0), (130, 0)])
        assert (k, side) == ("q", "right"), f"右3 → {k},{side}"
        k, side, _ = b.pick_attack([(40, 0), (90, 0), (130, 0)])
        assert k == "w", f"控场冷却中 → {k}"
        # 走路途中（往右走）：身后远处的怪不理
        b.motion.travel_dir = "right"
        assert b.pick_attack([(-120, 0)], travel=True) is None, "走路时回头打身后的怪"
    finally:
        bot.SKILLS = old
    return "左右分开计算、冷却、走路不回头 都正确"


@check("人物定位：YOLO 优先")
def _choose():
    from types import SimpleNamespace
    from unittest.mock import patch
    import numpy as np
    import 战斗与巡逻.核心运行 as bot

    frame = np.zeros((320, 320, 3), dtype=np.uint8)
    now = 1000.0
    det = SimpleNamespace(last_player=(100, 200, 40, 60, .9, "left"),
                          last_player_frame=frame, last_t=now)
    tag = dict(found=True, source="名牌", feet=(122, 260),
               bbox=(102, 200, 40, 60), center=(122, 230))
    # 热缓存模拟已完成的名牌识别，避免异步采样的时序干扰。
    loc = SimpleNamespace(detect=lambda image: dict(tag), _cp_cache=(now, frame, tag))

    def expect(source):
        result = bot.choose_player(det, loc, frame)
        assert result.get("found") and result.get("source") == source, (source, result)
        return result

    with patch.multiple(bot, MOB_BACKEND="yolo", PLAYER_BY_YOLO=True,
                        BOX_FACE_CORR=False, FACING_FUSE=False, PLAYER_YOLO_MIN=.5,
                        time=SimpleNamespace(time=lambda: now)):
        assert not bot.choose_player(det, loc, None)["found"], "空帧不能产生定位"
        p = expect("YOLO")
        assert p["feet"] == (120, 260) and p["facing"] == "left", p
        with patch.object(bot, "MOB_BACKEND", "template"):
            expect("名牌")
        with patch.object(bot, "PLAYER_BY_YOLO", False):
            expect("名牌")
        with patch.object(det, "last_t", now - 1):
            expect("名牌")
            assert not bot.choose_player(det, None, frame)["found"], "过期框不可复用"
        with patch.object(det, "last_player_frame", frame.copy()):
            expect("名牌")
            assert not bot.choose_player(det, None, frame)["found"], "不同帧不可复用"
        with patch.object(det, "last_player", (100, 200, 40, 60, .1, "left")):
            expect("名牌")
        conflict = dict(tag, feet=(210,260), center=(210,230), tag_box=(190,265,40,12))
        with patch.object(loc, "_cp_cache", (now, frame, conflict)):
            result = bot.choose_player(det, loc, frame)
            assert not result["found"] and "冲突" in result.get("reason", ""), result
    return "同帧优先、名牌回退、开关、空帧、异帧、过期、低分及位置冲突均符合预期"


@check("传送门保护（站在传送门旁不按『上』）")
def _portal():
    import 战斗与巡逻.核心运行 as bot
    from 地图与寻路.地图数据 import MapData
    path = next((p for p in ("地图数据/101030112.json",) if os.path.exists(_layout.locate(os.path.join(HERE, p)))), None)
    if path is None:
        return "没有第3军营地图档，跳过"

    class KB:
        def __init__(self):
            self.ev = []

        def tap(self, k, h=0.05):
            self.ev.append(k)

        def press(self, k):
            self.ev.append(k)

    class Per:
        pass
    per = Per()
    per.md = MapData(_layout.locate(os.path.join(HERE, path)))
    st = bot.State()
    st.ok, st.x, st.y, st.platform = True, 290, 215, object()
    per.last_state = st
    g = bot.PortalGuardKb(KB(), per, lambda m: None)
    assert any(abs(px - 297) < 2 for px, _, _ in g.portals), f"没找到 P1 右边的传送门：{g.portals}"
    g.tap("up")
    g.press("up")
    g.tap("a")
    assert g._kb.ev == ["a"], f"传送门旁还是按了上：{g._kb.ev}"
    st.x = 30
    g.tap("up")
    st.x, st.on_ladder = 290, True
    g.press("up")
    assert g._kb.ev == ["a", "up", "up"], f"离传送门远／在梯子上却不能按上：{g._kb.ev}"
    return f"挡掉 {g.blocked} 次，其他按键正常"


@check("YOLO 模型")
def _yolo():
    import cv2  # noqa: F401
    import 视觉识别.图像读写 as cvio
    cfg = {}
    if os.path.exists(_layout.locate("config.json")):
        cfg = json.load(open(_layout.locate("config.json"), encoding="utf-8"))
    path = cfg.get("YOLO_MODEL")
    if not path or not os.path.exists(_layout.locate(path)):
        return "没有设定 YOLO 模型，跳过"
    from 视觉识别.模型检测 import YoloDetector
    d = YoloDetector(path, conf=0.3, threads=2)
    img = cvio.imread(os.path.join(T, "yolo_sample.jpg"))
    if img is None:
        return f"{d.backend}，没有测试图"
    t0 = time.time()
    d.detect(img)
    ms = (time.time() - t0) * 1000
    assert d.last_player is not None, "测试图里认不出主角色"
    from unittest.mock import patch
    import 战斗与巡逻.核心运行 as bot
    assert d.last_player_frame is img, "检测框未绑定本次样例帧"
    with patch.multiple(bot, MOB_BACKEND="yolo", PLAYER_BY_YOLO=True,
                        BOX_FACE_CORR=False, FACING_FUSE=False, PLAYER_YOLO_MIN=.5):
        p = bot.choose_player(d, None, img)
        assert p.get("found") and p.get("source") == "YOLO", p
        x, y, w, h = d.last_player[:4]
        assert p["feet"] == (x + w // 2, y + h), p
        assert not bot.choose_player(d, None, img.copy())["found"], "异帧误用检测框"
    return f"{d.backend}，{len(d.names)} 类，主角色 {d.last_player[4]:.2f}，一张 {ms:.0f} 毫秒，同帧定位与异帧拒绝通过"


@check("小地图定位与平台图回归")
def _minimap_regression():
    from unittest.mock import patch
    import numpy as np
    from 地图与寻路.地图数据 import MapData
    from 视觉识别.小地图识别 import find_yellow_dot

    rng = np.random.default_rng(42)
    md = MapData("101030112.json")
    md.canvas = np.repeat(rng.integers(0, 256, (90, 95, 1), dtype=np.uint8), 3, axis=2)
    sample = md.canvas[20:62, 18:64].copy()
    with patch("地图与寻路.地图数据.time.monotonic", return_value=10):
        ox, oy, score = md.scroll_offset(sample)
        assert (ox, oy) == (18, 20) and score > 0.95 and md.scroll_trusted
        assert md.minimap_texture_score(sample, (ox, oy)) > 0.98
    with patch("地图与寻路.地图数据.time.monotonic", return_value=10.2):
        md.scroll_offset(np.zeros_like(sample))
        assert md.scroll_trusted
    with patch("地图与寻路.地图数据.time.monotonic", return_value=10.5):
        md.scroll_offset(np.zeros_like(sample))
        assert not md.scroll_trusted

    frame = np.zeros((100, 100, 3), np.uint8)
    frame[20:24, 20:24] = (0, 255, 255)
    frame[60:64, 60:64] = (0, 190, 255)
    dot, _ = find_yellow_dot(frame, previous=(21, 21))
    assert dot == (21.5, 21.5)
    count = 0
    for filename in ("101030112.json", "105090311.json", "211040000.json", "211040200.json"):
        md = MapData(filename)
        platform = md.platforms[0]
        bare, origin = md.render_topology(.3, show_minimap=True, return_origin=True)
        marked, selected_origin = md.render_topology(.3, show_minimap=True, return_origin=True,
                                                    current_platform=platform.id)
        assert origin == selected_origin and np.any(bare != marked), filename
        count += 1
    return f"滚动偏移过期、橙黄候选及 {count} 张地图的平台高亮"


def main():
    ok = all(r[0] for r in results)
    print("=" * 60)
    for good, name, msg, dt in results:
        print(("✅ " if good else "❌ ") + f"{name}（{dt:.1f}s）")
        if msg:
            for line in str(msg).strip().split("\n"):
                print("     " + line)
    print("=" * 60)
    print("全部通过" if ok else "有项目没通过，请把上面的讯息发给我")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
