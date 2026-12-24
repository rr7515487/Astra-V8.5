"""
视觉系 Astra介面：共用的 import、常数、小工具（其他 ui_ / app_ 模组都从这里 import *）。

MapleBot 图形介面
=================
  左侧：设定分页（基本 / 按键 / 模板 / 巡图 / 进阶）＋ 控制按钮
  右上：即时画面（小地图框、黄点、角色框、梯子、怪物框）＋ 平台图（YOU 标记）
  下方：日志

执行：python 主窗口与设置/主窗口.py
所有设定按「保存设定」写入 config.json（和 战斗与巡逻/核心运行.py 共用）。
"""
from 配置与维护 import 目录布局 as _layout

import json
import os
import queue
import shutil
import sys
import threading
import time
import traceback
import urllib.request

import cv2
import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk

import 战斗与巡逻.核心运行 as bot
from 地图与寻路.地图数据 import MapData
from 视觉识别.经验识别 import ExpReader, ExpStats, fmt_num
from 视觉识别.小地图识别 import list_windows
from 视觉识别.怪物名称 import mob_name, mob_label
from 地图与寻路.地图名称 import map_name, set_map_name, lookup_online
from 战斗与巡逻.核心运行 import normalize_route
from 视觉识别.人物定位 import PlayerLocator, auto_mask, save_with_mask, body_tag_offset_from


def mini_work_area(root):
    """主窗口所在显示器的可用区域，排除任务栏。"""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                        ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

        try:
            user32 = ctypes.windll.user32
            monitor_from_window = user32.MonitorFromWindow
            monitor_from_window.argtypes = (wintypes.HWND, wintypes.DWORD)
            monitor_from_window.restype = wintypes.HMONITOR
            get_monitor_info = user32.GetMonitorInfoW
            get_monitor_info.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MonitorInfo))
            get_monitor_info.restype = wintypes.BOOL
            handle = monitor_from_window(int(root.wm_frame(), 16), 2)
            info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
            if handle and get_monitor_info(handle, ctypes.byref(info)):
                r = info.work
                return r.left, r.top, r.right, r.bottom
        except (OSError, ValueError, tk.TclError):
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


APP_DIR = app_dir()
os.chdir(APP_DIR)
CONFIG_PATH = _layout.locate(os.path.join(APP_DIR, "config.json"))
ERROR_LOG = _layout.locate(os.path.join(APP_DIR, "错误记录.log"))
API = "https://maplestory.io/api/GMS/83"
APP_NAME = "视觉系 Astra"
from 配置与维护.版本信息 import VERSION as APP_VERSION

# 深色配色
from 界面组件.主题设计 import PALETTE as C


# 跟着「角色」走的设定（每个角色档案各存一份）
PROFILE_KEYS = ["TAG_DX","TAG_DY","PATROL_STYLE", "KEY_ATTACK", "ATTACK_INTERVAL", "ATTACK_RANGE_X", "ATTACK_RANGE_Y", "ATTACK_RANGE_UP", "ATTACK_RANGE_DOWN", "ATTACK_DIRECTIONAL",
                "ATTACK_MIN_MOBS", "ATTACK_STUN", "ATTACK_ONLY_IF_MOBS", "ATTACK_IDLE_EVERY", "KEY_SKILL2", "SKILL2_INTERVAL",
                "FIGHT_RANGE", "FIGHT_Y_RANGE", "KEY_JUMP", "KEY_PICKUP", "USE_HP_CHECK", "KEY_HP_POT", "KEY_MP_POT",
                "HP_POT_BELOW", "MP_POT_BELOW", "SPEED_PCT", "JUMP_PCT",
                "NAMETAG_PATH", "BODY_PATH", "BODY_FACING", "FEATURE_LEFT_PATH", "FEATURE_RIGHT_PATH", "PLAYER_BY_YOLO"]
# 每个模式各自一套技能（平台巡逻 PLAT_、抢怪 GR_）也跟着角色走
PROFILE_KEYS += [p + k for p in ("PLAT_", "GR_") for k in bot.MODE_SKILL_KEYS if k != "SKILLS"]
SKILL_TYPES_ZH = {"aoe": "群攻", "single": "单体", "control": "控场", "teleport": "瞬移"}
# 职业技能预设（数值已跟国服官方怀旧客户端 Skill 资料逐一核对过，12/01；按键要自己选）
# 职业预设：有 lt/rb 的技能，数字＝官方客户端 Skill（最高等级）：
#   水平 rx＝往前多远（不分方向就是左右各）、up/down＝脚底往上/往下、back＝有方向时身后贴身多近也算
#   没有 lt/rb 的（近战靠武器挥动范围、或是飞行弹道）是估计值，标「估」，请用『显示攻击范围』对照调整
SKILL_PRESETS = {
    "龙骑士": [
        {"name": "龙咆哮", "key": "", "type": "aoe", "rx": 400, "up": 350, "down": 250, "ry": 350,
         "min": 3, "cd": 0, "wait": 2.3, "face": False},                        # lt(-400,-350) rb(400,250)
        {"name": "无双枪(估)", "key": "", "type": "aoe", "rx": 150, "up": 60, "down": 20, "ry": 60, "back": 20,
         "min": 2, "cd": 0, "wait": 0.8, "face": True},                         # 资料没有 lt/rb：照武器挥动估计
        {"name": "枪连击", "key": "", "type": "single", "rx": 150, "up": 70, "down": 0, "ry": 70, "back": 0,
         "min": 1, "cd": 0, "wait": 0.8, "face": True},                         # lt(-150,-70) rb(-16,0)
    ],
    "龙骑士（组合技能）": [
        {"name": "组合技能", "key": "c", "type": "single", "rx": 150, "up": 70, "down": 0, "ry": 70,
         "back": 0, "min": 1, "cd": 5, "wait": 5, "face": True},
    ],
    "勇士（十字军）": [
        {"name": "气绝剑", "key": "", "type": "control", "rx": 150, "up": 60, "down": 20, "ry": 60, "back": 20,
         "min": 3, "cd": 6, "wait": 0.8, "face": True},                         # range 150（上下为估计）
        {"name": "群体攻击", "key": "", "type": "aoe", "rx": 150, "up": 60, "down": 20, "ry": 60, "back": 20,
         "min": 1, "cd": 0, "wait": 0.7, "face": True},                         # range 150（上下为估计）
        {"name": "强力攻击(估)", "key": "", "type": "single", "rx": 100, "up": 40, "down": 20, "ry": 40, "back": 20,
         "min": 1, "cd": 0, "wait": 0.6, "face": True},
    ],
    "勇士（有虎咆哮）": [
        {"name": "虎咆哮", "key": "", "type": "control", "rx": 200, "up": 150, "down": 150, "ry": 150,
         "min": 3, "cd": 10, "wait": 0.9, "face": False},                       # lt(-200,-150) rb(200,150)
        {"name": "气绝剑", "key": "", "type": "control", "rx": 150, "up": 60, "down": 20, "ry": 60, "back": 20,
         "min": 3, "cd": 6, "wait": 0.8, "face": True},
        {"name": "群体攻击", "key": "", "type": "aoe", "rx": 150, "up": 60, "down": 20, "ry": 60, "back": 20,
         "min": 1, "cd": 0, "wait": 0.7, "face": True},
        {"name": "强力攻击(估)", "key": "", "type": "single", "rx": 100, "up": 40, "down": 20, "ry": 40, "back": 20,
         "min": 1, "cd": 0, "wait": 0.6, "face": True},
    ],
    "火枪手（二转）": [
        {"name": "双弹射击(估)", "key": "", "type": "single", "rx": 260, "up": 40, "down": 30, "ry": 40,
         "back": 0, "min": 1, "cd": 0, "wait": 0.65, "face": True},
        {"name": "迷惑射击(估)", "key": "", "type": "control", "rx": 240, "up": 40, "down": 30, "ry": 40,
         "back": 0, "min": 1, "cd": 0, "wait": 0.65, "face": True},
    ],
    "祭司": [
        {"name": "圣光", "key": "", "type": "aoe", "rx": 170, "up": 50, "down": 50, "ry": 50,
         "min": 2, "cd": 0, "wait": 0.8, "face": False},                        # lt(-170,-50) rb(170,50)：左右都打
        {"name": "圣箭术(估)", "key": "", "type": "single", "rx": 250, "up": 50, "down": 50, "ry": 50, "back": 0,
         "min": 1, "cd": 0, "wait": 0.7, "face": True},                         # 弹道：只打第一只
    ],
    "祭司（打不死系：骷髅、僵尸）": [
        {"name": "群体治愈", "key": "", "type": "aoe", "rx": 300, "up": 200, "down": 200, "ry": 200,
         "min": 2, "cd": 0, "wait": 0.8, "face": False},                        # lt(-300,-200) rb(300,200)
        {"name": "圣光", "key": "", "type": "aoe", "rx": 170, "up": 50, "down": 50, "ry": 50,
         "min": 1, "cd": 0, "wait": 0.8, "face": False},
        {"name": "圣箭术(估)", "key": "", "type": "single", "rx": 250, "up": 50, "down": 50, "ry": 50, "back": 0,
         "min": 1, "cd": 0, "wait": 0.7, "face": True},
    ],
    "冰雷": [
        {"name": "冰咆哮", "key": "", "type": "aoe", "rx": 200, "up": 150, "down": 150, "ry": 150,
         "min": 3, "cd": 0, "wait": 0.9, "face": False},                        # lt(-200,-150) rb(200,150)
        {"name": "雷电术", "key": "", "type": "aoe", "rx": 170, "up": 70, "down": 70, "ry": 70,
         "min": 2, "cd": 0, "wait": 0.8, "face": False},                        # lt(-170,-70) rb(170,70)
        {"name": "冰雷合击(估)", "key": "", "type": "single", "rx": 250, "up": 50, "down": 50, "ry": 50, "back": 0,
         "min": 1, "cd": 0, "wait": 0.8, "face": True},
    ],
}
from 战斗与巡逻.升级技能 import PRESETS as _level_presets
SKILL_PRESETS.update(_level_presets)
MODE_NAMES = {"fixed": "定点挂机（自动归位）", "grab": "抢怪模式", "platform": "平台巡逻"}


def migrate_defaults85(cfg,version=None):
    """Migrate old *defaults* once. Explicit user choices survive newer formats."""
    version=int((cfg.get("CFG_VER",1) if version is None else version) or 1)
    if version<3 and cfg.get("LADDER_JUMP_STYLE")=="hold":
        cfg["LADDER_JUMP_STYLE"]="run"
    if not cfg.get("SIDE_V5") and cfg.get("SIDE_SWITCH_MORE")==2:
        cfg["SIDE_SWITCH_MORE"]=0.5
    if not cfg.get("SCROLL_CONF_V4") and cfg.get("LOOT_SCROLL_CONF")==0.5:
        cfg["LOOT_SCROLL_CONF"]=0.35
    if version<2:
        for k,old,new in (("SHIFT_EVERY",15,30),("HOME_TOLERANCE",32,40)):
            if cfg.get(k)==old:cfg[k]=new
    if cfg.get("MODE")=="patrol":cfg["MODE"]="fixed"
    return migrate_mode_keys(cfg)


def migrate_mode_keys(cfg):
    """旧设定档没有各模式自己的参数：照原本共用的值复制一份。"""
    # #41 主技能上下分开：旧设定只有一个『上下范围』→ 往上、往下都照它
    if "ATTACK_RANGE_Y" in cfg:
        cfg.setdefault("ATTACK_RANGE_UP", cfg["ATTACK_RANGE_Y"])
        cfg.setdefault("ATTACK_RANGE_DOWN", cfg["ATTACK_RANGE_Y"])
    # Older plans can contain separate vertical ranges per mode.
    for prefix in ('GR_', 'PLAT_'):
        if prefix+'ATTACK_RANGE_Y' in cfg:
            for side in ('UP','DOWN'):
                cfg.setdefault(prefix+'ATTACK_RANGE_'+side, cfg[prefix+'ATTACK_RANGE_Y'])
    for mp in bot.MODE_OVERRIDES.values():
        for base, alias in mp.items():
            if alias not in cfg and base in cfg:
                cfg[alias] = cfg[base]
    return cfg


def _lighten(hexcol, k=0.15):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (min(255, int(v + (255 - v) * k)) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def resource(rel):
    """打包成 exe 后，内建资源在 sys._MEIPASS；开发时在程式资料夹。"""
    return _layout.locate(os.path.join(getattr(sys, "_MEIPASS", APP_DIR), rel))


def ensure_defaults():
    """第一次执行 exe 时，把内建的预设资料（地图、梯子、怪物、说明）解到 exe 旁边。"""
    base = resource("defaults")
    if not os.path.isdir(_layout.locate(base)):
        return
    for root_, _, files in os.walk(base):
        for fn in files:
            src = os.path.join(root_, fn)
            dst = _layout.locate(os.path.join(APP_DIR, _layout.relative(src, base)))
            if not os.path.exists(_layout.locate(dst)):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(src, dst)
# 全域热键可选的键（F12 被 Windows 保留给除错器，不能注册）
HOTKEY_CHOICES = {**{f"F{i}": 0x6F + i for i in range(1, 12)},
                  "Pause": 0x13, "ScrollLock": 0x91, "Insert": 0x2D, "Home": 0x24, "End": 0x23,
                  "PageUp": 0x21, "PageDown": 0x22}


_HEARTBEAT = [time.time(), "启动中"]


def beat(where):
    """主执行绪每次做事都报到；看门狗发现太久没报到，就把每条执行绪在做什么写进错误记录。"""
    _HEARTBEAT[0] = time.time()
    _HEARTBEAT[1] = where


_ERR_SEEN = {}


def log_exception(where):
    """写进错误记录。同一个地方、同一种错误 10 秒内只记一次（断线时画面每次更新都会错，不要洗版）。"""
    exc = sys.exc_info()[1]
    key = (where, type(exc).__name__, str(exc)[:80])
    now = time.time()
    last, n = _ERR_SEEN.get(key, (0.0, 0))
    if now - last < 10:
        _ERR_SEEN[key] = (last, n + 1)
        return
    _ERR_SEEN[key] = (now, 0)
    try:
        with open(_layout.locate(ERROR_LOG), "a", encoding="utf-8") as f:
            more = f"（前 10 秒内同样的错误又出现 {n} 次，没有重复记）" if n else ""
            f.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} {where} {more}====\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


# ---------------------------------------------------------------
# 设定栏位定义：(key, 标签, 型别, 分页)
# ---------------------------------------------------------------
KEY_CHOICES = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r",
               "s", "t", "u", "v", "w", "x", "y", "z", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
               "shift", "ctrl", "alt", "space", "insert", "delete", "home", "end", "pageup", "pagedown"]

__all__ = ['json', 'os', 'queue', 'shutil', 'sys', 'threading', 'time', 'traceback', 'urllib', 'cv2', 'np', 'tk', 'filedialog', 'messagebox', 'simpledialog', 'ttk', 'ScrolledText', 'Image', 'ImageTk', 'bot', 'MapData', 'ExpReader', 'ExpStats', 'fmt_num', 'list_windows', 'mob_name', 'mob_label', 'map_name', 'set_map_name', 'lookup_online', 'normalize_route', 'PlayerLocator', 'auto_mask', 'save_with_mask', 'body_tag_offset_from', 'mini_work_area', 'app_dir', 'APP_DIR', 'CONFIG_PATH', 'ERROR_LOG', 'API', 'APP_NAME', 'APP_VERSION', 'C', 'PROFILE_KEYS', 'SKILL_TYPES_ZH', 'SKILL_PRESETS', 'MODE_NAMES', 'migrate_mode_keys', 'migrate_defaults85', '_lighten', 'resource', 'ensure_defaults', 'HOTKEY_CHOICES', 'log_exception', 'KEY_CHOICES', 'beat', '_HEARTBEAT']

