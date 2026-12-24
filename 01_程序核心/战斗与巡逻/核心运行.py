"""
第 5 步：定点挂机（第 3 军营 P5）
=================================
功能：
  1. 定点：站在 P5 的「家」位置，有怪就放龙咆哮
  2. 归位：被怪撞开、技能位移 → 自动走回家
  3. 寻路：掉出 P5 → 自动用「下跳 / 梯子」回到 P5
  4. 捡物：每 3~5 分钟巡一圈 P7 → P6 → P4 → P2 → P3 → P5，边走边捡
  5. 喝水：HP / MP 低于门槛自动喝
  6. 安全：F12 紧急停止、F11 暂停；游戏视窗不在前景时不送按键

用法：
  python 战斗与巡逻/核心运行.py --dry-run     # 只看不按：印出判断结果，不送任何按键（先用这个确认）
  python 战斗与巡逻/核心运行.py               # 正式执行，启动后 3 秒内点一下游戏视窗

架构（和你那份文件同样的分层，但简化很多）：
  感知 Perception  → 每次呼叫抓一张图，算出世界座标、平台、HP/MP
  规划 plan_step() → 纯函式：给「现在在哪、要去哪」，回传下一个动作
  执行 Motion      → 把动作变成按键，并用小地图闭环确认有没有成功
  主回圈 Bot       → 定点 / 归位 / 捡物 / 喝水 的状态切换
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout
from 战斗与巡逻 import 路线格式 as _route_format
from 配置与维护 import 会话收尾 as _session_end85
from 数据与分析 import 站点记录 as _station_records85
from 地图与寻路 import 导航记录 as _risk_records85
from 视觉识别 import 扫描会话 as _scanner85
from 数据与分析 import 恢复诊断85 as _watch85
from 视觉识别 import 观测发布 as _observations85
from 视觉识别.帧时钟 import FrameClock as _FrameClock
from 数据与分析 import 提示音生成 as _alarm_audio
from 视觉识别 import 观测规则 as _observation_rules


import 界面组件.预览性能 as perf62
import 战斗与巡逻.战斗逻辑 as combat64
import argparse
import math
import ctypes
import random
import sys
import threading
import 配置与维护.启动体检 as astra_checks
import 地图与寻路.地形分析 as astra_terrain
import json
import os
import time
import 战斗与巡逻.巡逻证据 as evidence

import cv2
import 视觉识别.图像读写 as cvio
import numpy as np

from 地图与寻路.地图数据 import MapData
import 地图与寻路.绳梯物理 as rope85
from 视觉识别.小地图识别 import Grabber, process as minimap_process, window_title
from 视觉识别.人物定位 import PlayerLocator, frame_budget as _frame_budget85, FrameExpired as _FrameExpired85
from 视觉识别.怪物跟踪 import FRESH_SEC, MobTracker
import 地图与寻路.移动边界 as flow85
from 数据与分析.怪物性能 import measure as measure_mobs, overlap as mob_overlap, merge_hits
import 视觉识别.画面帧 as astra_frames

# =================================================================
# 设定（请依你的按键设定修改）
# =================================================================
WINDOW_KEYWORD = "帕鲁岛"
MAP_JSON = "地图数据/101030112.json"
NAMETAG_PATH = "player_nametag.png"
BODY_PATH = ""              # 整体人物模板（名牌被挡住时的备案；空白=不用）
BODY_TAG_OFFSET = None      # 标定身体时自动记录：名牌相对身体框的位置
BODY_FACING = None          # 身体模板里角色面向 left/right（有设定就能用身体判断朝向，不用另外标特征）
FEATURE_LEFT_PATH = ""      # 人物特征（朝左）；只标一边也行，另一边自动镜像
FEATURE_RIGHT_PATH = ""
USE_FACING = True           # 有特征模板时：已经面向正确方向就不再按方向键转身
CAPTURE_METHOD = "auto"     # auto / window（被挡住也拍得到）/ screen
REMOTE_JPEG_QUALITY = 97   # 双机传画面的 JPEG 画质（90→97，小图标更清楚；局域网流量多一点）
FOCUS_GAME_ON_START = True  # 开始挂机时自动把游戏视窗切到最前面

KEY_ATTACK = "a"            # 龙咆哮（定点用，范围大）
KEY_SKILL2 = "d"            # 枪连击（巡图时边走边打，清路上的怪；不用就填 None）
SKILL2_INTERVAL = 0.7       # 巡图时枪连击间隔（秒）
KEY_JUMP = "alt"
KEY_PICKUP = "z"
AMMO_ENABLED = False
AMMO_START = False
AMMO_ALERT = True
AMMO_SHOT = True
AMMO_MINUTES = 30
AMMO_RETRIES = 2
AMMO_WAIT_MS = 500
USE_HP_CHECK = False        # 是否读 HP/MP 条（有宠物自动喝水就关掉）
KEY_HP_POT = "delete"       # 红水（USE_HP_CHECK 开启时才会用到）
KEY_MP_POT = None           # 蓝水（没有就填 None）

HOME_PLATFORM = 5           # 定点平台 P5
HOME_X = None               # 定点 x（世界座标）；None = 用 P5 中间
HOME_SETTLE = 2.5           # 归位冷却：走回定点后几秒内，被撞开不到容许的 2 倍先不走回去（0＝关）
WALL_WALK_ON = False
WALL_WALK_SIDE = "右"
WALL_WALK_EVERY = 40
WALL_WALK_DIST = 32
HOME_TOL_WALL = 150     # 12/03：被撞向墙那边（掉不下去）容许偏离到几 px 才走回
HOME_TOL_DROP = 50      # 12/03：被撞向会掉下去的边缘那边，偏离超过几 px 就走回
HOME_TOLERANCE = 40         # 离家超过多少世界 px 就走回去（小地图 1px ≈ 16 世界 px；太小会一直来回小碎步）
ATTACK_FACING = "left"      # 放技能前面向哪边（左边是 P4/P6/P2，右边是墙）
ATTACK_INTERVAL = 1.0       # 龙咆哮间隔（秒）——依你的攻速调整
ATTACK_HP_MIN = 0.45        # 龙咆哮会扣 HP：HP 低于这个比例先喝水、不放技能

HP_POT_BELOW = 0.60         # HP 低于 60% 喝红水
MP_POT_BELOW = 0.30
POT_COOLDOWN = 0.6

MODE = "fixed"              # fixed=定点挂机（自动归位）/ platform=平台巡逻（在一个平台上来回打）/ grab=抢怪（全图巡逻使用 platform + full）
# ---- 平台巡逻 ----
PLAT_ONLY_MOBS = True
PLAT_PLATFORM = None        # 在哪个平台巡逻
PLAT_X_MIN = None           # 巡逻范围左界（世界 x；None＝平台左边安全线）
PLAT_X_MAX = None           # 巡逻范围右界
PLAT_X = None               # 站位（anchor 打法站这里；None＝范围中间）
PLAT_ROUND = 8.0            # 站定打的检查周期（兼容已有方案）
NAV_MODE = "auto"           # auto=单梯子地图用旧寻路、多梯子用导航图 / graph=一律用导航图 / legacy=一律旧寻路

# 技能范围（萤幕像素，以角色为中心）：怪在范围内才放
ATTACK_RANGE_X = 450        # 主技能水平范围
ATTACK_RANGE_Y = 250        # 主技能上下范围（旧设定；有设往上 / 往下就用那两个）
ATTACK_RANGE_UP = 0         # 主技能往上范围（脚底往上几 px；0＝跟 ATTACK_RANGE_Y 一样）。国服龙咆哮：350
ATTACK_RANGE_DOWN = 0       # 主技能往下范围（0＝跟 ATTACK_RANGE_Y 一样）。国服龙咆哮：250
ATTACK_DIRECTIONAL = True   # 主技能有方向（要先转向怪）；全画面/圆形范围技能就关掉
ATTACK_MIN_MOBS = 1         # 范围内至少几只怪才放主技能（不够就用副技能）
FPS_POLICY = "自适应"
PERCEPT_FPS = 30            # 每秒最多处理几张画面（留算力给游戏 / 网路）
ASYNC_PERCEPTION = True     # 截图＋小地图在背景一直跑，主程式随时拿最新结果（等后摇时也在看）
ASYNC_SCAN = True           # 怪物辨识在背景一直跑（YOLO / 模板），不卡住控制
REMOTE_HOST = ""            # 远端游戏机 IP（空白＝游戏在这台电脑上）
REMOTE_PORT = 47600
REMOTE_TOKEN = ""           # 代理画面上显示的连线码
TAG_DX=TAG_DY=0
RECOVERY_PATH=""
MOB_SOURCE = "auto"
MOB_ADDITIONS = "{}"
COMBAT_BARS60 = True
BOSS_ALERT60 = True
VOICE62_LIE = VOICE62_BOSS = True
VOICE62_FLOWER = VOICE62_LOST = False
import 战斗与巡逻.首领提醒 as boss60
PATROL_SKIP_EMPTY_TIMED = False
MOB_BACKEND = "yolo"        # 怪物辨识：YOLO 加本地动作模板
YOLO_MODEL = ""             # best.onnx 路径（同资料夹要有 model_meta.json）
YOLO_CONF = 0.30
DROP_GROUP_SCORE = True
JUNK_SIM = 0.60            # 掉落物跟『不捡样本』资料夹里的图像到这个分数就当垃圾不捡（0＝不比对）
DROP_TOP1_MIN = 0.40       # 掉落物『第一名类别』自己至少要这么高，才把前 3 名加总当信心
RETURN_PICKUP = True        # 被撞下去回定点的路上，顺路捡同一层的掉落物
RETURN_PICKUP_DX = 300     # 只捡离自己这么近的（px）
RETURN_PICKUP_SECS = 10.0  # 每趟回程最多因为捡东西多花几秒
KEY_STUCK_SECS = 5.0       # 方向键按着但角色几秒没前进 → 强制放开（防卡键；0＝不管）
ROUTE_LEARN = True          # 寻路记住常出事的路段（存『路线学习.json』）
ROUTE_RISK_VER = "3.2-1400"  # 寻路 / 抓梯子程式改版就换这个，旧的『路线学习』自动作废
ROUTE_RISK_FAIL = 8.0       # 每失败一次加几秒成本
ROUTE_RISK_HALF = 900.0     # 危险度半衰期（秒）
LAYER_COST = 0.7            # 换层（爬梯 / 跳 / 下跳）额外成本（秒），两条路差不多时优先走平地
JQ_MAPS = "101000100,101000101,101000102,101000103,101000104,100000202,220000006,280020000,280020001,103000900,103000901,103000902,103000903,103000904,103000905,103000906,103000907,103000908,105040310,105040311,105040312,105040313,105040314,105040315,105040316,109040001,109040002,109040003,109040004"   # 跳跳地图：移速跳跃锁 100%
CHASE_Y = 40                # 追怪只追脚底跟自己差不多高（±px）的；隔壁平台的不追
FACE_EAT_WIN = 0.7          # 出招后这么久内按的方向键可能被硬直吃掉：转向时不信它，再按一次
ANCHOR_LOCK = 0.5           # 走到站位后锁定几秒，小地图坐标跳一格不会马上又走（防抖）
STATIC_MOB_SECS = 10.0      # 怪物同一个位置这么久完全没动 → 当成背景误认（0＝关）
DANGER_X = 35               # 怪进到角色左右这么近（不分前后）→ 走路中先停下打（0＝关；只在巡逻 / 平台巡逻，定点不用）
DANGER_FRONT = 60           # 正前方这么近就先停下打，不直接撞上去
TRAVEL_FIGHT_MAX = 4.0      # 路上（不是站点）打怪每段最多几秒，超过先赶路（贴脸照打）
MOB_KEEP_CONF = 0.22        # 怪物双门槛：已在追踪的怪分数掉到这里也继续算
MOB_NEW_CONF = 0.40         # 新出现的怪至少要这个分数（和 YOLO 信心门槛取大的）
WALL_JUMP_GRAB = False       # 梯子靠墙（地图边缘 40～170px 内）：先贴墙站、按住上＋往梯子方向跳去抓
# ---- #42 抢怪模式（只在开启时生效；站位 / 回定点 / 捡东西照定点挂机，只接手『什么时候放』）----
GRAB_KEY = ""               # 抢放用的按键（空白＝主技能）
GRAB_LEAD = 1.0             # 提前量：预计刷新前几秒按（龙咆哮慢 8＋极速：按下 1.0 秒出伤害）
GRAB_MIN = 3                # 这一波范围内预计至少刷几只才抢
GRAB_RX = 400               # 抢放技能范围：左右（国服龙咆哮 800×600）
GRAB_UP = 350               # 往上
GRAB_DOWN = 250             # 往下
GRAB_ANIM = 1.5             # 出招动作时间（秒）
GRAB_CD = 2.0               # 冷却（秒）
GRAB_JOB = "龙骑·龙咆哮"     # 职业预设：龙骑·龙咆哮 / 冰雷·冰咆哮 / 自定义（介面切换时把下面数值填好）
GRAB_KEY_DK = ""            # 龙咆哮的按键（空白＝主技能）
GRAB_KEY_IL = ""            # 冰咆哮的按键（空白＝主技能）
GRAB_CAP = 15               # 技能最多打几只（龙咆哮 15、冰咆哮 6）；预计只数超过这个照这个算
GRAB_STATUS = {}            # 即时状态（介面读）
MEASURED_LAG = None         # #48 量到的双机延迟（秒）；状态列显示用


def fixed_like():
    """定点挂机、抢怪模式都是『站一个位置打』：走同一套定点流程。"""
    return MODE in ("fixed", "grab")


def grab_active():
    """抢放只在抢怪模式、而且抢放开关开着时生效（定点挂机不抢）。"""
    return MODE == "grab" and bool(GRAB_ON)


def grab_key():
    """抢放按键：依职业预设取对应的键，空白就用主技能。"""
    if GRAB_JOB.startswith("龙骑"):
        k = GRAB_KEY_DK
    elif GRAB_JOB.startswith("冰雷"):
        k = GRAB_KEY_IL
    else:
        k = GRAB_KEY
    return k or KEY_ATTACK
AUTO_LADDER_TPL = True      # 抓上梯子时自动切这条梯子/绳子的模板（还没有模板的才存）
SHORT_PLAT_RULES = True     # 短平台（宽度 ≤ 安全距离×3）站中间、轻点移动、不追怪
SHORT_PULSE = 0.04          # 短平台上每次轻点方向键几秒
SHORT_SETTLE = 0.08         # #54 短平台点完方向键停多久再看位置（参考值约 80ms）
CHAIN_SAME_DIR = True       # #36 连续同方向的动作（走台阶 → 走台阶 / 跳过去）中间不放方向键
NARROW_RULES = True         # #54 只有『窄平台跳窄平台』才在起跳前精细对位；落点宽的跳跃 / 下跳不对位（省时间）
AIR_STUCK_SECS = 2.0       # 显示『空中』但位置几秒不动 → 当成站在正下方的平台（0＝一直等落地）
PLAYER_HOLD_SEC = 1.5       # 认不到角色时，用最近的位置关系推算几秒（技能光效盖住、在空中）
DROP_MAP_ONLY = True        # 掉落物只认『这张图会掉的』（训练集生成器设定里每张图的清单）
DROP_STABLE_N = 3           # 装备：同一个位置要连续看到几次、而且都认成同一件才算（卷轴 2 次）
LOOT_EXCLUDE = ""           # 不捡的掉落物名称（逗号分隔；「选择要捡的装备」里取消勾选的）     # 掉落物分很多类时：信心用『掉落物类别前 3 高加总』（长得像的装备会互相分掉分数）
YOLO_DEVICE = "auto"        # auto=有显卡加速就用 / cpu=只用 CPU（例如核显要留给游戏时）
YOLO_THREADS = 2            # YOLO 用 CPU 跑时最多用几个核心（留给游戏）
UI_BOTTOM_PX = 80           # 画面最下面多少 px 是状态列/技能栏（不在这里找怪）
DOWN_JUMP_RETRY = True      # 下跳没跳下去就补按一次
CAST_EDGE_SAFE = 60         # 放技能时离平台边缘至少多远（技能有硬直，背后刷怪一撞就掉）；0＝不管
WALK_SAFE_MARGIN = 32       # 走路目标离平台边缘至少多远（0=不限制；小地图一格≈16px，留两格）
X_FILTER = False            # 水平座标平滑（旧版开关）
X_FILTER2 = True            # #52 新版：依按着的方向键推算格子内位置（小地图一格 16px）＋在绳子上吸附到绳子 x
LAG_COMP = True             # #51 延迟补偿：起跳 / 放方向键用『现在位置＋速度×双机延迟』判断（延迟用 #48 量到的）
LAG_COMP_MAX = 0.25         # 延迟补偿最多算几秒
EDGE_BY_SCREEN = True       # #47 离平台边缘多远：主画面量（准到几 px），跟小地图差 24px 内才采用
ATTACK_STUN = 0.0           # 主技能放完自己会被定住几秒（例如龙咆哮会晕自己），巡逻时多等这么久

# 巡逻模式
PATROL_STAY_MIN = 2.0       # 每站至少停几秒（让宠物捡东西）
PATROL_STAY_MAX = 25.0      # 每站最多停几秒（怪一直刷也要走）
PATROL_IDLE_LEAVE = 1.5     # 连续几秒没看到怪就去下一站
PATROL_BLIND_CASTS = 2      # 没有怪物模板时，每站盲放几次主技能
LOOT_ON_DROP = True         # YOLO 看到掉落物（装备/卷轴…）就过去捡（需要模型有掉落物类别）
LOOT_DROP_KEYS = "裝備,装备,卷軸,卷轴,武器,防具,飾品,饰品,valuable,高價值,高价值"   # 類別名包含這些字才去撿（逗號分隔；空白＝全部掉落物）
LOOT_SCROLL_KEYS = "卷轴,卷軸,强化,強化,scroll"   # 类别名有这些字的算卷轴（独立类别模型才分得出来）
BARRACK_SCROLL = True
BARRACK_SAVE = True
BARRACK_THRESHOLD = 0.88
BARRACK_FRAMES = 2
BARRACK_MS = 300
LOOT_SCROLL_CONF = 0.35     # 卷轴的门槛（比较低：漏捡卷轴损失大，宁可多跑几趟）
SCROLL_MEMORY_SECS = 120    # 12/03：确认过的卷轴记住位置几秒（被钱堆盖住看不到也照样去捡）
SCROLL_MUST = True          # 卷轴一定去捡：不看『附近有没有怪』，捡不到 1 分钟后再试（装备是 5 分钟），到了多找一下
LOOT_ONLY_SCROLL = False    # 只捡卷轴，其他装备都不理
DROP_NEED_MOB = True        # 只捡『附近最近有怪』的掉落物：没有怪的地方冒出来的多半是认错（例如开着的道具窗口）
DROP_MOB_NEAR = 240         # 掉落物离最近出现过的怪多近才算（px，水平）
DROP_MOB_MEMORY = 180.0     # 怪出现过的位置记几秒（掉落物在地上会留很久，怪早就死了也要算）
DROP_FAIL_COOLDOWN = 300    # 走到了也按了捡取键还在（认错或别人的东西）：那附近几秒内不再去
DROP_SNAPSHOT = True        # 去捡掉落物时，把那个东西的小截图存到『掉落截图』（档名带信心分数）
LOOT_DROP_CONF = 0.55       # 掉落物的信心分数至少多少才去捡（比怪物严一点：地上一堆钱时，偶尔会有一叠被误认成装备）
LOOT_DROP_WAIT = 5.0        # 走到掉落物旁最多等几秒（先等宠物捡，还在就按捡取键）
LOOT_MAX_SEC = 60.0         # 巡图捡物最长几秒，超过就放弃剩下的平台、直接回定点（0=不限）
VGRAB_TRIES = 3             # 12/03：绳子正下方原地跳抓最多试几次就换回边走边跳（P1 有怪时原地跳常被撞开，6 次要 12 秒）
CLIMB_BLOCK_FAILS = 2       # 抓梯子连续失败几次，就先原地攻击清怪（怪挡在梯子下）
CLIMB_BLOCK_ATTACK = 1.5    # 清怪攻击几秒
RECORD_FILE = "事件记录.csv"
PROFILE_NAME = ""           # 目前角色名（介面会填） # 测谎、掉落等事件纪录（Excel 可直接开）
SHIFT_EVERY = 30.0          # 原地打太久会掉伤害：每隔几秒换个站位（0=不换）
SHIFT_DIST = 40             # 换站位时左右移动多少 px（以定点/站点为中心轮流：中→右→中→左）
PATROL_STYLE = "anchor"     # anchor=站在站位打，同层远处的怪走过去补（远程/大范围）/ sweep=在平台安全线之间来回扫（近战）
PATROL_APPROACH = True      # 同一层、技能打不到的怪要不要走过去打
PATROL_MAX_HITS = 15        # 同一只怪打几次都不消失就当误判、先忽略
PATROL_MAX_HIT_SECS = 4.0   # 同一只怪连续打超过几秒都不消失也先忽略（0=只看次数）
PATROL_CHASE_TIMEOUT = 2.0  # 追同一只怪超过几秒还没进攻击盒就放弃
PATROL_CHASE_STALL = 0.6    # 追击中距离连续几秒没缩短就提前放弃（怪同向走/比你快）
PATROL_CHASE_IGNORE = 6.0   # 放弃后忽略这只怪几秒
PATROL_CHASE_LEAD = True    # 依怪的移动方向调整停点：远离就多走一点，迎面来就少走/原地等
# 平台巡逻自己的一套
PLAT_STYLE = "anchor"
SWEEP_REST_CONFIRMED_EMPTY = True  # 本机单平台扫荡；不写入用户设置
SMART_HOLD60 = {}  # map -> platform -> minimum visible pack to keep fighting
SMART_PATROL = False
HYBRID_LOOP85 = False
DYNAMIC_SKILLS40 = False
DENSITY_ORDER = False
AVOID50 = {}
FULL_PATROL_ROUTES = {}       # 地图 ID -> 按顺序巡逻的平台编号
FULL_PATROL_DWELLS = {}       # 地图 ID -> {route: 原顺序快照, seconds: 各站秒数或空}


def sweep_can_rest():
    return SWEEP_REST_CONFIRMED_EMPTY and MODE == "platform" and PATROL_STYLE == "sweep" and not REMOTE_HOST


def full_stop_times(settings, key, route):
    """仅接受与本站序一致的时间，旧配置、失配项和无效值沿用默认。"""
    entry = settings.get(key) if isinstance(settings, dict) else None
    times = entry.get("seconds") if isinstance(entry, dict) and entry.get("route") == route else None
    if not isinstance(times, list) or len(times) != len(route):
        return [None] * len(route)
    return [float(t) if type(t) in (int, float) and 0.1 <= t <= 3600 else None for t in times]


PLAT_APPROACH = True
PLAT_CHASE_LEAD = True
PLAT_MAX_HITS = 15
PLAT_MAX_HIT_SECS = 4.0
PATROL_HOLD_RECOVERY_SECS = 0.35
PATROL_RANGE_GRACE_SECS = 0.3
PATROL_RANGE_GRACE_PX = 12
PATROL_TRACK_GRACE_SECS = 0.35
PATROL_REPRESS_SECS = 1.8
PLAT_CHASE_TIMEOUT = 2.0
PLAT_CHASE_STALL = 0.6
PLAT_CHASE_IGNORE = 6.0
PLAT_SHIFT_EVERY = 30.0
PLAT_SHIFT_DIST = 40
PLAT_RETURN_NO_FIGHT = True
# 每个模式自己的参数：开始时把『别名』的值套到程式实际用的参数上（定点挂机用原本的）
# #抢怪独立模式：站位 / 归位 / 换站位自己一套（GR_xxx；空白＝跟定点挂机一样）
GR_HOME_PLATFORM = None
GR_HOME_X = None
GR_HOME_TOLERANCE = None
GR_HOME_SETTLE = None
GR_SHIFT_EVERY = None
GR_SHIFT_DIST = None
GR_ATTACK_FACING = None
GRAB_ON = True              # 抢怪模式里『抢放』开关（F8 / 迷你面板『抢』可以随时暂停抢放，只打平常的）

MODE_OVERRIDES = {
    "grab": {"HOME_PLATFORM": "GR_HOME_PLATFORM", "HOME_X": "GR_HOME_X", "HOME_TOLERANCE": "GR_HOME_TOLERANCE",
             "HOME_SETTLE": "GR_HOME_SETTLE", "SHIFT_EVERY": "GR_SHIFT_EVERY", "SHIFT_DIST": "GR_SHIFT_DIST",
             "ATTACK_FACING": "GR_ATTACK_FACING"},
    "platform": {"PATROL_STYLE": "PLAT_STYLE", "PATROL_APPROACH": "PLAT_APPROACH",
                 "PATROL_CHASE_LEAD": "PLAT_CHASE_LEAD", "PATROL_MAX_HITS": "PLAT_MAX_HITS",
                 "PATROL_MAX_HIT_SECS": "PLAT_MAX_HIT_SECS", "PATROL_CHASE_TIMEOUT": "PLAT_CHASE_TIMEOUT",
                 "PATROL_CHASE_STALL": "PLAT_CHASE_STALL", "PATROL_CHASE_IGNORE": "PLAT_CHASE_IGNORE",
                 "SHIFT_EVERY": "PLAT_SHIFT_EVERY", "SHIFT_DIST": "PLAT_SHIFT_DIST",
                 "RETURN_NO_FIGHT": "PLAT_RETURN_NO_FIGHT"},
}


# 每个模式各自一套技能（定点用本来的；平台巡逻 PLAT_xxx、抢怪 GR_xxx）
MODE_SKILL_KEYS = ("KEY_ATTACK", "ATTACK_INTERVAL", "ATTACK_RANGE_X", "ATTACK_RANGE_Y", "ATTACK_RANGE_UP",
                   "ATTACK_RANGE_DOWN", "ATTACK_MIN_MOBS", "ATTACK_DIRECTIONAL", "ATTACK_STUN", "KEY_SKILL2",
                   "SKILL2_INTERVAL", "FIGHT_RANGE", "FIGHT_Y_RANGE", "CAST_EDGE_SAFE", "SKILLS")


def _init_mode_skill_keys():
    g = globals()
    for pre, mode in (("PLAT_", "platform"), ("GR_", "grab")):
        for k in MODE_SKILL_KEYS:
            if k in g:
                g.setdefault(pre + k, list(g[k]) if isinstance(g[k], list) else g[k])
                MODE_OVERRIDES.setdefault(mode, {})[k] = pre + k


def apply_mode_overrides():
    """依 MODE 把该模式自己的参数套上去（可以重复呼叫）。"""
    g = globals()
    for base, alias in MODE_OVERRIDES.get(MODE, {}).items():
        if alias in g and g[alias] not in (None, ""):     # 空白＝照共用 / 定点的
            g[base] = g[alias]
    skills_only()


def simple_to_skills(get):
    """旧的『简易设定』主 / 副技能 → 技能清单项目（get(k) 取参数）。"""
    out = []
    try:
        if get("KEY_ATTACK"):
            ry = float(get("ATTACK_RANGE_Y") or 250)
            out.append({"name": "主技能", "key": get("KEY_ATTACK"), "type": "aoe", "rx": float(get("ATTACK_RANGE_X") or 400),
                        "ry": ry, "up": float(get("ATTACK_RANGE_UP") or ry), "down": float(get("ATTACK_RANGE_DOWN") or ry),
                        "min": int(get("ATTACK_MIN_MOBS") or 1), "cd": 0,
                        "wait": float(get("ATTACK_INTERVAL") or 1.0) + float(get("ATTACK_STUN") or 0),
                        "face": bool(get("ATTACK_DIRECTIONAL"))})
        if get("KEY_SKILL2"):
            out.append({"name": "副技能", "key": get("KEY_SKILL2"), "type": "single",
                        "rx": float(get("FIGHT_RANGE") or 150), "ry": float(get("FIGHT_Y_RANGE") or 60),
                        "min": 1, "cd": 0, "wait": float(get("SKILL2_INTERVAL") if get("SKILL2_INTERVAL") not in (None,"") else .7), "face": True})
    except (TypeError, ValueError):
        pass
    return out


def skills_only():
    """12/01：每个模式只用技能清单（简易设定拿掉）。
    清单空的（旧设定）→ 照原本的主 / 副技能转成清单；
    再从清单推出程式其他地方用的『主技能 / 补刀键』：主技能＝清单第一个群攻（没有就第一个），
    补刀＝清单第一个单体（没有就跟主技能一样）——不会再用到清单以外的键。"""
    g = globals()
    explicit = bool(g.get("SKILLS"))
    if explicit:
        g["SKILLS"] = [s for s in g["SKILLS"] if s.get("enabled",True)]
    sk = [s for s in (g.get("SKILLS") or []) if s.get("key") and s.get("type") != "teleport"]
    if explicit and not sk:
        g["KEY_ATTACK"]=g["KEY_SKILL2"]=""
        return
    if not sk:
        sk = simple_to_skills(lambda k: g.get(k))
        if sk:
            g["SKILLS"] = list(sk)
    if not sk:
        return
    main = next((s for s in sk if s.get("type") in ("aoe", "control")), sk[0])
    single = next((s for s in sk if s.get("type") == "single"), None)
    g["KEY_ATTACK"] = main["key"]
    g["ATTACK_RANGE_X"] = int(float(main.get("rx", 400)))
    g["ATTACK_RANGE_UP"] = int(float(main.get("up", main.get("ry", 250))))
    g["ATTACK_RANGE_DOWN"] = int(float(main.get("down", main.get("ry", 250))))
    g["ATTACK_RANGE_Y"] = max(g["ATTACK_RANGE_UP"], g["ATTACK_RANGE_DOWN"])
    g["ATTACK_MIN_MOBS"] = int(main.get("min", 1) or 1)
    g["ATTACK_DIRECTIONAL"] = bool(main.get("face", False))
    g["ATTACK_INTERVAL"] = float(main.get("wait", 1.0) or 1.0)
    g["ATTACK_STUN"] = 0.0
    g["KEY_SKILL2"] = single["key"] if single else None
    if single:
        from 战斗与巡逻.控制入口 import delay85
        g["SKILL2_INTERVAL"] = delay85(single.get("wait"))

# 测谎（谎言探测仪）：出现就暂停挂机、放开按键、响提示音，等你手动过关后自动继续
LIE_WATCH = True
LIE_AUTO_RECORD = True
LIE_WINDOW_THRESHOLD = 0.80   # 测谎『窗口』模板（提示画面、说明文字）的比对门槛；标题字用 LIE_THRESHOLD
# ---- 接花（祭司的神圣祈祷）：有个『死花』站在固定位置放花，快到期就过去吃 ----
FLOWER_ENABLED = False
FLOWER_POINT = None          # {"p": 平台, "x": x}：站在死花旁边的位置（在介面按『用目前位置』设定）
import 视觉识别.神圣祈祷识别 as holy_symbol
FLOWER_LEVEL = 0
FLOWER_RANGE = True
FLOWER_CROSS62 = False

def patrol_plan62(get, point):
    full = get("PLAT_STYLE") == "full"
    scope = "全图巡逻 · 可换层" if full else f"单平台 P{get('PLAT_PLATFORM') or '未选'} · 偏离即返回"
    if not get("FLOWER_ENABLED"):
        return scope + " · 接花关闭"
    if not point:
        return scope + " · 接花点未设置"
    anchor = f"L{point['rope']} y={point.get('y')}" if point.get("rope") else f"P{point.get('p')} x={point.get('x')}"
    cross = full or get("FLOWER_CROSS62",False)
    return scope + (" · 可跨层接花 " if cross else " · 仅本层接花 ") + anchor

def flower_warning62(md,get,point):
    if (not md or get("MODE")!="platform" or get("PLAT_STYLE")=="full" or
            not get("FLOWER_ENABLED") or get("FLOWER_CROSS62",False) or not holy_symbol.valid(md,point)):
        return ""
    p=next((p for p in md.platforms if str(p.id)==str(get("PLAT_PLATFORM"))),None)
    if p is None:return ""
    zone=None
    if get("FLOWER_RANGE"):
        try:
            lv=holy_symbol.level(int(get("FLOWER_LEVEL") or 0),int(get("FLOWER_DURATION") or 0))
        except (TypeError,ValueError):
            return "请核对花等级和周期"
        zone=holy_symbol.zone(md,point,lv)
    if zone and zone.safe_x(p,zone.x,WALK_SAFE_MARGIN) is not None:return ""
    if not zone and point.get("p")==p.id:return ""
    return f"P{p.id} 无安全接花站位，保留本层巡逻。请核对祭司位置"
FLOWER_DURATION = 120        # 死花放花的周期（秒）：两次放花之间隔多久（官方神圣祈祷 2311003 满级持续 120 秒）
FLOWER_AUTO = True
FLOWER_DIGITS60 = True
FLOWER_GRACE = 5
FLOWER_LEAD = 15             # 剩几秒就出发（离得远、路上常被撞就调大）
FLOWER_WAIT_MAX = 130        # 到点后最多等几秒（从到达开始算），等不到就先回去打怪
FLOWER_ATTACK_WAIT = True    # 等花的时候继续放主技能（接花点有怪时有用）
FLOWER_ICON = "神圣祈祷图示.png"
FLOWER_THRESHOLD = 0.70
LIE_THRESHOLD = 0.88
LIE_TITLE_CONFIRM = 0.72   # 『游戏提示』这种只有一行字的模板过线时，标题『谎言探测仪』至少要这么像才算（防聊天框误报）
LIE_RESUME_AFTER = 3.0      # 测谎视窗消失几秒后继续
# 测谎模板比对的缩放：游戏视窗大小 / 双机传过来的画面缩放不同时，测谎窗口在画面上会变大变小（以前只有 0.92~1.08，会漏认）
LIE_SCALES = (0.8, 0.86, 0.93, 1.0, 1.07, 1.15, 1.25)   # 含 1.0；文字模板差 6% 以上就对不上
PORTAL_GUARD = 40           # 离传送门左右几 px 以内（不在梯子上）就不按『上』，免得误入传送门出图（0=关）
MAP_LOST_PAUSE = 6.0        # 小地图连续认不到几秒就暂停＋提示（误入传送门、掉线、断线）；0=关

# 增益技能（定时放）：[{"key": "1", "every": 180, "name": "神圣之火"}, ...]
BUFFS = []
# 攻击技能清单（不限个数；有填就取代上面的主技能 / 副技能）。排越前面越优先，条件符合就放。
# 每个：{"name", "key", "type": aoe群攻/single单体/control控场, "rx" 水平范围, "ry" 垂直范围,
#        "min" 范围内至少几只才放, "cd" 冷却秒（同一招多久才能再放）, "wait" 放完等几秒（出招+硬直）, "face" 放之前转向怪}
SKILLS = []
SIDE_STICKY = True          # 有方向的技能：继续打上一招那边，另一边明显多才转身（防左右来回转）
SIDE_SWITCH_MORE = 0.5      # 另一边要多几只怪才转身（同平台算 1、隔壁平台算 0.5）
SIDE_LOG = True             # 两边都有怪时，日志写选了哪边（6 秒一次）
FACE_TAP = 0.08             # 转身按方向键多久（被打硬直时太短会被吃掉）
SIDE_FACE_CLOSE = 40        # 另一边有怪贴到这么近（px）也转身
SKILL_MOB_MARGIN = 0        # 技能范围的边缘余量（px）：正数＝往外多算（贴边的怪也算），负数＝往里缩（免得对着边缘挥空）
SKILL_Y_TOL = 10            # 上下判断的误差容许（怪物框、脚底位置有几 px 误差）
SKILL_BACK = 30             # 有方向的技能：身后多近的怪也算打得到（贴在身上的）

import 战斗与巡逻.巡图拾取 as loot_follow85
LOOT_POLICY85="智能跟随"
LOOT_AUTO_TIME85=True
LOOT_ENABLED = False        # 补漏：是否定时全图捡（看到掉落物就去捡是 LOOT_ON_DROP）
LOOT_MODE = "pet"           # pet=走到平台中间停留，让宠物捡 / walk=从一端走到另一端边走边按捡取
LOOT_DWELL = (3, 5)         # pet 模式：每个平台最多停留几秒（随机）
DROP_ON_GROUND = True       # 掉落物要贴在平台上才算（浮在半空的是宠物 / 角色身上的装备）
DROP_GROUND_UP = 30         # 框下缘最多可以比平台表面高几 px（掉落物会上下浮动；画面换算误差）
LOOT_DWELL_EARLY = True     # 停满 LOOT_DWELL_MIN 秒后，这一层看不到掉落物、也没怪就提早走
LOOT_DWELL_MIN = 0.8        # 每个平台至少停几秒（让宠物有时间看到 / 捡）
LOOT_FIGHT = "none"         # 巡图时打不打怪：none=不打（最快）/ dwell=只在平台停留时打 / all=路上也打
LOOT_PRECLEAR = 1           # 出发巡图前，在定点放几次主技能清场（0=不放）
FIGHT_RANGE = 300           # 停留时，水平距离多少 px 内的怪才打（萤幕像素）
ATTACK_ONLY_IF_MOBS = False # 定点时：画面上看不到怪就少放主技能（省 HP / 效率），仍每 ATTACK_IDLE_EVERY 秒放一次
ATTACK_IDLE_EVERY = 5.0     # 画面上没怪时，多久还是放一次（照顾画面外的平台）
FIGHT_Y_RANGE = 70          # 怪物脚底和角色脚底高度差多少 px 内，才算同一层
LOOT_EVERY = (180, 300)     # 每 3~5 分钟巡一次（秒，随机）
FIXED_ROAR_COMBO = False     # 定点试验：贴身枪连击后接两次龙咆哮
GUARD_ON = True             # 定点护身：定点平台上贴近自己的怪先用单体快招（枪连击）打掉，再放大招（技能清单要有单体技能）
GUARD_RANGE = 150           # 护身范围：同一层左右几 px（枪连击射程约 150）
HOME_JUMP_OFF = 80          # 定点挂机：被推离定点超过这么多、回去路上有怪挡 → 往定点方向跳过去（不在偏的位置放技能）；0＝关

TEST_LOG = True             # 测试阶段：问题截图放宽（同类 30 秒一张、每小时最多 150 张；被撞下去每次都存，含之前 2 秒的过程）
LOCK_PROBE_EVERY = 20       # 每几次大招量一次『放完多久能动』（0＝不量；12/02 已量到 2.2 秒左右，改成偶尔量就好，少打断）
LAST_BIG_CAST = [0.0]       # 最后一次按大招的时间
MEASURED_LOCK = None        # 量到的大招锁定时间（秒）
DROP_STILL_SECS = 3.0       # 装备要在同一个位置（±12px）连续待满几秒才去捡（宠物光环会动；卷轴不用等）
DROP_NEAR_SELF = 100        # 离自己左右这么近（同一层）的装备不特地去捡：宠物会捡，而且常是宠物 / 自己身上的东西（0＝关）
LOOT_SKIP_SEEN = True       # 宠物巡图仅跳过近期已覆盖的站位
PET_REACH = 150             # 宠物会跳到隔壁平台捡东西的距离（同一层、空隙几 px 内）
LOOT_VIEW_FRESH = 90.0      # 『最近站过』＝几秒内
LOOT_ROUTE_OPT = True       # 动态规划允许按寻路成本重排
LOOT_ROUTE = [7, 6, 4, 2, 3, 5]  # 每站可写成数字，或 {"p": 平台, "x": 站位(可省), "dwell": 停留秒(可省)}


def normalize_route(route):
    """把巡图路线统一成 [{"p": int, "x": int|None, "dwell": float|None}, ...]。旧格式 [7,6,4] 也能读。"""
    return _route_format.normalize_route(route)

# 小地图黄点相对于脚底的高度（世界 px）。在 P5 实测：黄点 y=-458，平台 y=-406
DOT_ABOVE_FEET = 52
# HP/MP 条位置（从你的截图量的；y 从画面底部往上数）
HP_BAR_X = (221, 325)
MP_BAR_X = (329, 431)
BAR_Y_FROM_BOTTOM = 14

# 介面（主窗口与设置/主窗口.py）用的挂勾：日志输出、每一帧的画面与状态、停止讯号
LOG_FN = print
ON_FRAME = None                 # callable(frame, state)
STOP_EVENT = threading.Event()
INTERNAL_HOTKEYS = True         # bot 自己侦测 F11/F12（介面模式下由介面用全域热键处理，会关掉这个）

# 角色物理（换角色时改这三个；AUTO_PHYSICS 开启时，下面几个移动参数会依此自动计算）
SPEED_PCT = 100             # 角色能力视窗的「移动速度」%
JUMP_PCT = 100              # 角色能力视窗的「跳跃力」%
SPEED_BONUS = 0             # 额外加成由方案指定，默认不叠加
AUTO_PHYSICS = True
LADDER_JUMP_STYLE = "run"   # 跳梯方式：run=边走边跳（不在边缘停）/ hold=停下量好距离再跳 / tap=旧版
LADDER_RUN_TAKEOFF = 70     # 边走边跳：离梯子多远起跳（px）；跳不到就调小、常跳过头就调大
JUMP_LADDER_REACH = 95      # 新版跳梯：原地起跳一路按方向键大约飞多远（px），离梯子比这远就先走近
LADDER_JUMP_SCALE = 1.0     # 跳梯方向键时间的修正倍率（自动学习：跳过头就调小、不够远就调大）

# 客户端物理常数（Physics.img 常见数值）
import 数据与分析.国服数据 as cn_data
BASE_WALK, JUMP_V0, GRAVITY, FALL_MAX = cn_data.motion() or (125.0, 555.0, 2000.0, 670.0)


def platform_margin():
    """离平台边缘的安全距离（走路、放技能取大的）。"""
    return max(WALK_SAFE_MARGIN, CAST_EDGE_SAFE + 10, 10)


def is_short(p):
    """短平台：宽度不到安全距离 3 倍 → 一律站中间、轻点移动、不追怪（#35）。"""
    return p is not None and SHORT_PLAT_RULES and (p.x_max - p.x_min) <= platform_margin() * 3


_CUR_JQ = False                 # 目前地图是跳跳图（移速跳跃锁 100%）


def is_jq_map(md):
    try:
        ids = {x.strip() for x in str(JQ_MAPS or "").split(",") if x.strip()}
        return str(md.id) in ids
    except Exception:
        return False


def set_cur_map(md):
    global _CUR_JQ
    _CUR_JQ = is_jq_map(md) if md is not None else False


def physics(md=None, *, preview=None, preview_bonus=None):
    """依移速/跳跃力算出角色的移动能力。跳跳地图一律当 100% / 100%（游戏会锁住）。"""
    jq = is_jq_map(md) if md is not None else _CUR_JQ
    sp_, jp_ = (100, 100) if jq else (preview or (SPEED_PCT, JUMP_PCT))
    spd, jmp = min(sp_, 140) + int(SPEED_BONUS if preview_bonus is None else preview_bonus), min(jp_, 123)   # 跳跃力上限：官方面板看得到 121%，不是 120（12/01 改）
    walk = BASE_WALK * spd / 100                  # 走路速度 px/s
    v0 = JUMP_V0 * jmp / 100                      # 起跳速度 px/s
    height = v0 * v0 / (2 * GRAVITY)              # 最高跳跃高度
    air = 2 * v0 / GRAVITY                        # 原地跳回同高度的时间
    return {"walk": walk, "v0": v0, "gravity": GRAVITY, "fall_cap": FALL_MAX, "height": height, "air": air, "reach": walk * air,
            "rope_preferred": LADDER_RUN_TAKEOFF,
            "stop_early": max(6, walk * 0.06),    # 放开方向键后大约会滑多远
            "edge_margin": max(30, walk * 0.23)}  # 跳梯起跳点离边缘多远才不会滑下去


def physics_text(preview=None):
    p = physics(preview=preview)
    return (f"走路 {p['walk']:.0f}px/s｜跳高 {p['height']:.0f}px｜滞空 {p['air']:.2f}s｜"
            f"助跑跳最远 {p['reach']:.0f}px")


import 战斗与巡逻.巡逻精度 as precision

def patrol_jump_window(edge, sign, target, y, ph, lag, adjustment=0, measured=None):
    """仅为有足够落点余量的跨台跳预留输入延迟。"""
    if target is None or y is None or not lag:
        return 20
    near=target.x_min if sign>0 else target.x_max
    gap=(near-edge)*sign
    if gap<0:return 20
    rise=max(0,y-target.surface_y_at(near))
    if rise>=ph['height']:return 20
    reach=ph['reach']*.5*(1+(1-rise/ph['height'])**.5)
    if measured is not None and 0<measured<reach:
        reach=max(reach-8,measured)
    return max(20,min(46,reach-gap-18,16+ph['walk']*lag*.8+adjustment))


def patrol_rope_distance(raw_distance, predicted, speed, lag):
    # 起步延迟包含加速和画面回传；整段外推会提前判定越过起跳窗。
    ahead=min(16.,speed*lag*.45)
    return min(raw_distance,max(predicted,raw_distance-ahead))


def link_delay(link):
    # RTT 包含抓图处理，按键往返单独平滑，限制尖峰影响。
    rtt=max(0,min(100,getattr(link,"rtt_ms",0) or 0))
    key=getattr(link,"key_latency_ms",None)
    if key is None:
        return min(80,rtt)/1000
    sample=min(150,max(0,key))
    avg=getattr(link,"_brake_ms",sample)
    return min(80,(rtt+avg)*.5)/1000


def drop_window(g,e,x,lo,hi,bad):
    if hi-lo>=32 or not hasattr(g,"plat"):
        return lo,hi
    # 逐像素验证首个落点、两端余量及绳梯，不能跨越中间的禁跳点。
    def safe(v):
        return g.can_drop_at(e,v) and all(abs(v-b)>24 for b in bad)
    if not safe(x):
        return lo,hi
    left=right=x
    for sign in (-1,1):
        for step in range(1,33):
            v=x+sign*step
            if not safe(v): break
            if sign<0: left=v
            else: right=v
    return left,right


def walk_stop_early():
    """提早多少 px 放开方向键（角色有滑行）。远端模式再加上网路往返的时间会多走的距离。"""
    base = physics()["stop_early"] if AUTO_PHYSICS else WALK_STOP_EARLY
    if REMOTE_HOST:
        try:
            from 连接与构建.远程连接 import _link
            if _link is not None:
                base += physics()["walk"] * link_delay(_link)
        except Exception:
            pass
    return base


def edge_margin():
    return physics()["edge_margin"] if AUTO_PHYSICS else EDGE_MARGIN


# 移动参数
WALK_STOP_EARLY = 10        # 提早几 px 放开方向键（惯性会再滑一点）
EDGE_MARGIN = 40            # 跳上梯子时，离平台边缘多少 px 起跳（原地起跳，不用太靠边；太靠边停下时会滑出去）
LADDER_TOL_X = 24           # 判定「在梯子上」的 x 容差
LADDER_TEMPLATE = "通用梯子.png"   # 主画面梯子模板（对准梯子用，精度 1px）
LADDER_ALIGN_TOL = 4        # 主画面对准梯子的容差（px）
CLEAR_BEFORE_LADDER = 1     # 上梯子前先放几次龙咆哮清怪（避免在梯子上被打下来）
RETURN_NO_FIGHT = True      # 被撞下去、回定点的路上不放技能（不清怪、不补刀，走不动就跳）
EXIT_MAX_ABOVE = 160        # 跳下梯子最高在平台上方几 px 起跳（太高会碰到上一层的怪）
EXIT_UPPER_GAP = 60         # 起跳点离上一层平台至少留多少 px
EXIT_TARGET_IN = 0          # 跳下梯子想落在离平台边缘多远（px）；0＝自动：平台一半宽，最多 150
EXIT_ABOVE = 48             # 从梯子跳下时，比平台高多少 px 起跳：高一点在空中久、落点离边缘远，比较不会被边缘的怪撞下去
CROSS_MODE = "auto"         # 同一层左右平台：auto=依跳跃距离自动判断 / ladder=经过梯子 / jump=助跑直接跳过去
CROSS_RUNUP = 60            # 直接跳过去时，从离边缘多远开始助跑（px）
CROSS_TAKEOFF = 8           # 离边缘多少 px 时起跳
LADDER_JUMP_HOLD = 0.08     # 跳上梯子时方向键按多久（秒，原地起跳）；会依结果自动微调（跳过头就减、不够远就加）
POST_LAND_WALK = 0.25       # 落地后继续往内侧走多久（秒），离开平台边缘的怪
CLEAR_AFTER_LANDING = True  # 落地后回头放一次主技能，清平台边缘的怪


# -----------------------------------------------------------------
# 从 config.json 读设定（打包成 exe 后也能改设定，不用动程式码）
# config.json 放在 exe / 战斗与巡逻/核心运行.py 同一个资料夹，里面写的值会盖掉上面的预设值
# -----------------------------------------------------------------
def _app_dir():
    import os
    if getattr(sys, "frozen", False):          # PyInstaller 打包后
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# 运行设置须在注册字段和读取配置前就绪，避免启动后覆盖已保存值。
EXP_STALL_SEC = 180          # 有效挂机秒数，0 关闭零增长提醒
ALERT_SOUND = ""            # 测谎／出图提示音：自选 .wav 档（空白＝内建的警报声）
PLAYER_BY_YOLO = True       # 用 YOLO 认『我的角色』（跟着角色走：模型是用这个角色训练的才开；其他角色关掉，只用名牌）
FACING_FUSE = True          # #53 面朝方向：YOLO 姿势 / 模板 / 刚按的方向键一起判断，加防抖
BOX_FACE_CORR = True        # #46 YOLO 人物框中心按面朝修正（框会把长枪框进去，转身时中心跳十几 px）

def _load_config():
    import json
    import os
    os.chdir(_app_dir())                       # 让相对路径（地图 JSON 等）一律以程式所在资料夹为准
    path = _layout.locate(os.path.join(_app_dir(), "config.json"))
    if not os.path.exists(_layout.locate(path)):
        return
    from pathlib import Path
    import 配置与维护.配置存储 as astra_store
    globals().update(astra_store.runtime_values(astra_store.read(Path(path)), globals()))
    print(f"已读取 {path}")


_init_mode_skill_keys()
# 在载入用户配置之前固定可配置字段，避免文件字段覆盖函数和线程对象。
_CONFIG_KEYS85 = frozenset(
    key for key, value in globals().items()
    if key.isupper() and not key.startswith("_")
    and key not in {"MODE_OVERRIDES", "MODE_SKILL_KEYS", "PLANS", "PLAN", "PROFILES", "PROFILE"}
    and (value is None or isinstance(value, (int, float, str, list, tuple, dict)))
)
_TUPLE_KEYS85 = frozenset(k for k in _CONFIG_KEYS85 if isinstance(globals()[k], tuple))
_CONFIG_ERROR = None
try:
    _load_config()
except (OSError, ValueError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
    _CONFIG_ERROR = type(exc).__name__



# =================================================================
# 输入：Win32 SendInput + 扫描码（游戏通常只认扫描码）
# =================================================================
SCANCODES = {
    "enter": (0x1C, False),
    "left": (0x4B, True), "right": (0x4D, True), "up": (0x48, True), "down": (0x50, True),
    "alt": (0x38, False), "ctrl": (0x1D, False), "shift": (0x2A, False), "space": (0x39, False),
    "insert": (0x52, True), "delete": (0x53, True), "home": (0x47, True), "end": (0x4F, True),
    "pageup": (0x49, True), "pagedown": (0x51, True),
    **{c: (code, False) for c, code in zip("1234567890", range(0x02, 0x0C))},
    **{c: (code, False) for c, code in zip("qwertyuiop", range(0x10, 0x1A))},
    **{c: (code, False) for c, code in zip("asdfghjkl", range(0x1E, 0x27))},
    **{c: (code, False) for c, code in zip("zxcvbnm", range(0x2C, 0x33))},
}
VK_F11, VK_F12 = 0x7A, 0x7B


def pick_file(*names):
    """回传第一个存在的档案（中文新档名优先，旧的英文档名当备案）；都不存在就回传第一个。"""
    for n in names:
        if n and os.path.exists(_layout.locate(n)):
            return _layout.locate(n)
    return names[0] if names else ""


class LieWatch:
    """
    侦测『谎言探测仪』（只侦测、提醒，不会去解题）。资料夹里所有『测谎*.png』都会拿来比对：
      测谎标题*.png   视窗标题列的『谎言探测仪』几个字（提示画面、游戏画面都有）
      测谎窗口*.png   开始前的提示画面（『X秒后，测谎小游戏开始』、示意图）、游戏中的底部说明文字
    看到提示画面就能提早几秒暂停。觉得认不到，可以自己截图存成『测谎xxx.png』放进资料夹。
    """
    OLD = ("lie_detector.png", "lie_detector2.png")       # 旧版的英文档名（没有中文档时才用）

    def __init__(self):
        import glob
        files = sorted(glob.glob(_layout.locate("测谎*.png")))
        if not files:
            files = [f for f in self.OLD if os.path.exists(_layout.locate(f))]
        self.tpls = []                                       # (名称, 是不是大窗口模板, [各尺寸模板])
        for fn in files:
            img = cvio.imread(fn, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            big = os.path.basename(fn).startswith("测谎窗口")
            if big:                                          # 大模板用一半解析度比对，快 4 倍
                img = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            scs = [cv2.resize(img, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
                   for sc in LIE_SCALES]
            self.tpls.append((os.path.splitext(os.path.basename(fn))[0], big, scs))
        self.last_score = 0.0
        self.last_name = ""

    def seen(self, frame):
        if frame is None or not self.tpls:
            return False
        # 测谎窗口只会出现在游戏视窗中间：只比中间那块（左右各切掉 15%、上面 3%、下面 12%），
        # 快很多，旁边的技能特效、聊天、掉落物名字也不会被误认
        h, w = frame.shape[:2]
        g = cv2.cvtColor(frame[int(h * 0.03):int(h * 0.88), int(w * 0.15):int(w * 0.85)], cv2.COLOR_BGR2GRAY)
        half = None
        best, best_name, best_margin = 0.0, "", -9.0
        title_best = 0.0
        text_hit = None                     # 只有一行字的模板（游戏提示）过线：要再看到标题才算（#58 聊天框误报）
        for name, big, scs in self.tpls:
            src = g
            if big:
                if half is None:
                    half = cv2.resize(g, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
                src = half
            th = LIE_WINDOW_THRESHOLD if big else LIE_THRESHOLD
            text_only = "游戏提示" in name
            v = 0.0
            for t in scs:
                if t.shape[0] > src.shape[0] or t.shape[1] > src.shape[1]:
                    continue
                v = max(v, float(cv2.matchTemplate(src, t, cv2.TM_CCOEFF_NORMED).max()))
                if v >= th and not text_only:
                    break
            if name.startswith("测谎标题"):
                title_best = max(title_best, v)
            if v - th > best_margin:
                best, best_name, best_margin = v, name, v - th
            if v >= th:
                if text_only:
                    text_hit = (v, name)
                    continue
                self.last_score, self.last_name = v, name
                self.last_text_only = False
                return True
        if text_hit is not None and title_best >= LIE_TITLE_CONFIRM:
            self.last_score, self.last_name = text_hit
            self.last_text_only = True
            return True
        self.last_score, self.last_name = best, best_name
        self.last_text_only = text_hit is not None        # 字对上了但没有标题：多半是聊天框，不算
        return False


class BuffIcon:
    """
    在右上角 BUFF 列找某个 BUFF 图示，并看它的倒数状态。
    - 位置会跟着 BUFF 多寡改变：每次都在整个右上角区域找，不记死位置。
    - 只比对图示上半部：剩余时间越少，图示下半部会被灰色遮罩盖住，上半部一直都看得到。
    - 支援画面缩放（多个尺寸比对，找到后记住尺寸）。
    - 倒数数字：剩 1 分钟以上是白字（分钟），剩不到 1 分钟变黄字（秒）。
      用『黄字出现的瞬间 = 剩 60 秒』来对时，用『黄字消失、图示还在 = 被续上』判断吃到新的花。
    """
    SCALES = (1.0, 0.92, 0.85, 1.08, 1.15, 0.8, 1.25)

    def __init__(self, path, threshold=0.7):
        self.ok = False
        self.threshold = threshold
        self.last_score = 0.0
        self.box = None
        self._scale = None
        img = cvio.imread(pick_file(path, "神圣祈祷图示.png", "buff_flower.png"), cv2.IMREAD_UNCHANGED)
        if img is None:
            return
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
        if img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
        self.full_h = img.shape[0]
        top = img[:max(8, int(img.shape[0] * 0.47))]
        self.tpl = top[:, :, :3].copy()
        self.mask = (top[:, :, 3] > 128).astype(np.uint8) * 255
        self.ok = True

    def _match(self, reg, sc):
        t = self.tpl if sc == 1.0 else cv2.resize(self.tpl, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        m = self.mask if sc == 1.0 else cv2.resize(self.mask, (t.shape[1], t.shape[0]),
                                                   interpolation=cv2.INTER_NEAREST)
        if reg.shape[0] < t.shape[0] or reg.shape[1] < t.shape[1]:
            return 0.0, None
        r = cv2.matchTemplate(reg, t, cv2.TM_CCOEFF_NORMED, mask=cv2.merge([m, m, m]))
        r[~np.isfinite(r)] = 0
        _, v, _, loc = cv2.minMaxLoc(r)
        return float(v), (loc[0], loc[1], t.shape[1], int(round(self.full_h * sc)))

    def seen(self, frame):
        if not self.ok or frame is None:
            return False
        h, w = frame.shape[:2]
        x0 = int(w * 0.45)
        reg = frame[:max(int(h * 0.22), 90), x0:]
        best, box, bsc = 0.0, None, None
        order = ([self._scale] if self._scale else []) + [s for s in self.SCALES if s != self._scale]
        for sc in order:
            v, b = self._match(reg, sc)
            if v > best:
                best, box, bsc = v, b, sc
            if best >= self.threshold + 0.1:
                break
        self.last_score = best
        if best >= self.threshold:
            self._scale = bsc
            self.box = (box[0] + x0, box[1], box[2], box[3])
            self._frame = frame
            return True
        self.box = None
        return False

    def seconds_phase(self, frame=None):
        """图示左下角有黄色倒数数字 → 剩不到 60 秒。要先 seen() 成功。"""
        frame = frame if frame is not None else getattr(self, "_frame", None)
        if self.box is None or frame is None:
            return False
        x, y, w, h = self.box
        c = frame[y + int(h * 0.5): y + h, x: x + int(w * 0.75)]
        if c.size == 0:
            return False
        hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
        n = int(((hsv[..., 0] >= 20) & (hsv[..., 0] <= 36) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)).sum())
        return n >= max(6, int(w * h * 0.006))


def teleport_skill():
    """技能清单里类型是『瞬移』的技能 → {"key", "dist"}；没有回传 None（#34）。"""
    for sk in SKILLS:
        if sk.get("key") and sk.get("type") == "teleport":
            return {"key": sk["key"], "dist": float(sk.get("rx") or 130)}
    return None


def is_big_key(key):
    """技能清单里『放完要等 1.2 秒以上』的大招（龙咆哮锁 2 秒多）：靠边时不要放。"""
    for sk in (SKILLS or []):
        if str(sk.get("key")) == str(key):
            try:
                return float(sk.get("wait") or 0) >= 1.2
            except (TypeError, ValueError):
                return False
    return False


def big_attack_health_ok(st,key):
    """When health monitoring is enabled, do not use long-lock skills on low/unknown health."""
    if not USE_HP_CHECK or not is_big_key(key):
        return True
    return bool(st is not None and getattr(st,"bars_valid",False)
                and float(getattr(st,"hp",0)) >= ATTACK_HP_MIN)

def close_key():
    """近身补刀用的键：副技能 → 主技能 → 技能清单里的单体技 → 清单第一个。"""
    if KEY_SKILL2 or KEY_ATTACK:
        return KEY_SKILL2 or KEY_ATTACK
    for want in ("single", None):
        for sk in SKILLS:
            if sk.get("key") and sk.get("type") != "teleport" and (want is None or sk.get("type") == want):
                return sk["key"]
    return None


_THROTTLE = {}


def log_throttled(key, msg, every=10.0):
    """同一类错误每 every 秒最多写一次日志（背景回圈出错时用，不洗版）。"""
    now = time.time()
    if now - _THROTTLE.get(key, 0.0) >= every:
        _THROTTLE[key] = now
        try:
            LOG_FN(f"{time.strftime('%H:%M:%S')} {msg}")
        except Exception:
            pass


def log_seen(cat, item, msg, every=300.0, gap=15.0):
    """B 日志瘦身：同一个东西（cat+item）every 秒内只记一次；同一类之间至少隔 gap 秒。"""
    now = time.time()
    k = f"{cat}|{item}"
    if now - _THROTTLE.get(k, 0.0) < every or now - _THROTTLE.get(cat, 0.0) < gap:
        return
    _THROTTLE[k] = _THROTTLE[cat] = now
    try:
        LOG_FN(f"{time.strftime('%H:%M:%S')} {msg}")
    except Exception:
        pass


def record_event(kind, detail="", map_id="", role=""):
    """把事件写进 事件记录.csv：时间, 角色, 地图, 事件, 内容。"""
    from 配置与维护.数据补写 import submit
    return submit(RECORD_FILE, [time.strftime("%Y-%m-%d %H:%M:%S"), role or PROFILE_NAME,
                                map_id, kind, detail], LOG_FN)


ALERT_FN = None             # callable(kind)：介面那边闪视窗、迷你栏变红（双机时游戏视窗不在这台）
_ALARM_WAV = None


def _alarm_wav():
    """内建警报声：两个音高交替、满音量 1.2 秒（比系统嘀嘀声大声、好认）。"""
    global _ALARM_WAV
    if _ALARM_WAV is None:
        _ALARM_WAV = _alarm_audio.build_alarm_wav()
    return _ALARM_WAV


from 界面组件.声音提示 import tone

def alert_beep(times=3, sound=None):
    """提示音（背景执行，不卡住主程式）：有自选 .wav 就播它，没有就播内建警报声；都不行才用系统嘀嘀声。"""
    def run():
        try:
            import winsound
        except Exception:
            return
        snd = ((ALERT_SOUND if sound is None else sound) or "").strip()
        for _ in range(max(1, times // 2)):
            try:
                if snd and os.path.exists(_layout.locate(snd)):
                    winsound.PlaySound(_layout.locate(snd), winsound.SND_FILENAME)
                else:
                    winsound.PlaySound(_alarm_wav() if snd == "原版警报" else tone(snd), winsound.SND_MEMORY)
            except Exception:
                try:
                    for _ in range(2):
                        winsound.Beep(1200, 250)
                        time.sleep(0.12)
                except Exception:
                    pass
            time.sleep(0.2)
    threading.Thread(target=run, daemon=True).start()


def announce62(event, times=2):
    import 界面组件.语音提醒 as voice_alert62
    if globals().get(voice_alert62.key(event),False):
        voice_alert62.play(event,alert_beep)
    elif event!="flower":
        alert_beep(times)


def boss_alert62(times):
    announce62("boss",times)


def alert_ui(kind):
    """通知介面：闪视觉系视窗、迷你状态栏变红。"""
    fn = ALERT_FN
    if fn is not None:
        try:
            fn(kind)
        except Exception:
            pass


def elevation_status(hwnd):
    """回传 (本程式是否系统管理员, 游戏是否以系统管理员执行)。查不到回传 None。
    游戏用系统管理员执行、本程式没有时，Windows 会挡掉送给游戏的按键（UIPI），角色就不会动。"""
    if sys.platform != "win32":
        return None, None
    try:
        from ctypes import wintypes
        sh = ctypes.windll.shell32
        me = bool(sh.IsUserAnAdmin())
        if not hwnd:
            return me, None
        u, k, a = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.advapi32
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        k.OpenProcess.restype = ctypes.c_void_p
        hp = k.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not hp:
            return me, True                                    # 连查都不给查，通常就是权限比较高
        tok = ctypes.c_void_p()
        game = None
        if a.OpenProcessToken(ctypes.c_void_p(hp), 0x0008, ctypes.byref(tok)):   # TOKEN_QUERY
            elev, ret = wintypes.DWORD(), wintypes.DWORD()
            if a.GetTokenInformation(tok, 20, ctypes.byref(elev), 4, ctypes.byref(ret)):  # TokenElevation
                game = bool(elev.value)
            k.CloseHandle(tok)
        k.CloseHandle(ctypes.c_void_p(hp))
        return me, game
    except Exception:
        return None, None


def remote_link(log=print):
    """有设定远端游戏机就回传连线，否则 None（照旧用本机）。"""
    if not REMOTE_HOST:
        return None
    from 连接与构建.远程连接 import get_link
    return get_link(REMOTE_HOST.strip(), REMOTE_PORT, REMOTE_TOKEN, log=log)


class _HybridMobDetector:
    """并行识别同一帧，保留 YOLO 的角色和掉落结果。"""
    def __init__(self, yolo, tpl, log=print):
        from concurrent.futures import ThreadPoolExecutor
        self._yolo, self._tpl, self._log = yolo, tpl, log
        self.tpl_ms = 0.0
        self._next_probe=0.0
        self._prior_hits=0
        self._quiet_probes=0
        self._last_probe=-1.0
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="本图怪物")
        self._warned = False

    def __getattr__(self, k):
        return getattr(self._yolo, k)

    def _match(self, frame, boxes, include_known):
        start=time.perf_counter()
        extra=self._tpl.detect(frame, boxes, include_known=include_known)
        ms=(time.perf_counter()-start)*1000
        self.tpl_ms=ms if self.tpl_ms<=0 else self.tpl_ms*.8+ms*.2
        return extra,ms

    def detect(self, frame, exclude_boxes=()):
        boxes=tuple(exclude_boxes)
        now=time.monotonic()
        probe=now>=self._next_probe
        self._cv_stats=(0,0,0,0,0)
        pending=None
        if probe or self._tpl.required:
            pending=self._worker.submit(self._match,frame,boxes,probe)
        self._model_ms85=self._wait_ms85=None
        model_start85=time.perf_counter()
        hits=list(self._yolo.detect(frame,boxes))
        self._model_ms85=round((time.perf_counter()-model_start85)*1000,3)
        if pending is None and len(hits)<self._prior_hits and (not hits or now-self._last_probe>=.10):
            probe=True
            pending=self._worker.submit(self._match,frame,boxes,True)
        self._prior_hits=len(hits)
        if pending is None:return hits
        try:
            wait_start85=time.perf_counter()
            extra,ms=pending.result()
            self._wait_ms85=round((time.perf_counter()-wait_start85)*1000,3)
            if probe:self._last_probe=now
        except Exception as exc:
            self._cv_stats=(1,0,0,0,1)
            if not self._warned:
                self._log(f"怪物模板异常，暂用 YOLO：{exc}")
                self._warned=True
            return hits
        self._warned=False
        before=len(hits)
        hits=merge_hits(hits,extra)
        if probe:
            useful=any(h.mob_id in self._tpl.probe_ids for h in hits[before:])
            self._quiet_probes=0 if useful or self._tpl.partial_count else self._quiet_probes+1
            interval=min(.15,max(.06,ms*.003))
            if self._quiet_probes>=6 and not self._tpl.pending_partial:interval=.45
            self._next_probe=now+interval
        self._cv_stats=(1,len(hits)-before if self._tpl.probe_ids else 0,self._tpl.partial_count,ms,0)
        return hits


def mob_additions(raw):
    import json
    try:
        obj=json.loads(raw or "{}")
    except (ValueError,TypeError):
        return {}
    if not isinstance(obj,dict):
        return {}
    return {k:sorted({str(v) for v in values if str(v).isdecimal()})
            for k,values in obj.items() if k.isdecimal() and isinstance(values,list)}

def map_monsters(md, raw):
    mobs=getattr(md,"mobs",None) or getattr(md,"raw",{}).get("mobs",[])
    ids={str(m["id"]) for m in mobs if str(m.get("id","")).isdecimal()}
    ids.update(boss60.SPECIAL.get(str(getattr(md,"id",None)),{}))
    return ids.union(mob_additions(raw).get(str(getattr(md,"id",None)),[]))

def mob_sources(ids, known, source):
    if source == 'cv':
        return set(), set(ids)
    return ids & known, set() if source == 'yolo' else ids-known


def _with_mob_templates(d, md, log=print):
    source = MOB_SOURCE
    if source == 'cv' and d is not None:
        d.mob_allow = set()  # 仅过滤怪物，仍运行人物和掉落推理
    if source == 'yolo' and d is None:
        log("⚠ 仅 YOLO 模式没有可用模型，未启用怪物识别")
        return None
    if md is None:
        if source == 'cv':log("⚠ 仅 OpenCV 模式缺少地图，未启用怪物识别")
        return d
    try:
        from 视觉识别.本地怪物 import LocalMobs
        ids=map_monsters(md,MOB_ADDITIONS)
        if not ids:
            if source == 'cv':log("⚠ 本图缺少刷怪记录，无法使用 OpenCV")
            return d
        known=set(map(str,getattr(d,"mob_id_class",{}) or {}))
        from 视觉识别.模型检测 import YoloDetector
        summons=getattr(d,"MOB_SUMMONS",YoloDetector.MOB_SUMMONS)
        for mid in tuple(ids):
            ids.update(map(str,summons.get(mid,())))
        covered,needed=mob_sources(ids,known,source)
        coverage85=dict(expected=len(ids),model=len(covered),templates=0,missing=sorted(ids-covered),mapped=bool(known))
        if d is not None and hasattr(d,"__dict__"):d._coverage85=coverage85
        if known and not (known & ids):
            d.mob_allow=set()
        probes=covered if source=="auto" and callable(getattr(d,"detect",None)) else set()
        if not needed and not probes:
            log(f"本图怪物 · YOLO 类别表覆盖 {len(covered)}/{len(ids)} 种，OpenCV 关闭")
            return d
        tpl=LocalMobs(needed|probes,log=log)
        tpl.probe_ids=probes & tpl.loaded
        tpl.required=bool(needed & tpl.loaded)
        if tpl.probe_ids:log(f"自动补充 · {len(tpl.probe_ids)} 种已训练怪物启用同帧补检")
        missing=needed-tpl.loaded
        coverage85.update(templates=len(tpl.loaded),missing=sorted(missing))
        if hasattr(tpl,"__dict__"):tpl._coverage85=coverage85
        if missing:
            log("⚠ 本图未覆盖怪物 ID："+"、".join(sorted(missing)))
        if not tpl.loaded:
            return d
        log(f"本图怪物 · YOLO {len(covered)} 种，OpenCV {len(tpl.loaded)} 种（"+"、".join(sorted(tpl.loaded))+"）")
        if d is None:
            return tpl
        combined85=_HybridMobDetector(d,tpl,log)
        if hasattr(combined85,"__dict__"):combined85._coverage85=coverage85
        return combined85
    except Exception as exc:
        log(f"⚠ 本图模板加载失败：{exc}")
        return d


import 界面组件.叠加显示 as overlay60
import 战斗与巡逻.巡逻控制 as patrol60
import 地图与寻路.移动分析 as motion60

def make_mob_detector(md, log=print, *, device=None):
    """依设定建立怪物侦测器（YOLO 模型）。没设定或载入失败回传 None。"""
    log("怪物识别 · "+{"cv":"仅 OpenCV","yolo":"仅 YOLO"}.get(MOB_SOURCE,"自动补充"))
    if not YOLO_MODEL:
        log("未设 YOLO，请使用名牌定位，YOLO 掉落识别不可用。")
        return _with_mob_templates(None,md,log)
    try:
        from 视觉识别.模型检测 import YoloDetector
        d = YoloDetector(YOLO_MODEL, conf=float(YOLO_CONF), threads=int(YOLO_THREADS), device=device or YOLO_DEVICE)
        if MOB_KEEP_CONF and float(MOB_KEEP_CONF) < float(YOLO_CONF):
            d.mob_keep_conf = float(MOB_KEEP_CONF)        # 已在追的怪：分数掉到这里也继续算（贴脸、被特效挡住）
        d.group_drops = bool(DROP_GROUP_SCORE)
        d.group_top1 = float(DROP_TOP1_MIN)
        log(f"🧠 YOLO 模型已载入（{d.backend}，{len(d.names)} 类，输入 {d.imgsz[1]}×{d.imgsz[0]}）")
        for attempt in d.directml_attempts:
            log(f"    DirectML {attempt}")
        if not d.on_gpu:
            providers = ", ".join(d.available_providers) or "无"
            log(f"    YOLO 运算诊断：设定={YOLO_DEVICE}；ONNX Runtime 可用后端={providers}")
            if d.initialization_error:
                log(f"    YOLO 初始化错误：{d.initialization_error}")
            elif YOLO_DEVICE != "cpu" and "DmlExecutionProvider" in d.available_providers:
                log("    DirectML 已列出，但当前模型会话使用 CPU；检查系统显卡驱动及 Direct3D 装置。")
        if not os.path.exists(os.path.join(os.path.dirname(YOLO_MODEL), "model_meta.json")):
            log("⚠ 模型旁边没有 model_meta.json：分不清哪些类别是怪、哪些是掉落物，可能会把掉落物当怪打、或不捡。"
                "请把训练资料夹里的 model_meta.json 跟 best.onnx 放在同一个资料夹。")
        if md is not None and DROP_MAP_ONLY:
            items, isrc = None, ""
            try:
                import 数据与分析.掉落表 as drop_table
                cd_ = str(globals().get("CLIENT_DIR") or "")
                if cd_ and not os.path.isabs(cd_):
                    cd_ = _layout.locate(os.path.join(os.getcwd(), cd_))
                items, isrc = drop_table.items_for_map(os.getcwd(), cd_ or None, md, log)
            except Exception:
                items = None
            n = d.set_map(md.id, items)
            src = isrc if items and getattr(d, "allowed_src", "") == "掉落表" else getattr(d, "allowed_src", "")
            log(f"    掉落物：本图会掉、模型也认得的有 {n} 种（依{src}），只认这些" if n else
                "    掉落物：找不到这张图的掉落资料，全部类别都认")
        if md is not None and hasattr(d, "set_map_mobs"):
            try:
                ok = d.set_map_mobs(sorted(map_monsters(md,MOB_ADDITIONS)))
                if ok and MOB_SOURCE != "cv":
                    log("    怪物：只认这张图的 " + "、".join(ok) + "（别的类别当成不是怪，例如宠物小白雪人）")
            except Exception:
                pass
        return _with_mob_templates(d, md, log)
    except Exception as e:
        log(f"⚠ YOLO 模型载入失败（{e}）。请检查名牌定位。")
    return _with_mob_templates(None,md,log)


class Keyboard:
    def __init__(self, dry_run=False, *, trace=None, stop_event=None):
        self._input_lock85 = threading.RLock()
        self._stop_event = stop_event
        self.dry = dry_run
        self.trace = trace
        self.down = set()
        if sys.platform == "win32":
            self.user32 = ctypes.windll.user32
            self._init_sendinput()

    def _init_sendinput(self):
        PUL = ctypes.POINTER(ctypes.c_ulong)

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                        ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]

        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("u", _U)]

        self._KEYBDINPUT, self._INPUT, self._U = KEYBDINPUT, INPUT, _U

    def _send(self, key, up, *, trace=True):
        action = f"{'松开' if up else '按下'} {key}"
        if not up and self._stop_event is not None and self._stop_event.is_set():
            return 0
        if self.dry or sys.platform != "win32":
            if trace and self.trace:
                self.trace(f"本机 {action} · 模拟")
            return 1 if self.dry else 0
        code, ext = SCANCODES[key]
        flags = 0x0008 | (0x0002 if up else 0) | (0x0001 if ext else 0)  # SCANCODE | KEYUP | EXTENDED
        ki = self._KEYBDINPUT(0, code, flags, 0, None)
        inp = self._INPUT(1, self._U(ki=ki))
        sent = self.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))
        if trace and self.trace:
            self.trace(f"本机 {action} · {'系统已接收' if sent else '发送失败'}")
        if not sent and self._stop_event is not None:
            self._stop_event.set()
        return sent

    def press(self, key):
        lock = getattr(self, "_input_lock85", None)
        if lock is None:
            import threading
            lock = vars(self).setdefault("_input_lock85", threading.RLock())
        with lock:
            if not key:
                return False
            if key not in self.down:
                if not self._send(key, False):
                    return False
                self.down.add(key)
            return True

    def release(self, key):
        lock = getattr(self, "_input_lock85", None)
        if lock is None:
            import threading
            lock = vars(self).setdefault("_input_lock85", threading.RLock())
        with lock:
            if not key:
                return False
            if key in self.down:
                if not self._send(key, True):
                    return False
                self.down.discard(key)
            return True

    def tap(self, key, hold=0.05):
        if not self.press(key):
            return False
        try:
            time.sleep(hold)
        finally:
            released = self.release(key)
        return released

    def force_up(self, key):
        lock = getattr(self, "_input_lock85", None)
        if lock is None:
            import threading
            lock = vars(self).setdefault("_input_lock85", threading.RLock())
        with lock:
            """不管记录，直接送一次放开（防卡键）。"""
            traced = key in self.down
            if not traced and getattr(self,"local_owner_only",False):
                return
            sent = self._send(key, True, trace=traced)
            if sent:
                self.down.discard(key)
            if not traced and sent == 0 and self.trace:
                self.trace(f"本机 保险松键失败 · {key}")

    def release_all(self):
        lock = getattr(self, "_input_lock85", None)
        if lock is None:
            import threading
            lock = vars(self).setdefault("_input_lock85", threading.RLock())
        with lock:
            for k in list(self.down):
                if not self.release(k) and k in self.down:
                    if not self.release(k) and self.trace:
                        self.trace(f"松键重试失败 {k}")
            if getattr(self, "local_owner_only", False):
                return
            # 保险：方向键和跳跃一定放开
            keys = ("left", "right", "up", "down", KEY_JUMP)
            for k in keys:
                sent = self._send(k, True, trace=False)
                if sent:
                    self.down.discard(k)
                if sent == 0 and self.trace:
                    self.trace(f"本机 全松键失败 · {k}")

    def hotkey(self, vk):
        return sys.platform == "win32" and bool(self.user32.GetAsyncKeyState(vk) & 0x8000)


# =================================================================
# 感知
# =================================================================
class State:
    def __init__(self):
        self.ok = False             # 小地图有没有读到
        self.x = self.y = None      # 世界座标（x = 黄点，y = 脚底）
        self.platform = None        # Platform 物件或 None
        self.on_ladder = False
        self.ladder = None          # 在哪条梯子上（Ladder 物件）
        self.scroll = None          # 小地图卷轴偏移 (ox, oy, 分数)；没卷轴是 None
        self.hp = self.mp = 1.0
        self.box = None             # 小地图内框 (x, y, w, h)，画面座标
        self.dot = None             # 黄点（相对小地图内框）
        self.grab = ""              # 这一帧用的撷取方式

    @property
    def pid(self):
        return self.platform.id if self.platform else None

    def __repr__(self):
        where = f"P{self.pid}" if self.platform else ("梯子" if self.on_ladder else "空中")
        hp = f" HP{self.hp:.0%} MP{self.mp:.0%}" if USE_HP_CHECK else ""
        return f"({self.x},{self.y}) {where}{hp}"


def perception_rate(policy, mode, state=None, urgent=False, slow=False):
    return _observation_rules.perception_rate(policy, mode, state, urgent, slow)


def same_observation85(per,st,captured):
    """Require a shared frame, map and capture session. Untagged legacy sources still work."""
    return _observation_rules.same_observation85(per, st, captured)


class Perception:
    def target_fps(self, state=None):
        urgent = getattr(self,"in_transfer",False) or time.monotonic()<getattr(self,"fast_until",0)
        return perception_rate(FPS_POLICY,MODE,state,urgent,getattr(self,"slow",False))

    def __init__(self, md: MapData, title: str):
        self.md = md
        link = remote_link(LOG_FN or print)
        if link is not None:
            from 连接与构建.远程连接 import RemoteGrabber
            self.grabber = RemoteGrabber(link, title, CAPTURE_METHOD)
        else:
            self.grabber = Grabber(title, CAPTURE_METHOD)
        self.box = None
        self.frame = None
        self._hp_hist, self._mp_hist = [], []

    @staticmethod
    def _smooth(hist, v):
        """HP/MP 滤波：取最近 3 次的中位数。
        实测偶尔会读到 0%（血条被特效/数字挡住一瞬间），单次异常值会被中位数滤掉。"""
        hist.append(v)
        del hist[:-3]
        return sorted(hist)[len(hist) // 2]

    @staticmethod
    def _bar_ratio(frame, x_range, color):
        y = frame.shape[0] - BAR_Y_FROM_BOTTOM
        if not (1 <= y < frame.shape[0]-1 and 0 <= x_range[0] < x_range[1] <= frame.shape[1]):
            return None
        row = frame[y-1:y+2,x_range[0]:x_range[1]]
        b, g, r = row[:,:,0],row[:,:,1],row[:,:,2]
        if color == "red":
            filled = (r > 150) & (g < 90) & (b < 90)
        else:
            filled = (b > 150) & (r < 110)
        # 从左往右，最后一个「有颜色」的位置 = 剩余比例
        idx = np.flatnonzero(filled.sum(axis=0)>=2)
        if color == "red" and not idx.size and y >= 4:
            # 变暗时仅接受从左端开始的连续暗红色，避免右侧杂色高估 HP。
            stripe = frame[y-4:y+3, x_range[0]:x_range[1], :3].astype(np.int16)
            blue, green, red = np.moveaxis(stripe, 2, 0)
            other = np.maximum(blue, green)
            dark = (red >= 45) & (red <= 150) & (red - other > 30) & (2*red >= 3*other)
            cols = dark.sum(axis=0) >= 4
            starts = np.flatnonzero(cols[:3])
            if starts.size:
                start = starts[0]
                gaps = np.flatnonzero(~cols[start:])
                end = start + gaps[0] if gaps.size else len(cols)
                if end - start >= 2:
                    return end / len(cols)
        return 0.0 if len(idx) == 0 else (idx[-1] + 1) / filled.shape[1]

    # ---------------- 背景感知 ----------------
    def start_async(self, fps=None):
        gate = vars(self).setdefault('_capture_gate85', threading.Lock())
        with gate:
            if getattr(self, "_athread", None) is not None or vars(self).get('_stopping85'):
                return
            _observations85.initialize(self)
            self._fps = float(fps) if fps else 0.0
            self._athread = threading.Thread(target=self._async_loop, daemon=True)
            try:
                self._athread.start()
            except BaseException:
                self._astop = True
                if not self._athread.is_alive():
                    self._athread = None
                raise

    def stop_async(self):
        import 配置与维护.运行状态 as runtime80
        gate = vars(self).setdefault('_capture_gate85', threading.Lock())
        with gate:
            if vars(self).get('_stopping85'):
                return
            self._stopping85 = True
            thread = getattr(self, "_athread", None)
        try:
            _observations85.stop(self)
            close = getattr(self.grabber, "close", None)
            if close is not None:
                close()
            if runtime80.retire(thread):
                with gate:
                    if getattr(self, "_athread", None) is thread:
                        self._athread = None
        finally:
            with gate:
                self._stopping85 = False

    def _async_loop(self):
        with _FrameClock() as clock:
            self._capture_frames(clock)

    def _capture_frames(self,clock):
        while not self._astop and not STOP_EVENT.is_set():
            if getattr(self,'_recovery85',None) is not None:
                _watch85.note(self,'capture')
            t0 = time.monotonic()
            s = None
            try:
                self._early_mm=None
                if getattr(self.grabber,'pipeline',None) is not None:
                    fast=getattr(self,'precision_active',False) and not getattr(self,'slow',False)
                    self.grabber.pipeline=not getattr(self,'slow',False)
                    self.grabber.mini=self.box if fast else None
                    self.grabber.early=self._mini_first if fast else None
                origin = _observations85.source(self)
                _grab_start = perf62.clock()
                frame = self.grabber.grab()
                grab_ms85 = (perf62.clock()-_grab_start)*1000
                if self._astop or STOP_EVENT.is_set():
                    return
                captured_at = getattr(self.grabber,'frame_time',None) or time.monotonic()
                t1 = time.monotonic()
                tag46e=perf62.capture(frame,captured_at,getattr(self,'source_epoch85',0),grab_ms85)
                with perf62.span('定位计算',perf62.token(frame)):
                    s, box = self._compute(frame)
                t2 = time.monotonic()
                perf62.metrics.add("采集含传输",(t1-t0)*1000)
                perf62.metrics.add("小地图",(t2-t1)*1000)
                self.timing_update((t1 - t0) * 1000, (t2 - t1) * 1000)
                _position46e(self,tag46e,captured_at,s)
                newer = _observations85.commit(self, frame, s, box, captured_at, origin, STOP_EVENT)
                if newer and not self._astop and not STOP_EVENT.is_set() and origin == _observations85.source(self):
                    self._publish(frame, s)
            except Exception as e:
                log_throttled("percept", f"⚠ 背景感知出错：{e!r}")
                time.sleep(0.05)
            fps = 4.0 if getattr(self,"slow",False) else (self._fps or self.target_fps(s))
            if getattr(self,"timing",None):
                self.timing["target_fps"]=fps
                # 暂停／测谎／出图时不用看那么快
            dt = 1.0 / max(1.0, fps) - (time.monotonic() - t0)
            if dt > 0:
                clock.sleep(dt)

    def timing_update(self, grab_ms, comp_ms):
        """耗时统计（平滑平均）：截图、小地图计算、实际每秒几张。"""
        a = 0.1
        now = time.time()
        tm = getattr(self, "timing", None)
        if tm is None:
            self.timing = {"grab": grab_ms, "minimap": comp_ms, "fps": 0.0, "_t": now}
            return
        tm["grab"] = tm["grab"] * (1 - a) + grab_ms * a
        tm["minimap"] = tm["minimap"] * (1 - a) + comp_ms * a
        dt = now - tm["_t"]
        if dt > 0:
            tm["frame_interval"] = tm.get("frame_interval",dt)*(1-a)+dt*a
            tm["fps"] = 1.0/tm["frame_interval"]
        tm["_t"] = now

    def wait_frame(self,seq):
        _observations85.wait_frame(self, seq)

    def snapshot(self):
        """(序号, 画面, 状态, 小地图框, 抓图时间)；背景感知没开时回传 None。"""
        return _observations85.snapshot(self)

    def read(self) -> State:
        if getattr(self, "_athread", None) is not None:
            # 等一张比上次新的（最多 0.25 秒），避免同一张画面被重复当成『新状态』
            t0 = time.monotonic()
            while True:
                if getattr(self, "_astop", False) or STOP_EVENT.is_set():
                    self.frame = None
                    return State()
                snap = self.snapshot()
                if snap is not None and snap[0] != self._seen:
                    break
                if time.monotonic() - t0 > max(.25, 1.5/max(1,self._fps or self.target_fps())) or STOP_EVENT.is_set():
                    break
                self.wait_frame(self._seen)
            if snap is None or snap[0] == self._seen:
                self.frame = None
                log_throttled("stale_frame","⚠ 未收到新帧，跳过旧画面")
                return State()
            perf62.metrics.add('执行等帧',(time.monotonic()-t0)*1000)
            self._seen, self.frame, s, self.last_box, self.frame_captured_at = snap
            if s.ok:
                self.last_state = s
            return s
        # 同步模式（介面预览、测试）：照旧，但限制每秒张数
        last = getattr(self, "_last_sync", 0.0)
        rate=self.target_fps(getattr(self,"last_state",None)) if getattr(self,"gameplay",False) else 30
        if getattr(self,"timing",None):self.timing["target_fps"]=rate
        wait = 1.0 / max(1.0, rate) - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        self._last_sync = t0 = time.time()
        grab_start85 = perf62.clock()
        frame = self.grabber.grab()
        self.frame_captured_at = getattr(self.grabber,"frame_time",None) or time.monotonic()
        t1 = time.time()
        tag85 = perf62.capture(frame,self.frame_captured_at,getattr(self,'source_epoch85',0),(perf62.clock()-grab_start85)*1000)
        with perf62.span('定位计算',tag85):
            s, box = self._compute(frame)
        self.timing_update((t1 - t0) * 1000, (time.time() - t1) * 1000)
        _position46e(self,tag85,self.frame_captured_at,s)
        s.map_id85,s.position_time85=getattr(getattr(self,"md",None),"id",None),self.frame_captured_at
        s.source_epoch85=getattr(self,"source_epoch85",None)
        self.frame, self.last_box = frame, box
        if s.ok:
            self.last_state = s
        self._publish(frame, s)
        return s

    def _mini_first(self,box,data):
        self._early_mm=None
        if box is None:return
        x,y,w,h=box
        if not self.box or tuple(box)!=tuple(self.box) or len(data)!=w*h*3:return
        crop=np.frombuffer(data,dtype=np.uint8).reshape(h,w,3)
        bg=getattr(self.md,'canvas',None)
        prev=None if self.md.is_scrolled(w,h) else getattr(self,'_last_dot',None)
        mm=minimap_process(crop,(0,0,w,h),bg if getattr(bg,'ndim',0)==3 else None,prev)
        if mm.get('dot') is not None:
            mm['box']=tuple(box)
            self._early_mm=(mm,crop)

    def _compute(self, frame):
        """一张画面 → (State, 小地图框)。只会被一条执行绪呼叫（背景感知或同步 read）。"""
        s = State()
        self._support46e=("未定位",None,None)
        s.grab = self.grabber.used
        if frame is None:
            self._grounded = self._ground_candidate = None
            return s, None
        cv_ = getattr(self.md, "canvas", None)
        previous = getattr(self, "_last_dot", None) if self.box else None
        if self.box and self.md.is_scrolled(self.box[2], self.box[3]):
            previous = None  # 滚动图的视口坐标无需作为上次世界位置
        ready=getattr(self,'_early_mm',None)
        self._early_mm=None
        if ready:
            mm,crop=ready
            x,y,w,h=mm['box']
            if frame[y:y+h,x:x+w].shape==crop.shape:
                frame[y:y+h,x:x+w]=crop
            else:ready=None
        if not ready:
            mm = minimap_process(frame, self.box, cv_ if cv_ is not None and cv_.ndim == 3 else None, previous)
        self._last_dot = mm["dot"]
        self.box = mm["box"] if mm["dot"] else None
        if USE_HP_CHECK:
            hp = self._bar_ratio(frame, HP_BAR_X, "red")
            mp = self._bar_ratio(frame, MP_BAR_X, "blue")
            now_bar = time.monotonic()
            if now_bar-getattr(self,"_bar_time",-100)>1:
                self._hp_hist.clear()
                self._mp_hist.clear()
            s.bars_valid = hp is not None and mp is not None
            if s.bars_valid:
                self._bar_time = now_bar
                s.hp = self._smooth(self._hp_hist,hp)
                s.mp = self._smooth(self._mp_hist,mp)
            else:
                log_throttled("bar_invalid","⚠ 血蓝采样越界，跳过本帧喝药",every=30)
        s.box, s.dot = mm["box"], mm["dot"]
        if mm["dot"] is None:
            self._grounded = self._ground_candidate = None
            return s, mm["box"]
        bx, by, vw, vh = mm["box"]
        ox = oy = 0
        if self.md.is_scrolled(vw, vh):
            # 大地图：小地图只显示一部分，先算出看到的这块在完整小地图的位置
            ox, oy, sc = self.md.scroll_offset(frame[by:by + vh, bx:bx + vw], mm["dot"])
            s.scroll = (ox, oy, sc)
            s.scroll_source = self.md.scroll_source
            s.scroll_trusted = self.md.scroll_trusted
            if not s.scroll_trusted:
                self._grounded = self._ground_candidate = None
                log_throttled("scroll_untrusted", f"小地图滚动偏移未确认（{s.scroll_source}，分数 {sc:.2f}）", every=4.0)
                return s, mm["box"]
            wx, wy = self.md.norm_to_world(mm["norm"][0], mm["norm"][1], vw, vh, ox, oy)
        else:
            pad = self.md.padded_canvas_origin(frame[by:by+vh, bx:bx+vw])
            if pad is not None:
                px, py = pad
                dot_x, dot_y = mm["dot"]
                if px <= dot_x < px + self.md.canvas_w and py <= dot_y < py + self.md.canvas_h:
                    bx, by = bx + px, by + py
                    vw, vh = self.md.canvas_w, self.md.canvas_h
                    mm["norm"] = ((dot_x - px) / vw, (dot_y - py) / vh)
            wx, wy = self.md.norm_to_world(mm["norm"][0], mm["norm"][1], vw, vh)
        if time.monotonic() >= getattr(self, "_map_texture_due", 0):
            self._map_texture_due = time.monotonic() + 0.6
            self._map_texture_score = self.md.minimap_texture_score(frame[by:by+vh, bx:bx+vw], (ox, oy))
        s.map_texture_score = getattr(self, "_map_texture_score", None)
        s.ok, s.x, s.y = True, wx, wy + DOT_ABOVE_FEET
        self._anchor46e=(wx,wy,DOT_ABOVE_FEET)
        self._classify_support(s)
        return s, mm["box"]

    def _classify_support(self, s):
        """保留小地图原始位置，只对略低于台面的读数补判站立。"""
        tolerance = 24
        step = self.md.world_h / self.md.canvas_h
        max_below = tolerance + min(step, tolerance)
        s.platform = self.md.find_platform(s.x, s.y, max_above=tolerance, max_below=tolerance)
        if s.platform is not None:
            self._support46e=('首次支撑',getattr(s.platform,'id',None),getattr(None,'id',None))
            self._grounded, self._ground_candidate = s.platform, None
            return

        self._support46e=('未匹配',getattr(None,'id',None),getattr(None,'id',None))
        s.ladder = self.md.find_ladder(s.x, s.y, tol_x=LADDER_TOL_X)
        s.on_ladder = s.ladder is not None
        grounded = getattr(self, "_grounded", None)
        self._grounded = None
        if s.on_ladder:
            self._support46e=("梯上",None,None)
            self._ground_candidate = None
            return

        # 只在平台实际横向范围内补判，越过边缘或明显升降就按空中处理。
        candidate = self.md.find_platform(s.x, s.y, max_above=0, max_below=max_below)
        if candidate is None or not candidate.x_min <= s.x <= candidate.x_max:
            self._ground_candidate = None
            return
        self._support46e=('候选等待',None,getattr(candidate,'id',None))
        if candidate is grounded:
            self._support46e=('沿用支撑',None,getattr(candidate,'id',None))
            s.platform = self._grounded = candidate
            self._ground_candidate = None
            return

        # 启动时还没有已确认的平台，先验证短时间内坐标稳定。
        now = time.monotonic()
        previous = getattr(self, "_ground_candidate", None)
        if (previous is None or previous[0] is not candidate
                or abs(s.x - previous[1]) > self.md.world_w / self.md.canvas_w
                or abs(s.y - previous[2]) > step / 2):
            self._support46e=('候选建立',getattr(None,'id',None),getattr(candidate,'id',None))
            self._ground_candidate = (candidate, s.x, s.y, now)
        elif now - previous[3] >= 0.25:
            self._support46e=('稳定补判',None,getattr(candidate,'id',None))
            s.platform = self._grounded = candidate
            self._ground_candidate = None

    @staticmethod
    def _publish(frame, s):
        if ON_FRAME is not None:
            try:
                ON_FRAME(frame, s)
            except Exception:
                pass


def patrol_target_pid():
    if MODE == "platform" and PATROL_STYLE != "full" and PLAT_ONLY_MOBS:
        return PLAT_PLATFORM
    return None


def patrol_feet_match(md, pid, x, y):
    if pid is None:
        return True
    if md is None or x is None or y is None:
        return False
    # 人物定位有水平容差，怪物不能借此跨过平台间的空隙。
    floor = md.find_platform(x, y, max_above=32, max_below=24)
    if floor is None:
        return False
    if floor.x_min <= x <= floor.x_max:
        return floor.id == pid
    exact = [pl for pl in md.platforms if pl.x_min <= x <= pl.x_max
             and -24 <= pl.surface_y_at(x)-y <= 32]
    return bool(exact) and min(exact,key=lambda pl:abs(pl.surface_y_at(x)-y)).id == pid


def project_mobs(md, st, p, hits):
    """
    把画面上的怪投影到地图座标。
    游戏画面 1px = 地图 1px，所以：地图座标 = 画面座标 - 角色画面座标 + 角色地图座标
    回传 [(地图x, 地图y, 平台id 或 None, 怪物id), ...]
    """
    if st is None or not st.ok or not p.get("found"):
        return []
    ox, oy = st.x - p["feet"][0], st.y - p["feet"][1]
    out = []
    for h in hits:
        fx, fy = h.feet
        wx, wy = int(fx + ox), int(fy + oy)
        plat = md.find_platform(wx, wy, max_above=45, max_below=45)
        out.append((wx, wy, plat.id if plat else None, h.mob_id))
    return out


PLAYER_YOLO_MIN = 0.5       # YOLO 认主角色的分数至少多少才拿来定位（YOLO 模式时优先用 YOLO）


LAST_DIR_KEY = [None, 0.0]  # 最后按的左右键和时间（#53）
BOX_CORR_FILE = "人物框校正.json"
_box_corr = None


def lag_now():
    """当前按键到画面响应的延迟中位数（秒），未测得回传 0。"""
    v = MEASURED_LAG
    if not v or v <= 0:
        return 0.0
    return min(float(v), LAG_COMP_MAX)


def input_delay_label(remote_host):
    return '双机按键到画面的延迟' if remote_host else '本机按键到画面的延迟'


def box_corr():
    """#46：面朝左 / 右时 YOLO 框中心要加多少才是身体中心（用名牌中心学出来，存档）。"""
    global _box_corr
    if _box_corr is None:
        try:
            with open(_layout.locate(BOX_CORR_FILE), encoding="utf-8") as f:
                _box_corr = {k: float(v) for k, v in json.load(f).items() if k in ("left", "right", "n_left", "n_right")}
        except Exception:
            _box_corr = {}
    return _box_corr


def learn_box_corr(facing, tag_cx, box_cx):
    """名牌中心（不受武器影响）跟 YOLO 框中心的差：每个面朝方向各自慢慢学（指数平均），学到 20 次以上才拿来用。"""
    if facing not in ("left", "right"):
        return
    d = tag_cx - box_cx
    if abs(d) > 40:
        return
    c = box_corr()
    n = c.get("n_" + facing, 0) + 1
    c["n_" + facing] = n
    c[facing] = round(d if n == 1 else 0.92 * c.get(facing, d) + 0.08 * d, 2)
    if n % 25 == 0:
        try:
            with open(_layout.locate(BOX_CORR_FILE), "w", encoding="utf-8") as f:
                json.dump(c, f, ensure_ascii=False, indent=1)
        except Exception:
            pass


class FacingFuser:
    """#53 面朝方向：①刚按的方向键（0.25 秒内，人一定朝那边）②YOLO 姿势（左 / 右类别）③名牌 / 身体模板判断；
    两种以上一致马上换；只有一种说要换，要连续 3 帧才换（防技能光效、被撞飞时一帧误判来回跳）。"""

    def __init__(self):
        self.cur, self.pend, self.n = None, None, 0

    def update(self, yolo_face=None, tpl_face=None):
        now = time.time()
        k, kt = LAST_DIR_KEY
        votes = []
        if k and now - kt < 0.25:
            votes += [k, k]                     # 刚按的方向键算两票
        for v in (yolo_face, tpl_face):
            if v in ("left", "right"):
                votes.append(v)
        if not votes:
            return self.cur
        top = max(("left", "right"), key=votes.count)
        if votes.count(top) <= len(votes) - votes.count(top):
            return self.cur                     # 平手：保留原来的
        if self.cur is None or top == self.cur or votes.count(top) >= 2:
            self.cur, self.pend, self.n = top, None, 0
            return top
        self.n = self.n + 1 if self.pend == top else 1
        self.pend = top
        if self.n >= 3:
            self.cur, self.pend, self.n = top, None, 0
        return self.cur


FACING = FacingFuser()


def yolo_player_view(det, max_age=0.5):
    """YOLO 最近看到的主角色 → 跟名牌定位器一样格式的 dict；太旧、分数太低或没看到回传 None。"""
    yp = getattr(det, "last_player", None) if det is not None else None
    if yp is None or time.time() - getattr(det, "last_t", 0.0) > max_age or yp[4] < PLAYER_YOLO_MIN:
        return None
    x, y, w, h, sc, face = yp
    f = face if face in ("left", "right") else None
    cx = x + w // 2
    if BOX_FACE_CORR and f:
        c = box_corr()
        if c.get("n_" + f, 0) >= 20:
            cx = int(round(cx + c.get(f, 0.0)))
    return {"found": True, "source": "YOLO", "score": sc, "bbox": (x, y, w, h), "box_cx": x + w // 2,
            "center": (cx, y + h // 2), "feet": (cx, y + h),
            "facing": f, "tag_box": None,
            "climbing": face == "climb"}


def choose_player(det, loc, frame):
    """只把同一张画面上的角色框作为新观察；遮挡时交给既有的短期预测。"""
    if frame is None:
        return {"found":False,"score":0.0}
    if not (MOB_BACKEND == "yolo" and PLAYER_BY_YOLO):
        p=loc.detect(frame) if loc is not None else None
        p=astra_frames.direct_pose(p,frame)
        if p is None:return {"found":False,"score":0.0}
        if FACING_FUSE:
            p=dict(p)
            p["facing"]=FACING.update(tpl_face=p.get("facing")) or p.get("facing")
        return p
    now=time.time()
    yv=yolo_player_view(det) if getattr(det,"last_player_frame",None) is frame else None
    cache=getattr(loc,"_cp_cache",None) if loc is not None else None
    tp=astra_frames.verify_cached_template(cache,frame,now,loc) if loc is not None else None
    result,conflict=astra_frames.compare_anchors(yv,tp,frame)
    if loc is not None and not getattr(loc,"_cp_busy",False):
        interval=3.0 if yv is not None else (.12 if MODE=="platform" else .26)
        if not cache or not 0<=now-cache[0]<=interval:
            loc._cp_busy=True
            def sample(fr=frame,stamp=now):
                try:
                    loc._cp_cache=(stamp,fr,loc.detect(fr))
                except Exception:
                    pass
                finally:
                    loc._cp_busy=False
            try:
                threading.Thread(target=sample,daemon=True).start()
            except Exception:
                loc._cp_busy=False
    if conflict:
        return {"found":False,"score":0.0,"reason":"同帧人物与名牌位置冲突"}
    if result is None:
        return {"found":False,"score":0.0}
    if (result is yv and tp and tp.get("source")!="cv_bridge" and tp.get("tag_box")
            and yv.get("facing") and not yv.get("climbing")):
        tx,ty,tw,th=tp["tag_box"]
        anchor=tx+tw/2
        if abs(anchor-yv["box_cx"])<=36:
            learn_box_corr(yv["facing"],anchor,yv["box_cx"])
    if FACING_FUSE:
        result=dict(result)
        result["facing"]=FACING.update(yolo_face=result.get("facing") if result.get("source")=="YOLO" else None,
                                     tpl_face=tp.get("facing") if tp else result.get("facing") if result.get("source")!="YOLO" else None) or result.get("facing")
    return result


def make_locator():
    """依目前设定建立人物三重定位器（名牌 → 身体 → 朝向）。"""
    return PlayerLocator(NAMETAG_PATH, BODY_PATH or None, BODY_TAG_OFFSET,
                         FEATURE_LEFT_PATH or None, FEATURE_RIGHT_PATH or None, BODY_FACING,TAG_DX,TAG_DY)


class LadderFinder:
    """在主画面找梯子，和名牌比对 → 角色与梯子的水平差距（萤幕 1px = 世界 1px）。"""

    def __init__(self, path=None, locator=None, map_id=None):
        path = path or LADDER_TEMPLATE
        # 这张地图每条梯子自己的模板（地图包下载时从地图渲染图切出来的）
        self.map_tpls = {}
        if map_id is not None:
            try:
                from 视觉识别.梯子模板 import load_templates
                self.map_tpls = load_templates(map_id)
            except Exception:
                self.map_tpls = {}
        t = cvio.imread(pick_file(path, "通用梯子.png", "ladder.png"))
        if t is None:
            raise FileNotFoundError(f"读不到梯子模板：{path}")
        self.tpl = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)
        # 只比对梯子本身（亮灰色的直杆和横杆），横杆之间的墙壁背景不算
        # → 不同楼层背景颜色不同也找得到
        self.mask = ((self.tpl >= 120) * 255).astype(np.uint8)
        if self.mask.mean() < 20:                # 模板太暗（不同地图的梯子），就不用遮罩
            self.mask = None
        self.player = locator or make_locator()
        if not self.player.ready:
            raise FileNotFoundError("没有名牌或身体模板")
        self.reason = ""

    def offset(self, frame, expected_dx=None, search_px=80, ladder_id=None, region=None):
        """
        先用这条梯子自己的模板找，找不到再用通用的梯子模板。
        region="above"：只看头顶上方那一段（角色身体挡不到）；"below"：只看脚下；None：上下都看。
        有指定 region 但找不到时，会再用上下都看的方式找一次。
        """
        if region:
            self._region = region
            r = self._offset_any(frame, expected_dx, search_px, ladder_id)
            self._region = None
            if r is not None:
                return r
        return self._offset_any(frame, expected_dx, search_px, ladder_id)

    def _offset_any(self, frame, expected_dx=None, search_px=80, ladder_id=None):
        if ladder_id is not None and ladder_id in self.map_tpls:
            r = self._offset(frame, expected_dx, search_px, self.map_tpls[ladder_id], None, 0.5)
            if r is not None:
                return r
            why = self.reason
            r = self._offset(frame, expected_dx, search_px, self.tpl, self.mask, 0.55)
            if r is None:
                self.reason = f"本图模板：{why}；通用模板：{self.reason}"
            return r
        return self._offset(frame, expected_dx, search_px, self.tpl, self.mask, 0.55)

    def _offset(self, frame, expected_dx, search_px, tpl, mask, th):
        """
        回传 梯子中心x - 角色中心x（萤幕 1px = 世界 1px）；找不到回传 None。
        expected_dx：用小地图预估的距离（地图资料里梯子的世界 x - 角色世界 x）。
                     有给就只在预估位置左右 search_px 内找，避免把传送门光柱之类的东西认成梯子。
        """
        if frame is None:
            self.reason = "缺少最新画面"
            return None
        p = None
        matched=getattr(self,"same_frame_player",None)
        fn=getattr(self,"player_fn",None)
        try:
            if matched is not None:
                p=matched(frame)
            elif fn is not None:
                p=fn()  # 独立离线工具可显式提供同帧角色
        except Exception:
            p=None
        p=astra_frames.direct_pose(p,frame)
        if p is None:
            p=astra_frames.direct_pose(self.player.detect(frame),frame)
        if p is None:
            self.reason="此画面未确认角色；不把旧框用于对梯"
            return None
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        H, W = g.shape
        px = p["center"][0]
        ty = p["tag_box"][1] if p.get("tag_box") else p["feet"][1] + 6
        # 上下都找：在平台上时梯子在头上，在顶层时梯子在脚下
        y0, y1 = max(0, ty - 260), min(H, ty + 260)
        reg = getattr(self, "_region", None)
        fy = p["feet"][1]
        if reg == "above":                       # 脚底往上 30~420：头顶上方，不会被身体挡住；
            # 看高一点：梯子下段常被站在梯子上 / 旁边的其他玩家、宠物挡住（第3军营 P1 实测），上段比较干净
            y0, y1 = max(0, fy - 420), max(0, fy - 30)
        elif reg == "below":
            y0, y1 = min(H, fy + 5), min(H, fy + 200)
        tw = tpl.shape[1]
        if expected_dx is not None:
            x0 = max(0, int(px + expected_dx - search_px - tw // 2))
            x1 = min(W, int(px + expected_dx + search_px + tw // 2))
        else:
            x0, x1 = 0, W
        roi = g[y0:y1, x0:x1]
        if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tw:
            self.reason = "梯子不在画面上（预估位置超出画面）"
            return None
        # TM_CCOEFF_NORMED 会先扣掉平均亮度，传送门那种一大片亮光不会得高分
        r = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
        r = np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0)
        col = r.max(axis=0)
        x = int(col.argmax())
        if col[x] < th:
            self.reason = f"梯子比对分数太低（{col[x]:.2f} < {th}）"
            return None
        self.reason = ""
        self.last_score = float(col[x])
        return (x0 + x + tw // 2) - px


# =================================================================
# 规划：纯函式，方便不开游戏也能测试
# =================================================================
def platform_below(md, plat, x):
    """在 x 处，plat 正下方第一个平台（下跳会落在哪）。"""
    y0 = plat.surface_y_at(x)
    cands = [p for p in md.platforms if p is not plat and p.x_min <= x <= p.x_max and p.surface_y_at(x) > y0 + 5]
    return min(cands, key=lambda p: p.surface_y_at(x)) if cands else None


def plan_step(md, st: State, target_id: int):
    """
    回传下一个动作 (名称, 参数)：
      ("done",)                    已到达
      ("down_jump", x)             走到 x 再下跳
      ("to_ladder", side_x, dir)   走到平台边缘 side_x，往 dir 跳上梯子
      ("walk_grab", x, "up"/"down")走到梯子正下方/正上方，按上/下抓梯子
      ("climb", target_y, exit_dir)在梯子上爬到 target_y 再往 exit_dir 跳下梯子
      ("jump_across", edge_x, dir) 同一层左右平台：助跑到 edge_x 起跳，直接跳过去
      ("wait",)                    在空中，等落地
    """
    target = next(p for p in md.platforms if p.id == target_id)
    ladder = md.ladders[0]

    if st.on_ladder:
        exit_dir = "right" if target.center_x > ladder.x else "left"
        if target.x_min <= ladder.x <= target.x_max:
            exit_dir = None                      # P1 / P8：梯子直接通到，爬到底/顶就好
        return ("climb", target.y, exit_dir)

    cur = st.platform
    if cur is None:
        return ("wait",)
    if cur.id == target_id:
        return ("done",)

    # (1) 目标在正下方：下跳
    lo, hi = max(cur.x_min, target.x_min) + 20, min(cur.x_max, target.x_max) - 20
    if target.y > cur.y and lo < hi:
        x = int(min(max(st.x, lo), hi))
        if platform_below(md, cur, x) is target:
            return ("down_jump", x)
    # (1b) 目标在下方但隔了一层：先下跳到中间那层
    if target.y > cur.y and lo < hi:
        mid = platform_below(md, cur, (lo + hi) // 2)
        if mid is not None and mid.y < target.y:
            return ("down_jump", (lo + hi) // 2)

    # (2) 同一层、左右两边：助跑直接跳过去
    gap = max(target.x_min - cur.x_max, cur.x_min - target.x_max)
    # 12/01：两个平台中间就是梯子/绳子（第3军营 P6↔P7）：auto 一律先上梯子再跳过去，不直接飞过空隙
    # （空隙 104px、算的助跑跳 107px，太勉强，实测常掉到下一层）
    rope_between = min(cur.x_max, target.x_max) < ladder.x < max(cur.x_min, target.x_min)
    can_jump = CROSS_MODE == "jump" or (CROSS_MODE == "auto" and not rope_between
                                        and gap <= physics()["reach"] * 0.8)
    if can_jump and abs(target.y - cur.y) <= 8 and gap > 0:
        if cur.x_max < target.x_min:
            return ("jump_across", cur.x_max - CROSS_TAKEOFF, "right")
        return ("jump_across", cur.x_min + CROSS_TAKEOFF, "left")

    # (3) 其他情况都要经过梯子
    if cur.x_min <= ladder.x <= cur.x_max:      # 梯子在平台范围内（P1、P8）
        return ("walk_grab", ladder.x, "up" if target.y < cur.y else "down")
    m = int(edge_margin())
    if cur.x_max < ladder.x:                    # 左排平台 → 从右边缘往右跳
        return ("to_ladder", cur.x_max - m, "right")
    return ("to_ladder", cur.x_min + m, "left")  # 右排 → 从左边缘往左跳


# =================================================================
# 执行：按键 + 小地图闭环
# =================================================================
from 数据与分析.技能范围 import box as _skill_box85, claw240 as _claw240

def skill_box(sk):
    """预览和运行共用技能范围。"""
    return _skill_box85(sk, SKILL_MOB_MARGIN, SKILL_BACK)


def patrol_can_hold(skill):
    if not skill.get("key") or float(skill.get("cd") or 0):
        return False
    delay = skill.get("wait")
    if delay is not None and delay != "" and float(delay) == 0:
        return True
    # 兼容旧战士方案。
    return skill.get("name", "").split("(", 1)[0].strip() in ("强力攻击", "群体攻击")


def patrol_single_skill():
    active = [sk for sk in SKILLS if sk.get("key")]
    if len(active) != 1:
        return None
    skill = active[0]
    name = skill.get("name", "").split("(", 1)[0].strip()
    if name == "强力攻击" and not float(skill.get("cd") or 0):
        return skill
    return None


def main_range_ud():
    """主技能（KEY_ATTACK）往上、往下范围。"""
    up = float(ATTACK_RANGE_UP or 0) or float(ATTACK_RANGE_Y)
    down = float(ATTACK_RANGE_DOWN or 0) or float(ATTACK_RANGE_Y)
    return up, down


def in_main_range(dx, dy):
    """dx, dy：怪 - 角色（dy 正＝在下面）。"""
    up, down = main_range_ud()
    return abs(dx) <= ATTACK_RANGE_X and -up <= dy <= down


def in_skill_y(dy, up, down):
    """dy：怪物脚底 - 角色脚底（正＝在下面）。"""
    return -(up + SKILL_Y_TOL) <= dy <= down + SKILL_Y_TOL


def is_scroll(name):
    n = str(name).lower()
    return any(k.strip() and k.strip().lower() in n for k in (LOOT_SCROLL_KEYS or "").split(","))


def real_portals(md):
    """地图资料里『真的会传送』的门（排除出生点 sp）→ [(x, y, 去哪张图)]。"""
    out = []
    for p in getattr(md, "portals", None) or []:
        tm = p.get("toMap", 999999999)
        if p.get("portalName") == "sp" or p.get("type") == 0:
            continue
        if tm in (999999999, None) and not (p.get("_raw") or {}).get("script"):
            continue
        out.append((p.get("x", 0), p.get("y", 0), tm))
    return out


def _when_controlling(method):
    def guarded(self,*args,**kwargs):
        with self._input_lock:
            if self._suspended:
                return False
            if method.__name__ in ("press","tap","route_chord") and self.check_takeover():
                return False
            watch85=getattr(self,'__dict__',{}).get('_recovery85')
            kind85=None
            if watch85 is not None and method.__name__ in ('press','tap','route_chord'):
                key85=args[0] if args else kwargs.get('key')
                if key85 and key85 not in getattr(self._kb,'down',()):
                    if key85 in ('left','right','up','down',KEY_JUMP):
                        kind85='move'
                    elif key85 in (KEY_ATTACK,KEY_SKILL2) or any(isinstance(s,dict) and s.get('key')==key85 for s in (SKILLS or ())):
                        kind85='skill'
            result=method(self,*args,**kwargs)
            if kind85 and result is True:
                _watch85.note(self,'action',kind85)
            if method.__name__ in ("press","tap","route_chord") and getattr(type(self._kb),"manual_direction",None):
                self.check_takeover()
            return result
    return guarded


class PortalGuardKb:
    """
    包在键盘外面：人在传送门附近（而且不在梯子上）时，『上』键一律不按。
    冒险岛站在传送门上按『上』就会出地图，跳梯子时连续点上很容易误触。
    其他按键原样转给真正的键盘。
    """
    def __init__(self, kb, per, log):
        self._kb, self._per, self._log = kb, per, log
        self._input_lock = threading.RLock()
        self._suspended = set()
        self.portals = real_portals(per.md)
        self.blocked = 0
        self._warn_t = 0.0
        import collections
        self.history = collections.deque(maxlen=40)     # 最近送出的按键（查『为什么按了某个键』用）

    def __getattr__(self, name):
        return getattr(self._kb, name)

    @_when_controlling
    def route_chord(self,direction,key,hold):
        raw=self._kb
        if direction=="up" and self._danger():return False
        if getattr(getattr(raw,"link",None),"info",{}).get("chord") and not raw.dry:
            if raw._key("chord",key,direction=direction,hold=hold) is False:return False
            raw.down.add(direction)
            self.history.append((time.time(),"组合",direction+"+"+key))
            if direction in ("left","right"):LAST_DIR_KEY[:]=[direction,time.time()]
            return True
        if self.press(direction) is False:return False
        time.sleep(.06 if hold==.12 else .015)
        if self.tap(key,hold) is False:
            self.release(direction)
            return False
        return True

    def check_takeover(self):
        motion = self.__dict__.get("_local_motion")
        if motion is None:
            return False
        with self._input_lock:
            if self._suspended or motion.paused or self._kb.dry:
                return False
            # 只看未由脚本持有的方向键状态，不保存手动输入。
            remote_input=getattr(type(self._kb),"manual_direction",None)
            if remote_input:
                if not self._kb.manual_direction():return False
            elif not any(k not in self._kb.down and self._kb.hotkey(vk)
                       for k,vk in (("left",37),("up",38),("right",39),("down",40))):
                return False
            if not remote_input and not motion._game_focused():
                return False
            motion.paused=True
            motion.manual_takeover=True
            self._idle_since=None
            self.suspend("pause",True)
            self._log(("游戏机" if remote_input else "本机")+"手动接管，松开方向键 3 秒后恢复。按暂停键可保持暂停。")
            return True

    def poll_takeover(self):
        with self._input_lock:
            m=self.__dict__.get("_local_motion")
            if not m or not getattr(m,"manual_takeover",False):
                return
            if (self._suspended!={"pause"} or getattr(m,"lie_active",False)
                    or getattr(m,"_lie_hit",False) or not m._game_focused()
                    or (self._kb.manual_direction() if getattr(type(self._kb),"manual_direction",None) else any(self._kb.hotkey(vk) for vk in (37,38,39,40)))):
                self._idle_since=None
                return
            now=time.monotonic()
            if self._idle_since is None:
                self._idle_since=now
            elif now-self._idle_since>=3 and not STOP_EVENT.is_set():
                m.manual_takeover=False
                m.paused=False
                self.suspend("pause",False)
                self._log("手动接管结束，方向键已松开 3 秒，恢复挂机")

    def suspend(self, reason, active):
        with self._input_lock:
            if not active:
                self._suspended.discard(reason)
                return
            first = not self._suspended
            self._suspended.add(reason)
            if first:
                for key in tuple(self._kb.down):
                    self._kb.release(key)
                if self._kb.down:
                    self._kb.release_all()

    @_when_controlling
    def release(self,key):
        return self._kb.release(key)

    def finish_inputs85(self):
        # During manual takeover, release only keys still owned by this session.
        with self._input_lock:
            if not self._suspended:
                return self._kb.release_all() is not False and not self._kb.down
            for key in tuple(self._kb.down):
                self._kb.release(key)
            return not self._kb.down

    @_when_controlling
    def release_all(self):
        return self._kb.release_all()

    @_when_controlling
    def force_up(self,key):
        self._kb.force_up(key)

    @_when_controlling
    def _send(self,*args,**kwargs):
        return self._kb._send(*args,**kwargs)

    def near_portal(self, x, y, margin=None):
        margin = PORTAL_GUARD if margin is None else margin
        if margin <= 0 or x is None:
            return None
        for px, py, tm in self.portals:
            if abs(x - px) <= margin and (y is None or -90 <= py - y <= 60):
                return (px, py, tm)
        return None

    def _danger(self):
        st = getattr(self._per, "last_state", None)
        if st is None or not st.ok or st.on_ladder:
            return False
        hit = self.near_portal(st.x, st.y)
        if hit is None:
            return False
        self.blocked += 1
        trace = getattr(self._kb, "trace", None)
        if trace:
            trace(f"拦截 上键 · 传送门 x={hit[0]}")
        if time.time() - self._warn_t > 5:
            self._warn_t = time.time()
            self._log(f"    🚪 x={st.x} 离传送门（x={hit[0]}）太近，这次不按『上』")
        return True

    @_when_controlling
    def press(self, key):
        if key == "up" and self._danger():
            return False
        accepted=self._kb.press(key)
        if accepted is False:return False
        if key != "up":                                # 上键空中脉冲太多，不记
            self.history.append((time.time(), "按住", key))
        if key in ("left", "right"):
            LAST_DIR_KEY[0], LAST_DIR_KEY[1] = key, time.time()     # #53 面朝判断用
        return accepted

    @_when_controlling
    def tap(self, key, hold=0.05):
        if key == "up" and self._danger():
            time.sleep(hold)
            return False
        accepted=self._kb.tap(key, hold)
        if accepted is False:return False
        self.history.append((time.time(), "点", key))
        if key in ("left", "right"):
            LAST_DIR_KEY[0], LAST_DIR_KEY[1] = key, time.time()
        if is_big_key(key):
            LAST_BIG_CAST[0] = time.time()
        return accepted


class StopBot(Exception):
    pass

class FlowerTimeout62(StopBot):
    """Interrupt navigation at its next safe state read."""

class PickupInterrupted(StopBot):
    """当前拾取任务已失效，返回主循环重新决定目标。"""



import 战斗与巡逻.控制入口 as control85
from 数据与分析.诊断时间线 import nav as _nav46, position46e as _position46e
class Motion:
    def __init__(self, kb: Keyboard, per: Perception, log):
        self.kb, self.per, self.log = kb, per, log
        self._drop_try = None
        self.paused = False
        self.looting = False                    # 巡图中（依 LOOT_FIGHT 决定要不要打怪）
        self.no_fight = False                   # 去捡掉落物（来回）：一律不放技能，只管走
        self.ladder_finder = LadderFinder(map_id=per.md.id)
        self.ladder_finder.same_frame_player = self._ladder_player
        self.tracker = MobTracker()              # 怪物时序追踪（框稳定、攻击只看新鲜目标）
        self.attack_picker = None                # callable(mobs) -> (按键, 面向, 间隔) 或 None
        self.lie = LieWatch() if LIE_WATCH else None
        self._lie_t = 0.0
        self._lie_hit = False
        self.lie_count = 0

    def _route_lag(self):
        return precision.recent_lag(getattr(self,'_lag_buf',()),lag_now())

    def _fresh_player(self, max_age=0.35):
        """挂机执行绪最近认到的角色（YOLO 或名牌）；太旧就回传 None。"""
        if getattr(self.per,'precision_active',False):
            sample=getattr(self,'_nav_player',None)
            if sample and sample[0] is self.per.frame and time.monotonic()-sample[1]<.16:
                return sample[2]
            # 当前帧先于后台识别到达时，在同一画面进行一次局部复核。
            stamp=getattr(self.per,'frame_captured_at',None)
            if (sample and self.per.frame is not None and stamp and sample[1]<stamp
                    and time.monotonic()-stamp<.16 and sample[3] and sample[4]<4):
                tracker=precision.Anchor()
                tracker.ref,tracker.misses=sample[3:]
                return tracker.update(self.per.frame,None,stamp)
            return None
        pv = getattr(self, "player_view", None)
        if pv is not None and time.time() - pv[0] <= max_age and pv[1].get("found"):
            return pv[1]
        return None

    def _ladder_player(self, frame):
        if frame is not self.per.frame:
            return None
        stamp=getattr(self.per,"frame_captured_at",None)
        if stamp is None or not 0<=time.monotonic()-stamp<=.22:
            return None
        if getattr(self.per,"precision_active",False):
            v=astra_frames.direct_pose(self._fresh_player(),frame)
            if v is not None:
                return v   # 同帧或在当前帧内重新匹配通过的局部锚点
        return astra_frames.same_frame(getattr(self,"_direct_player_frame",None),frame,time.monotonic(),.22)

    def edge_gap(self, st, side, pl=None):
        """#47 离平台 side 那边边缘多远（px）：先用小地图算；主画面量得到、而且跟小地图差不多就用主画面的（更准）。"""
        pl = pl or st.platform
        if pl is None or st.x is None:
            return None
        gm = (pl.x_max - st.x) if side == "right" else (st.x - pl.x_min)
        if not EDGE_BY_SCREEN:
            return gm
        frame=self.per.frame
        pv=self._ladder_player(frame)
        if pv is None or pv.get("climbing"):
            return gm
        try:
            import 界面组件.边缘显示 as edge_view
            gs = edge_view.edge_distance(frame, pv["feet"], side)
        except Exception:
            gs = None
        if gs is not None and abs(gs - gm) <= 24:
            self._edge_src = "画面"
            return gs
        self._edge_src = "小地图"
        return gm

    def _walk60(self):
        base=physics()["walk"]
        if MODE!="platform" or PATROL_STYLE!="full":
            return base
        stamp,speed,nominal=getattr(self,"_speed60",(0,base,base))
        return speed if nominal==base and 0<=time.monotonic()-stamp<90 else base

    def _speed_sample(self, st, want):
        """实测走路速度：方向键一直按着、平台上走了 0.6 秒以上、至少 80px → 速度 = 距离 / 时间（用小地图原始值）。
        累积 10 次以上，每 10 次写日志，跟程序算的比（核对『移速另外 +20』对不对）。"""
        raw = getattr(st, "x_raw", st.x)
        now = time.monotonic()
        if raw is None or st.platform is None or st.on_ladder or not getattr(st,"scroll_trusted",True):
            self._spd_run = None
            return
        run = getattr(self, "_spd_run", None)
        if run is None or run[2] != want or run[3] != st.pid:
            self._spd_run = [now, raw, want, st.pid, None, None, now, raw]
            return
        direction = 1 if want == "right" else -1
        gap = now - run[6]
        step = (raw - run[7]) * direction
        if gap > 0.35 or step < -16 or step > 32 + 400 * gap:
            self._spd_run = None
            return
        run[6], run[7] = now, raw
        if run[4] is None:
            if now - run[0] >= 0.35:              # 刚起步在加速，0.35 秒后才当量测起点
                run[4], run[5] = now, raw
            return
        dt, dx = now - run[4], (raw - run[5]) * direction
        if dt > 1.5:
            self._spd_run = None
            return
        if dt >= 0.6 and dx >= 80:
            self._spd_run = None
            v = dx / dt
            if 60 < v < 400:
                buf = (getattr(self, "_spd_buf", []) + [v])[-40:]
                self._spd_buf = buf
                if MODE=="platform" and PATROL_STYLE=="full":
                    base=physics()["walk"]
                    self._speed60=(now,motion60.calibrated(base,buf),base)
                self._spd_samples = getattr(self, "_spd_samples", 0) + 1
                if self._spd_samples % 10 == 0:
                    import statistics
                    med = statistics.median(buf)
                    calc = physics()["walk"]
                    alt = BASE_WALK * min(SPEED_PCT, 140) / 100
                    note = ""
                    if SPEED_BONUS and abs(med - alt) < abs(med - calc):
                        note = f"→ 比较接近『没有额外修正』的 {alt:.0f}，可能要把 SPEED_BONUS 改成 0"
                    elif abs(med - calc) / calc > 0.08:
                        spread = statistics.median(abs(v - med) for v in buf)
                        estimate = round(med / BASE_WALK * 100 - SPEED_BONUS)
                        if spread <= med * 0.08 and not _CUR_JQ and 1 <= estimate <= 140:
                            note = f" → 可用移速 {estimate}% 做对照测试（离散约 {spread:.0f}px/s，设定未自动修改）"
                        else:
                            note = " → 跟程序算的差超过 8%，检查移动速度 % 有没有填对"
                    self.log(f"    🏃 实测走路速度约 {med:.0f}px/s（{len(buf)} 次；基准 {calc:.0f}，本轮预测 {self._walk60():.0f}）{note}")

    def _lag_sample(self, st):
        """#48 量双机延迟：从静止按下方向键 → 小地图位置（原始值）第一次跨格的时间，扣掉平均走半格（8px）要的时间。
        小地图一格 16px，单次误差大，取很多次的中位数。只量测、写日志，还没拿来提前动作。"""
        t_press, x0, sign = self._lag_probe
        raw = getattr(st, "x_raw", st.x)
        now = time.time()
        if raw is None or now - t_press > 1.2:
            self._lag_probe = None
            return
        if (raw - x0) * sign >= 12:
            self._lag_probe = None
            lag = now - t_press - 8.0 / max(60.0, physics()["walk"])
            if -0.05 < lag < 0.6:
                buf = getattr(self, "_lag_buf", [])
                buf = (buf + [lag])[-60:]
                self._lag_buf = buf
                if len(buf) >= 15 and len(buf) % 15 == 0:
                    import statistics
                    med = statistics.median(buf)
                    global MEASURED_LAG
                    prev = getattr(self, "_lag_logged", (None, 0.0))
                    MEASURED_LAG = med
                    if prev[0] is None or abs(med - prev[0]) >= 0.015 or time.time() - prev[1] > 600:
                        self._lag_logged = (med, time.time())   # B 日志瘦身：数值没变就 10 分钟才记一次
                        self.log(f"    📶 {input_delay_label(REMOTE_HOST)}约 {med * 1000:.0f}ms（最近 {len(buf)} 次起步）")

    def toggle_pause(self):
        with self.kb._input_lock:
            if getattr(self,"manual_takeover",False):
                self.manual_takeover=False
                return
            self.paused = not self.paused
            self.kb.suspend("pause",self.paused)

    def reset_transient(self, why="", release=True):
        """#56 暂停 / 测谎 / 换图之后：放开所有键、清掉速度估计和朝向锁，挂机主流程看到 resumed_t 会重新对时、重新规划。"""
        try:
            if release:
                self.kb.release_all()
        except Exception:
            pass
        self._xf = None
        self._anchor25=None
        self._direction25=0
        self._x_sample = None
        self.resumed_t = time.time()
        self.resume_capture_cutoff = time.monotonic()
        try:
            self.ladder_finder.player.lock_facing(None, 0)
        except Exception:
            pass
        if why:
            log_throttled("reset_tr", f"    ↺ {why}：清掉按住的键 / 速度估计，重新判断", every=5.0)

    # ---- 安全检查：每次读状态都顺便检查 ----
    def read(self):
        if getattr(self,'_recovery85',None) is not None:
            _watch85.note(self,'route')
        if getattr(self,"bench_end",None) and time.monotonic()>=self.bench_end:raise StopBot("压测到时")
        if STOP_EVENT.is_set():
            raise StopBot("使用者按下停止")
        if INTERNAL_HOTKEYS and self.kb.hotkey(VK_F12):
            raise StopBot("F12 紧急停止")
        deadline = getattr(self,"flower_deadline62",None)
        if deadline is not None and time.monotonic() >= deadline:
            raise FlowerTimeout62("接花寻路超时")
        if INTERNAL_HOTKEYS and self.kb.hotkey(VK_F11):
            self.toggle_pause()
            self.log("⏸ 暂停" if self.paused else "▶ 继续")
            time.sleep(0.4)
        if isinstance(self.kb,PortalGuardKb):
            self.kb.check_takeover()
        if self.paused:
            self.per.slow = True
        was_paused = self.paused
        focus_released = False
        while self.paused or not self._game_focused():
            if getattr(self,'_recovery85',None) is not None:
                _watch85.note(self,'route')
            if getattr(self,'_recovery85',None) is not None:
                _watch85.note(self,'reset')
            if getattr(self,"manual_takeover",False):
                self.kb.poll_takeover()
            was_paused = True
            if STOP_EVENT.is_set():
                raise StopBot("使用者按下停止")
            if INTERNAL_HOTKEYS and self.kb.hotkey(VK_F12):
                raise StopBot("F12 紧急停止")
            if INTERNAL_HOTKEYS and self.kb.hotkey(VK_F11):
                self.toggle_pause()
                time.sleep(0.4)
            if not self.paused and not focus_released and not self._game_focused():
                self.kb.release_all()
                focus_released = True
            time.sleep(0.1)
        self.per.slow = False
        if was_paused:
            self.reset_transient("暂停结束",release=False)
        st = self.per.read()
        if getattr(self.per,"_athread",None) and self.per.frame is None:
            self.kb.release_all()
            self._capture_epoch85=getattr(self,"_capture_epoch85",0)+1
            self.log("⚠ 抓图中断，已松键等待新帧")
            interrupted85=time.monotonic()
            while not STOP_EVENT.is_set():
                if INTERNAL_HOTKEYS and self.kb.hotkey(VK_F12):
                    raise StopBot("F12 紧急停止")
                snap85=self.per.snapshot()
                if not flow85.after_gap85(snap85,getattr(self.per,"_seen",None),interrupted85,time.monotonic()):
                    if snap85 is None or snap85[0]==getattr(self.per,"_seen",None):
                        if hasattr(self.per,"wait_frame"):self.per.wait_frame(getattr(self.per,"_seen",None))
                        else:STOP_EVENT.wait(.02)
                    else:STOP_EVENT.wait(.015)
                    continue
                st = self.per.read()
                if self.per.frame is not None:
                    break
            if STOP_EVENT.is_set():
                raise StopBot("使用者按下停止")
            self.reset_transient("恢复采集")
            if self.paused:
                return State()
        sample = getattr(self,"flower_sample62",None)
        if sample and time.monotonic() >= getattr(self,"_next_flower62",0):
            self._next_flower62=time.monotonic()+.30
            sample()
        if st.ok:
            self._lost_since = None
        elif MAP_LOST_PAUSE > 0:
            self._lost_since = getattr(self, "_lost_since", None) or time.time()
            if time.time() - self._lost_since >= MAP_LOST_PAUSE:
                st = self._map_lost_pause()
        if (X_FILTER or X_FILTER2) and st.ok:
            self._filter_x(st)
        if st.ok:
            self._air_fallback(st)
        self._key_guard(st)
        if st.ok:
            self._last_ok_state = st
        if st.ok and st.on_ladder:
            self._learn_ladder(st)
        if self._lie_hit:
            self._lie_pause()
            st = self.per.read()
        self._check_pickup_interruption()
        try:
            self._lock_probe_step(st)
        except Exception:
            pass
        if LOOT_ENABLED or getattr(self,'loot_trace85',None) is not None:
            loot_follow85.sample(self,st,time.monotonic())
        try:
            if st.ok and st.platform is not None and not st.on_ladder:
                ps = getattr(self, "plat_stay", None)
                if ps is None:
                    ps = self.plat_stay = {}
                ps[st.platform.id] = time.time()          # 补漏巡图用：最近站过哪些平台（宠物会顺便捡）
        except Exception:
            pass
        trip=getattr(self,"_transfer_trace",None)
        if trip is not None:
            trip.observe(st,getattr(self.per,"frame_captured_at",None))
        metric=getattr(self,"journal",None)
        if metric is not None:
            from 配置与维护.运行会话 import sample_x71
            sample_x71(metric,self,st,self.log)
        return st

    # 同向重叠和非方向键操作请先暂停。
    def edge_is_wall(self, pl, side):
        """平台这一边是墙（地图边界、墙壁）→ 被推过去也不会掉下去。看客户端的垂直 foothold。"""
        if pl is None:
            return False
        cache = getattr(self, "_wall_cache", None)
        md = self.per.md
        # 结冰的平原Ⅱ实录：从 P2 右端受击后能落到 P1，竖直 foothold 不能视为安全挡墙。
        from 配置与维护.专项规则 import matches
        if matches("wall_right", md.id, pl.id) and side == "right":
            return False
        if cache is None or cache[0] is not md:
            fh = md.raw.get("footholds", {}) if isinstance(getattr(md, "raw", None), dict) else {}
            fh = fh.values() if isinstance(fh, dict) else fh
            ws = [(f["x1"], min(f["y1"], f["y2"]), max(f["y1"], f["y2"])) for f in fh
                  if abs(f["x2"] - f["x1"]) < 2 and abs(f["y2"] - f["y1"]) >= 8]
            cache = self._wall_cache = (md, ws, {})
        key = (pl.id, side)
        if key not in cache[2]:
            ex = pl.x_min if side == "left" else pl.x_max
            cache[2][key] = any(abs(wx - ex) <= 10 and y0 < pl.y - 5 and y1 > pl.y - 40 for wx, y0, y1 in cache[1])
        return cache[2][key]

    def _lock_probe_step(self, st):
        """12/02 实测技能锁定时间：大招放出去 0.25 秒后按住往平台中间的方向键，
        看角色什么时候真的开始动 →『锁定』＝开始动的时间 − 双机延迟 − 放技能的时间。
        每 LOCK_PROBE_EVERY 次大招量一次，只在站在平台上、离边缘够远时量。"""
        pr = getattr(self, "_lock_probe", None)
        now = time.time()
        if pr is None:
            if getattr(self, "_wall_direction", None):
                return  # 靠墙走打占用方向键，避免锁定测量把角色往另一边拉
            c = getattr(self, "_cast", None)
            if not LOCK_PROBE_EVERY or c is None or c[0] == getattr(self, "_probe_seen", None):
                return
            if now - c[0] > 0.6:
                return
            self._probe_seen = c[0]
            self._probe_n = getattr(self, "_probe_n", 0) + 1
            big = self._cast_wait(c[2]) >= 1.2
            if not big or self._probe_n % int(LOCK_PROBE_EVERY) or not st.ok or st.platform is None or st.on_ladder:
                return
            pl = st.platform
            d = "right" if st.x < (pl.x_min + pl.x_max) / 2 else "left"
            if min(st.x - pl.x_min, pl.x_max - st.x) < 60:
                return
            self._lock_probe = {"t": c[0], "key": c[2], "dir": d, "x0": None, "pressed": False}
            return
        if not pr["pressed"]:
            if now - pr["t"] >= 0.25 and st.ok:
                pr["x0"] = st.x
                pr["pressed"] = True
                self.kb.press(pr["dir"])
            return
        if not st.ok or now - pr["t"] > 4.0:
            self.kb.release(pr["dir"])
            self._lock_probe = None
            return
        dx = (st.x - pr["x0"]) * (1 if pr["dir"] == "right" else -1)
        if dx >= 24:
            pr["ok_n"] = pr.get("ok_n", 0) + 1
        else:
            pr["ok_n"] = 0
        # 12/02：小地图一格 16px 会跳动、被怪撞也会位移 → 要『往按的方向』移动 24px 以上、连续两次才算真的在走
        if pr["ok_n"] >= 2:
            self.kb.release(pr["dir"])
            self._lock_probe = None
            lock = now - (MEASURED_LAG or 0.15) - pr["t"]
            if lock < 0.6:
                # 12/02 实测：有时 0.2 秒就能走 → 那一招其实没放出来（龙咆哮 HP 要 50% 以上；或还在冷却）
                self._lock_miss = getattr(self, "_lock_miss", 0) + 1
                hp = getattr(st, "hp", None) if USE_HP_CHECK else None
                log_throttled("lock_miss", f"    ⏱ 大招按了但几乎马上能走（{lock:.2f} 秒）→ 多半没放出来"
                              + (f"（当时 HP {hp:.0%}）" if isinstance(hp, float) else "")
                              + f"，累计 {self._lock_miss} 次", every=60.0)
            elif lock < 4.0:
                buf = (getattr(self, "_lock_buf", []) + [lock])[-30:]
                self._lock_buf = buf
                if len(buf) in (3, 10) or len(buf) % 10 == 0:
                    import statistics
                    med = statistics.median(buf)
                    global MEASURED_LOCK
                    MEASURED_LOCK = med
                    self.log(f"    ⏱ 大招（按键 {pr['key']}）实测锁定约 {med:.2f} 秒（{len(buf)} 次；"
                             f"放出去到能走路，已扣掉{input_delay_label(REMOTE_HOST)} {(MEASURED_LAG or 0.15) * 1000:.0f}ms）")

    def _cast_wait(self, key):
        for sk in (SKILLS or []):
            if str(sk.get("key")) == str(key):
                try:
                    return float(sk.get("wait") or 0)
                except (TypeError, ValueError):
                    return 0.0
        return 0.0

    def _key_guard(self, st):
        """防卡键：
        ① 方向键按着、角色却 KEY_STUCK_SECS 秒没移动 → 强制放开（逻辑漏放、撞墙一直跑）
        ② 每秒对『没在按』的左右键补送一次放开（放开的指令没送到也会恢复）"""
        kb, now = self.kb, time.time()
        held = getattr(self, "_held", None)
        if held is None:
            held = self._held = {}
        for k in ("left", "right"):
            if k in getattr(kb, "down", ()):
                h = held.get(k)
                x = st.x if st.ok else None
                if h is None or (x is not None and h[1] is not None and abs(x - h[1]) > 30):
                    held[k] = (now, x)
                elif (KEY_STUCK_SECS > 0 and now - h[0] > KEY_STUCK_SECS
                      and not (k == getattr(self, "_wall_direction", None)
                               and st.ok and st.pid == HOME_PLATFORM and not st.on_ladder)):
                    kb.release(k)
                    held.pop(k, None)
                    self.log(f"    ⚠ 『{'右' if k == 'right' else '左'}』键按了 {now - h[0]:.0f} 秒角色都没前进 → 强制放开（防卡键）")
            else:
                held.pop(k, None)
        if now - getattr(self, "_sync_t", 0.0) > 1.0 and hasattr(kb, "force_up"):
            self._sync_t = now
            for k in ("left", "right"):
                if k not in getattr(kb, "down", ()):
                    try:
                        kb.force_up(k)
                    except Exception:
                        pass

    def _air_fallback(self, st):
        """小地图判成『空中』、位置却一直没变（AIR_STUCK_SECS 秒）：其实是站在地上，只是高度对不上平台
        → 只允许回退到脚底高度附近的平台，继续寻路。"""
        if st.platform is not None or st.on_ladder or AIR_STUCK_SECS <= 0:
            self._air = None
            return
        a = getattr(self, "_air", None)
        now = time.time()
        if a is None or abs(st.x - a[0]) > 8 or abs(st.y - a[1]) > 8:
            self._air = (st.x, st.y, now)
            return
        if now - a[2] < AIR_STUCK_SECS:
            return
        # 静止时允许比常规定位多两格小地图误差，但不能把角色归到远处的下一层。
        p = self.per.md.find_platform(st.x, st.y, max_above=48, max_below=48)
        if p is None:
            return
        st.platform = p
        log_throttled("air_fb", f"    显示在空中但 {AIR_STUCK_SECS:g} 秒没动 → 当成站在 P{p.id} 上继续", every=5.0)

    def _map_lost_pause(self):
        """小地图一直认不到（误入传送门出图、掉线、视窗被挡）：放开所有键、响铃，等小地图回来再继续。"""
        self.kb.release_all()
        last = getattr(self, "_last_ok_state", None)
        near = None
        if last is not None and hasattr(self.kb, "near_portal"):
            near = self.kb.near_portal(last.x, last.y, margin=max(60, PORTAL_GUARD))
        why = (f"最后位置 x={last.x} 就在传送门旁（往 {near[2]}），可能误入传送门出图" if near
               else "可能出图、掉线或游戏视窗被挡住")
        self.log(f"🛑 小地图连续 {MAP_LOST_PAUSE:.0f} 秒认不到：{why} → 已暂停，回到这张图后自动继续")
        record_event("出图/认不到小地图", why, map_id=str(self.per.md.id))
        announce62("lost",4)
        self._flash_game("出图")
        self.map_lost = True
        self.per.slow = True
        last_beep, t0 = time.time(), time.time()
        try:
            while True:
                if STOP_EVENT.is_set():
                    raise StopBot("使用者按下停止")
                st = self.per.read()
                if st.ok:
                    self.log(f"✅ 小地图恢复了（停了 {time.time() - t0:.0f} 秒）→ 继续")
                    self._lost_since = None
                    return st
                if time.time() - last_beep > 20:
                    announce62("lost")
                    last_beep = time.time()
                self.kb.release_all()
                time.sleep(0.5)
        finally:
            self.map_lost = False
            self.per.slow = False

    def _filter_x(self, st):
        """
        水平座标平滑：小地图一格约 16px，黄点只会一格一格跳。
        依目前按着的方向键推算格子之间的位置；推算结果只能落在『这一格』的范围内，
        差太多（被撞飞、掉下去、传送）就直接重设成小地图的值。
        """
        now = getattr(self.per, "frame_captured_at", None) or time.monotonic()
        raw = getattr(st, "x_raw", None)
        if raw is None:
            raw = st.x
        step = self.per.md.world_px_per_minimap_px[0]
        x, v, t = getattr(self, "_xf", None) or (raw, 0.0, now)
        previous = getattr(self, "_x_sample", None)
        if not getattr(st, "scroll_trusted", True) or not 0 <= now - t <= 0.25:
            previous = None
            x, v, t = raw, 0.0, now
        dt = now - t
        d = (1 if "right" in self.kb.down else 0) - (1 if "left" in self.kb.down else 0)
        vmax = self._walk60()
        if d:
            v = max(-vmax, min(vmax, v + d * 1500 * dt))
        else:
            v = v - min(abs(v), 900 * dt) * (1 if v > 0 else -1)
        # 量化黄点在持续输入下仍不跨格，不能继续按满速补偿延迟。
        marker=(id(self.per.md),getattr(st,"pid",None),raw,d,getattr(self,"resumed_t",None))
        anchor=getattr(self,"_steady80",None)
        if not (MODE=='platform' and d and not st.on_ladder and getattr(st,"scroll_trusted",True)):
            self._steady80=None
        elif previous is None or not anchor or anchor[0]!=marker:
            self._steady80=(marker,now)
        elif now-anchor[1]>=max(.22,2*step/max(1,vmax)):
            v=0.
            x=float(raw)
        route25 = MODE=="platform" and PATROL_STYLE=="full"
        if route25 and d and getattr(self,"_direction25",0)*d<0 and dt:
            from 地图与寻路.导航扩展 import velocity
            v=velocity(v,d,dt,vmax)
        if dt:self._direction25=d
        x += v * dt
        lo, hi = raw - step / 2, raw + step / 2
        if abs(x - raw) > max(60, step * 2.25):
            x, v = float(raw), 0.0
        else:
            # 跨格才有新的位置信息。用边界交点校正预测，同帧不重复更新。
            if previous and dt > 0 and previous[0] != raw and abs(raw-previous[0]) <= step * 1.1:
                boundary = (raw + previous[0]) / 2
                residual = boundary + v * dt / 2 - x
                variance = previous[1] + (vmax * dt * (0.7 if route25 and d else 0.4))**2
                gain = variance / (variance + 4 + (v * dt)**2 / 12)
                x += gain * residual
                self._x_variance = max(1, (1 - gain) * variance)
            x = min(max(x, lo), hi)
        # #52 在绳子 / 梯子上、没按左右：位置一定是绳子的 x（加这条绳子学到的校正），不跟着小地图格子跳
        if route25:
            from 地图与寻路.导航扩展 import anchor
            prev=getattr(self,"_anchor25",None)
            self._anchor25=None
            if st.on_ladder and st.ladder is not None and not d and getattr(st,"scroll_trusted",True):
                self._anchor25,target=anchor(prev,now,raw,st.ladder,self.ladder_corr(st.ladder.id),step)
                v=0.
                if target is not None:x=float(target)
        elif st.on_ladder and st.ladder is not None and not d:
            try:
                x, v = float(st.ladder.x + self.ladder_corr(st.ladder.id)), 0.0
            except Exception:
                pass
        if not previous or st.on_ladder or abs(previous[0] - raw) > step * 1.1:
            self._x_variance = step**2 / 12
        self._x_sample = (raw, self._x_variance) if getattr(st, "scroll_trusted", True) else None
        self._xf = (x, v, now)
        st.x_raw = raw
        st.x = int(round(x))
        st.vx = v
        lag = lag_now()
        st.x_eff = int(round(x + v * lag)) if LAG_COMP and lag else st.x     # #51 补上双机延迟后的『其实已经在这』

    def _lie_loop(self):
        """背景：大约每 0.4 秒看一次最新画面有没有测谎（倒数 3 秒的提示画面就要认到）。"""
        last = None
        while not STOP_EVENT.is_set() and not getattr(self, "_lie_stop", False):
            time.sleep(0.4)
            if getattr(self,"_lie_stop",False) or STOP_EVENT.is_set():
                return
            if self._lie_hit or getattr(self, "lie_active", False):
                continue
            frame = self.per.frame
            if frame is None or frame is last:
                continue
            last = frame
            try:
                if self.lie.seen(frame):
                    self._lie_hit = True
                elif "游戏提示" not in self.lie.last_name and self.lie.last_score >= (
                        LIE_WINDOW_THRESHOLD if self.lie.last_name.startswith("测谎窗口") else LIE_THRESHOLD) - 0.06:
                    # 差一点就认到：记下来（附截图），漏认时才查得到原因
                    if time.time() - getattr(self, "_lie_near_t", 0.0) > 120:
                        self._lie_near_t = time.time()
                        try:
                            os.makedirs(_layout.locate(os.path.join("日志", "测谎疑似")), exist_ok=True)
                            fn = _layout.locate(os.path.join("日志", "测谎疑似", time.strftime("%H%M%S")
                                              + f"_{self.lie.last_name}_{self.lie.last_score:.2f}.jpg"))
                            cvio.imwrite(fn, frame)
                        except Exception:
                            fn = ""
                        log_throttled("lie_near", f"🔎 疑似测谎：{self.lie.last_name} 相似度 {self.lie.last_score:.2f}"
                                      f"（门槛没到，没暂停）{('　截图：' + fn) if fn else ''}")
            except Exception as e:
                log_throttled("lie", f"⚠ 测谎侦测出错：{e!r}")

    def _lie_pause(self):
        """测谎出现：放开所有按键，等你手动过关；视窗消失 LIE_RESUME_AFTER 秒后继续。"""
        self.kb.release_all()
        self.lie_count += 1
        t0 = time.time()
        what = "测谎提示画面（马上要开始）" if "开始提示" in self.lie.last_name or "规则" in self.lie.last_name \
            or "示意图" in self.lie.last_name else "测谎（谎言探测仪）"
        self.log(f"🚨 出现{what}，第 {self.lie_count} 次 → 已暂停，请手动过关（认到：{self.lie.last_name} "
                 f"{self.lie.last_score:.2f}）")
        st0 = getattr(self.per, "last_state", None)
        record_event("测谎", f"第 {self.lie_count} 次" + (f"，位置 x={st0.x} y={st0.y}" if st0 is not None and st0.ok else ""),
                     map_id=str(self.per.md.id))
        recorder = None
        self.lie_active = True
        self._lie_hit = False
        self.per.slow = True
        try:
            self._flash_game()
            announce62("lie",4)
            if LIE_AUTO_RECORD:
                try:
                    from 数据与分析.录像记录 import Recorder
                    recorder = Recorder(lambda: (self.per.frame, getattr(self.per, "last_state", None)),
                                        lambda: what, self.log, max_minutes=None)
                    recorder.start(prefix="测谎录影")
                except Exception as exc:
                    self.log(f"⚠ 测谎自动录影启动失败：{exc}")
            self._lie_wait(None, time.time())
        finally:
            if recorder is not None:
                recorder.stop()
            self.lie_active = False
            self.per.slow = False
        self.log(f"✅ 测谎视窗已关闭（用了 {time.time() - t0:.0f} 秒）→ 继续挂机")
        self.reset_transient("测谎结束")
        record_event("测谎结束", f"用了 {time.time() - t0:.0f} 秒", map_id=str(self.per.md.id))
        time.sleep(0.5)

    def _lie_wait(self, gone_since, last_beep):
        while True:
            if STOP_EVENT.is_set():
                raise StopBot("使用者按下停止")
            self.kb.release_all()
            self.per.read()
            frame = self.per.frame
            captured_at = getattr(self.per, "frame_captured_at", None)
            if frame is None or (captured_at is not None and time.monotonic() - captured_at > 1.0):
                gone_since = None
                time.sleep(0.4)
                continue
            if self.lie.seen(frame):
                gone_since = None
                if time.time() - last_beep > 10:
                    announce62("lie")
                    last_beep = time.time()
            else:
                gone_since = gone_since or time.time()
                if time.time() - gone_since >= LIE_RESUME_AFTER:
                    break
            time.sleep(0.4)

    def _flash_game(self, kind="测谎"):
        alert_ui(kind)                             # 双机时游戏视窗在另一台，至少闪这台的视觉系
        if sys.platform != "win32" or REMOTE_HOST:
            return
        try:
            class FLASHWINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                            ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
            hwnd = self.per.grabber.resolve()
            fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)   # 闪到使用者点它为止
            ctypes.windll.user32.FlashWindowEx(ctypes.byref(fi))
        except Exception:
            pass

    def _game_focused(self):
        """按键只会送给最前面的视窗，所以游戏不在最前面时就暂停，避免打字打到别的程式。"""
        if self.kb.dry:
            return True
        link = remote_link()
        if link is not None:                       # 远端：问游戏机那边（0.3 秒内不重复问）
            now = time.time()
            idle = getattr(self.kb,"_idle_since",None)
            resuming = getattr(self,"manual_takeover",False) and idle is not None and time.monotonic()-idle>=3
            if resuming or not 0 <= now-getattr(self,"_rf_t",0) <= .3:
                try:
                    self._rf = link.focused(WINDOW_KEYWORD)
                except Exception:
                    self._rf = False
                self._rf_t = now
            return self._rf
        if sys.platform != "win32":
            return True
        u = self.kb.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        fg = u.GetForegroundWindow()
        game = self.per.grabber.resolve()
        if game and fg == game:
            return True
        return bool(WINDOW_KEYWORD) and WINDOW_KEYWORD in window_title(fg)

    def focus_game(self):
        """把游戏视窗切到最前面（最小化的话先还原）。"""
        link = remote_link()
        if link is not None:
            try:
                return link.focus(WINDOW_KEYWORD)
            except Exception:
                return False
        if sys.platform != "win32":
            return False
        hwnd = self.per.grabber.resolve()
        if not hwnd:
            return False
        u = self.kb.user32
        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)           # SW_RESTORE
        u.GetForegroundWindow.restype = ctypes.c_void_p
        if u.GetForegroundWindow() == hwnd:
            return True
        u.SetForegroundWindow(hwnd)
        return bool(u.GetForegroundWindow() == hwnd)

    def wait_stable(self, timeout=2.0):
        """等角色落地：连续两次读到同一个平台。"""
        t0, last = time.time(), None
        while time.time() - t0 < timeout:
            st = self.read()
            if st.platform is not None and last is not None and st.pid == last:
                return st
            last = st.pid
            time.sleep(0.08)
        return self.read()

    def _last_hkey(self):
        """最后一次按的左右键（包括走路、跳梯子这些按住的）。"""
        for t, _, k in reversed(getattr(self.kb, "history", ()) or ()):
            if k in ("left", "right"):
                return k, t
        return getattr(self, "last_dir", None), 0.0

    def face(self, direction):
        """转向。最后按的左右键就是这个方向、而且 YOLO『在那之后』看到的朝向也是这个方向 → 不用按。
        其他情况一律按（按 FACE_TAP 秒，被打硬直时才不会被吃掉）。"""
        last, last_t = self._last_hkey()
        if self._facing_wrong_after_cast():
            last = None                                    # 上一招朝向放错：这次一定按
        ct = getattr(self, "_cast_t", 0.0)
        if last == direction and last_t is not None and ct <= last_t <= ct + FACE_EAT_WIN:
            last = None                                    # 那次方向键是在出招硬直中按的，可能被吃掉 → 不信它，再按一次
        if last == direction:
            # 冒险岛的朝向＝最后按的左右键（被打也不会转身）→ 上次按的就是这个方向，
            # 只有『看到的朝向明确是反的』才补按；看不出朝向（没设朝向判断）就相信最后按的键
            seen = None
            if USE_FACING and self.per.frame is not None:
                det = getattr(self, "_mobdet", None)
                if MOB_BACKEND == "yolo" and PLAYER_BY_YOLO:
                    yv = yolo_player_view(det, 0.35)
                    fresh = yv is not None and getattr(det, "last_t", 0.0) > max(last_t, getattr(self, "_cast_t", 0.0) + 0.1)
                    seen = yv.get("facing") if fresh else None
                else:
                    try:
                        seen = self.ladder_finder.player.detect(self.per.frame).get("facing")
                    except Exception:
                        seen = None
            if seen not in ("left", "right") or seen == direction:
                return True
        wall = getattr(self, "_wall_direction", None)
        if wall and wall != direction:
            self.kb.release(wall)
        self.kb.tap(direction, float(FACE_TAP))
        self.last_dir = direction

    def _facing_wrong_after_cast(self):
        """上一招放出去之后 YOLO 看到的朝向跟要的相反（多半是被打硬直、方向键被吃掉）→ 记一笔，下一招一定补按。"""
        cast = getattr(self, "_cast", None)
        if cast is None or not (MOB_BACKEND == "yolo" and PLAYER_BY_YOLO):
            return False
        t, side, _ = cast
        frame_time, seen = getattr(self, "_cast_facing_sample", (None,None))
        cast_clock = getattr(self, "_cast_clock", None)
        if (side not in ("left","right") or seen not in ("left","right") or seen == side
                or frame_time is None or cast_clock is None
                or not (cast_clock + .10 < frame_time < cast_clock + .80)
                or not (0 <= time.monotonic() - frame_time <= .35)):
            return False
        _, last_t = self._last_hkey()
        if last_t > t:
            # The character may have turned after the cast; that is not a bad cast.
            self._cast = None
            return False
        self._cast = None
        log_throttled("facewrong", f"    ⚠ 施法后朝向不符：预期{'右' if side == 'right' else '左'}，"
                                   f"画面朝{'右' if seen == 'right' else '左'}；下一招补按方向",
                      every=10.0)
        return True

    def attack(self, key, side=None):
        """转向 → 放技能 → 锁住朝向 0.45 秒（技能光效盖住脸时不会误判转身）。"""
        if not big_attack_health_ok(getattr(self.per,'last_state',None),key):
            return False
        generation=getattr(self,"resumed_t",0.)
        if side:
            self.face(side)
        if not control85.execute(self,key,STOP_EVENT,generation=generation):return False
        self._cast_t = time.time()
        self._cast_clock = time.monotonic()
        self._cast = (self._cast_t, side, key)
        try:
            self.ladder_finder.player.lock_facing(side, 0.45)
        except Exception:
            pass

    def walk_to_x(self, x, tol=14, timeout=6.0, pickup=False, stay_on=None, attack_key=None, keep_dir=None,
                  *, patrol_should_yield=None, fixed_return=False, stop_in=None, stop_raw=False):
        """keep_dir（#36）：到了以后如果正按着这个方向，就不放开（下一个动作同方向，接着跑不中断）。"""
        self._keep_dir = keep_dir
        return self._walk_to_x(x, tol, timeout, pickup, stay_on, attack_key, patrol_should_yield, fixed_return, stop_in, stop_raw)

    def _walk_to_x(self, x, tol=14, timeout=6.0, pickup=False, stay_on=None, attack_key=None,
                   patrol_should_yield=None, fixed_return=False, stop_in=None, stop_raw=False):
        """走到世界座标 x。stay_on：掉离这个平台就中止。attack_key：边走边放的技能。"""
        import 战斗与巡逻.巡逻决策 as decisions85
        t0, last_pick, last_atk = time.time(), 0.0, 0.0
        travel_budget85=None
        if vars(self).get("_ground_walk85") and stay_on is not None and not pickup and not patrol_should_yield:
            travel_budget85=decisions85.Approach(timeout,self._walk60())
        fight_spent = 0.0
        if not hasattr(self, "_danger_chk"):
            self._danger_chk = 0.0
        held = None
        last_x, t_prog, unstuck = None, time.time(), 0
        resumed = getattr(self, "resumed_t", 0.0)
        if stay_on is not None and WALK_SAFE_MARGIN > 0:      # 目标限制在平台两端往内一点，速度快也不会冲下去
            pl = next((p for p in self.per.md.platforms if p.id == stay_on), None)
            if pl is not None and pl.x_max - pl.x_min > WALK_SAFE_MARGIN * 3:
                x = min(max(x, pl.x_min + WALK_SAFE_MARGIN), pl.x_max - WALK_SAFE_MARGIN)
        if stay_on is not None:
            pl_s = next((p for p in self.per.md.platforms if p.id == stay_on), None)
            if is_short(pl_s) and stop_in is None:
                return self._pulse_walk(x, tol, pl_s, timeout, patrol_should_yield=patrol_should_yield)
        try:
            while time.time() - t0 < timeout:
                st = self.read()
                if (getattr(st, "scroll_trusted", True) is False
                        or (fixed_return or patrol_should_yield is not None) and getattr(self, "resumed_t", 0.0) != resumed):
                    return False  # 拿不到可信偏移或接管后，交还决策层，finally 松方向键
                if not st.ok:
                    if fixed_return or patrol_should_yield is not None:
                        return False  # 不带着方向键等定位恢复，finally 会松键
                    time.sleep(0.03)
                    continue
                if stay_on is not None and (st.platform is not None or fixed_return) and st.pid != stay_on:
                    return False
                if fixed_return and (st.platform is None or st.on_ladder):
                    return False
                if patrol_should_yield is not None and (st.pid != stay_on or patrol_should_yield(st)):
                    return False  # 立即松方向键，交还巡逻主循环接管连续攻击
                observed_x = getattr(st, "x_raw", st.x) if stop_raw else st.x
                if observed_x is None:
                    return False
                dx = x - observed_x
                if travel_budget85 is not None:
                    timeout=travel_budget85.tick(dx,time.time()-t0)
                approach85=vars(self).get("_ground_walk85")
                if (approach85 and stay_on==approach85[1] and abs(dx)>60 and not pickup
                        and not patrol_should_yield and not STOP_EVENT.is_set()
                        and decisions85.available(self,st,stay_on,approach85[2])
                        and decisions85.probe(self,st,approach85[0],dx,time.monotonic())):
                    raise decisions85.YieldTravel()
                if approach85 and stay_on==approach85[1] and abs(dx)>60 and not pickup and not patrol_should_yield:
                    self._approach_until85=time.monotonic()+.16
                elif approach85:
                    self._approach_until85=0.
                if stop_in is not None:
                    if stop_in[0] <= observed_x <= stop_in[1]:
                        return True
                    if (REMOTE_HOST and stop_raw and held and MODE=="platform" and PATROL_STYLE=="full"
                            and (held=="right")== (dx>0) and stop_in[1]-stop_in[0]>=16):
                        projected=observed_x+(1 if dx>0 else -1)*min(24,self.journal.brake(walk_stop_early()) if getattr(self,"journal",None) else walk_stop_early())
                        if stop_in[0]+3 <= projected <= stop_in[1]-3:
                            return True  # run_edge 松键后仍用实测坐标复核
                elif abs(x - getattr(st, "x_eff", st.x)) <= max(tol, walk_stop_early()):
                    return True                          # #51：用补上延迟的位置判断到了没（放键不会晚）
                want = "right" if dx > 0 else "left"
                if fixed_return and held is not None and held != want and stop_in is None:
                    return True  # 已经过目标，松键后用下一帧重新确认，避免立刻反向。
                self.travel_dir = want
                # 防撞（#39）：怪贴身（左右 DANGER_X 内）或正前方 DANGER_FRONT 内 → 允许战斗时先停下原地打
                if (patrol_should_yield is None and not self.no_fight and DANGER_X > 0 and not fixed_like()
                        and fight_spent < TRAVEL_FIGHT_MAX * 2 and time.time() - self._danger_chk > 0.15):
                    self._danger_chk = time.time()
                    dm = self._danger_mob(want)
                    if dm is not None:
                        dkey = close_key()
                        if dkey:
                            if held:
                                self.kb.release(held)
                                held = None
                            side = "right" if dm[0] > 0 else "left"
                            log_throttled("danger", f"    ⚠ 怪贴近（dx={int(dm[0])}），先停下打", every=4.0)
                            if self.attack(dkey, side) is False:return False
                            w_ = SKILL2_INTERVAL if KEY_SKILL2 else ATTACK_INTERVAL
                            time.sleep(w_)
                            t0 += w_ + 0.1
                            fight_spent += w_
                            last_x, t_prog = None, time.time()
                            continue
                        log_throttled("danger_nokey", "    ⚠ 怪贴脸但没有可用的攻击键（主技能 / 副技能 / 技能清单都没设），没打", every=20.0)
                # 按着方向键却没在动：被怪挡住/撞回来，或卡在小台阶
                if patrol_should_yield is not None and (
                    held != want or st.platform is None or st.on_ladder
                    or time.monotonic() < getattr(self, "_patrol_attack_recovery_until", 0.0)
                ):
                    last_x, t_prog = st.x, time.time()
                elif last_x is None or (abs(dx) + 6 < abs(x - last_x) if fixed_return
                                        else abs(st.x - last_x) > 6):
                    last_x, t_prog = st.x, time.time()
                elif time.time() < LAST_BIG_CAST[0] + float(MEASURED_LOCK or 2.2) + 0.15:
                    # 12/03：大招（龙咆哮）锁定 2.2 秒，这段时间按方向键本来就不会动 → 不算『走不动』
                    # （以前 1 小时 77 次『走不动』、76 次『前面有怪挡路』，大多是锁定中误判）
                    t_prog = time.time()
                elif time.time() - t_prog > 0.8 and unstuck < 6:
                    if fixed_return:
                        return False  # 定点回位卡住时交还决策，避免自动带方向跳。
                    if held:
                        self.kb.release(held)
                        held = None
                    self._unstick(want, st, allow_attack=patrol_should_yield is None)
                    unstuck += 1
                    t_prog = time.time()
                    t0 += 1.0
                    continue
                if held == want and getattr(self, "_lag_probe", None):
                    self._lag_sample(st)
                if held == want:
                    self._speed_sample(st, want)
                else:
                    self._spd_run = None
                if held != want:
                    if held:
                        self.kb.release(held)
                    elif getattr(st, "x_raw", st.x) is not None:
                        self._lag_probe = (time.time(), getattr(st, "x_raw", st.x), 1 if want == "right" else -1)   # #48：从静止开始走，量延迟
                    self.kb.press(want)
                    held = want
                    self.last_dir = want
                    try:                                  # 走路会转身：解除放技能时锁住的旧朝向
                        self.ladder_finder.player.lock_facing(want, 0.3)
                    except Exception:
                        pass
                if pickup and time.time() - last_pick > 0.15:
                    self.kb.tap(KEY_PICKUP, 0.03)
                    last_pick = time.time()
                if attack_key and not self.no_fight and big_attack_health_ok(st,attack_key) and time.time() - last_atk > SKILL2_INTERVAL:
                    if not control85.execute(self,attack_key,STOP_EVENT):return False      # 面向前进方向打，清掉路上的怪
                    last_atk = time.time()
                    t0 += 0.3                           # 放技能会停顿，超时时间顺延
                time.sleep(0.02)
            return False
        finally:
            if held and not (held == getattr(self, "_keep_dir", None)):
                self.kb.release(held)
                if patrol_should_yield is not None:
                    self._patrol_walk_released = (held, time.monotonic())
            self._keep_dir = None

    def _stuck_snapshot(self, st):
        """第一次走不动时存一张画面到『诊断截图』资料夹，方便除错。"""
        if getattr(self, "_stuck_saved", 0) >= 3 or self.per.frame is None:
            return
        try:
            import os
            os.makedirs(_layout.locate("诊断截图"), exist_ok=True)
            fn = _layout.locate(os.path.join("诊断截图", f"卡住_{time.strftime('%m%d_%H%M%S')}.png"))
            cv2.imencode(".png", self.per.frame)[1].tofile(fn)
            self._stuck_saved = getattr(self, "_stuck_saved", 0) + 1
            self.log(f"    （已存画面 {fn}）")
        except Exception:
            pass

    def wait_watch(self, sec, pid=None):
        """#65 等 sec 秒，但每 0.05 秒看一次位置：离开原本的平台（被撞下去、在空中）就马上结束，回传 False。"""
        t_end = time.time() + max(0.0, sec)
        air0 = None
        while time.time() < t_end:
            time.sleep(0.05)
            try:
                st = self.read()
            except StopBot:
                raise
            except Exception:
                continue
            if not st.ok:
                continue
            if st.platform is None and not st.on_ladder:
                air0 = air0 or time.time()
                if time.time() - air0 > 0.15:
                    return False
            else:
                air0 = None
                if pid is not None and st.platform is not None and st.platform.id != pid:
                    return False
        return True

    def _unstick(self, want, st, allow_attack=True):
        """走不动时：前面有怪就先打（不管是不是在巡图），没怪就带方向跳一下。"""
        self._stuck_snapshot(st)
        t=time.monotonic()
        stops=[(ts,x) for ts,x in getattr(self,"_recent_stops",[]) if t-ts<20 and abs(st.x-x)<48]
        self._recent_stops=(stops+[(t,st.x)])[-3:]
        if len(stops)>=2:
            astra_checks.warn(self,f"P{st.pid} x={st.x} 附近 20 秒内连续受阻")
        self._stuck_total = getattr(self, "_stuck_total", 0) + 1
        if self._stuck_total == 4:
            self.log("    ⚠ 一直走不动：如果游戏里角色完全没反应（连跳都没跳），"
                     "通常是游戏用系统管理员执行 → 请用『以系统管理员身分执行』开本程式")
        mobs = [m for m in self.nearby_mobs() if m[1] == want and m[0] <= 260] if allow_attack and not self.no_fight else []
        key = close_key()
        pid0 = st.platform.id if st.platform is not None else None
        pl_ = st.platform
        drop_gaps = [self.edge_gap(st, sd, pl_) for sd in ("left", "right")
                     if pl_ is not None and not self.edge_is_wall(pl_, sd)]
        if mobs and key and is_big_key(key) and drop_gaps and min(drop_gaps) < 2 * max(CAST_EDGE_SAFE, 60):
            # 12/02：靠近会掉下去的边缘还放龙咆哮（锁 2.3 秒）→ 270 定点 18 分钟掉了 9 次，多半是这样。
            # 改成往定点 / 平台里面跳过去，不在边缘放大招
            self.log(f"    x={st.x} 前面有怪挡路，但离边缘只有 {int(min(drop_gaps))}px → 不放大招，往{'右' if want == 'right' else '左'}跳过去")
            self.kb.press(want)
            time.sleep(0.03)
            self.kb.tap(KEY_JUMP, 0.10)
            try:
                self.wait_watch(0.5, None)
            finally:
                self.kb.release(want)
            return
        if mobs and key:
            self.log(f"    x={st.x} 前面有怪挡路，先打掉")
            self.face(want)
            for _ in range(2):
                if not control85.execute(self,key,STOP_EVENT):return
                # #65 打的时候也盯着位置：被撞下去就马上停，交给回定点
                if not self.wait_watch(SKILL2_INTERVAL if KEY_SKILL2 else ATTACK_INTERVAL, pid0):
                    return
            return
        pl = st.platform
        edge_m = max(WALK_SAFE_MARGIN, CAST_EDGE_SAFE + 10)
        inward = pl is not None and ((want == "right" and self.edge_gap(st, "left", pl) < self.edge_gap(st, "right", pl))
                                     or (want == "left" and self.edge_gap(st, "right", pl) < self.edge_gap(st, "left", pl)))
        if pl is not None and edge_m > 0 and not inward \
                and min(self.edge_gap(st, "left", pl), self.edge_gap(st, "right", pl)) < edge_m:
            # 离平台边缘近：跳一下再被怪撞就会掉下去 → 不跳，等一下再走
            log_throttled("nojump_edge", f"    x={st.x} 走不动，但离边缘不到 {edge_m}px，不跳（免得被撞下去），等一下再走",
                          every=5.0)
            self.kb.release(want)
            time.sleep(0.35)
            return
        self.log(f"    x={st.x} 走不动，往{'右' if want == 'right' else '左'}跳一下"
                 + ("（往平台里面跳，靠边也照跳）" if inward else ""))
        self.kb.press(want)
        time.sleep(0.03)
        self.kb.tap(KEY_JUMP, 0.10)
        try:
            self.wait_watch(0.45, None)                       # 跳的时候在空中是正常的：只等，不中断
        finally:
            self.kb.release(want)

    def _transfer25(self, direction, key, hold, before):
        from 地图与寻路.导航扩展 import Transfer
        try:
            if not self.kb.route_chord(direction,key,hold):
                return
            state=Transfer(time.monotonic(),before.pid)
            resumed=getattr(self,"resumed_t",None)
            while True:
                st=self.read()
                now=time.monotonic()
                if getattr(self,"resumed_t",None)!=resumed:break
                result=state.tick(now,getattr(self.per,"frame_captured_at",None) or now,st)
                if result!="wait":
                    if (result=="same" and direction=="down" and hold==.12 and DOWN_JUMP_RETRY
                            and before.ok and before.platform is not None and abs(st.y-before.y)<=3):
                        guard=vars(self).get('_drop_guard_g')
                        if guard:
                            from 地图与寻路.下跳验证 import confirmed
                            g,e,lo,hi=guard
                            if (STOP_EVENT.is_set() or not self._game_focused() or getattr(self,'paused',False)
                                    or not confirmed(g,e,st,getattr(self.per,'frame_captured_at',None),time.monotonic(),
                                                     lo,hi,getattr(self,'_bad_drop',{}).get((e.frm,e.to),()))):
                                break
                        self.kb.tap(key,.12)
                    break
                time.sleep(.008)
        finally:
            self.kb.release(direction)

    def down_jump(self):
        """↓+跳。按了之后高度没变（没跳下去），就再补按一次跳。"""
        guard=vars(self).get('_drop_guard_g')
        prior=getattr(self.per,'frame_captured_at',None) if guard else None
        before = self.read()
        if guard:
            from 地图与寻路.下跳验证 import confirmed
            g,e,lo,hi=guard
            bad=getattr(self,'_bad_drop',{}).get((e.frm,e.to),())
            last=self._drop_try[2]
            deadline=time.monotonic()+.14
            stable_g=False
            while True:
                stamp=getattr(self.per,'frame_captured_at',None)
                x=getattr(before,'x_raw',None)
                if x is None:x=before.x
                now=time.monotonic()
                if (STOP_EVENT.is_set() or not self._game_focused() or getattr(self,'paused',False)
                        or not confirmed(g,e,before,stamp,now,lo,hi,bad)):
                    break
                if prior is not None and stamp>prior and abs(x-last)<=8:
                    self._drop_try=(e.frm,e.to,x)
                    self._nav_takeoff=(x,before.y)
                    self._drop_start60=now
                    stable_g=True
                    break
                if now>=deadline:break
                if prior is None or stamp>prior:prior,last=stamp,x
                time.sleep(.012)
                before=self.read()
            if not stable_g:
                self._drop_try=self._nav_takeoff=None
                self._missed_window=True
                self.log('    下跳对位未确认：等待稳定新帧，未起跳')
                return
        if MODE=="platform" and PATROL_STYLE=="full" and hasattr(self.kb,"route_chord"):
            self._transfer25("down",KEY_JUMP,.12,before)
            return self.wait_stable(2.5)
        self.kb.press("down")
        time.sleep(0.06)
        self.kb.tap(KEY_JUMP, 0.12)
        time.sleep(0.25)
        st = self.read()
        if (DOWN_JUMP_RETRY and before.ok and st.ok and before.platform is not None
                and st.pid == before.pid and abs(st.y - before.y) <= 3
                and (not guard or (not STOP_EVENT.is_set() and self._game_focused()
                     and not getattr(self,'paused',False)
                     and confirmed(g,e,st,getattr(self.per,'frame_captured_at',None),
                                   time.monotonic(),lo,hi,bad)))):
            self.kb.tap(KEY_JUMP, 0.12)          # 补跳（↓ 还按着）
            time.sleep(0.25)
        self.kb.release("down")
        return self.wait_stable(2.5)

    def step_back_from_edge(self, plat, toward, min_gap=20):
        """停下来后如果离边缘太近（速度快会滑过头），往平台内侧退一小步。"""
        if plat is None:
            return
        self.kb.release_all()
        time.sleep(0.3)
        for _ in range(4):
            st = self.read()
            if st.platform is not plat:
                return
            gap = (st.x - plat.x_min) if toward == "left" else (plat.x_max - st.x)
            if gap >= min_gap:
                return
            self.log(f"    离边缘只剩 {gap}px，往内退一步")
            self.kb.tap("right" if toward == "left" else "left", 0.06)
            time.sleep(0.25)

    def jump_to_ladder(self, direction, ladder_x=None, *, verify=True, ladder=None):
        """跳上梯子／绳子：照『跳梯方式』设定选新版（按住）或旧版（点放）。成功率记在日志。"""
        self._missed_window=False
        self._air_hit85=self._reverse85=False
        self._rope_attempt85=None
        target_kw = {"ladder":ladder} if ladder is not None else {}
        if LADDER_JUMP_STYLE == "tap":
            ok = self._jump_to_ladder_tap(direction, ladder_x, **target_kw)
        elif LADDER_JUMP_STYLE == "hold":
            ok = self._jump_to_ladder_hold(direction, ladder_x, **target_kw)
        else:
            ok = self._jump_to_ladder_run(direction, ladder_x, **target_kw)
        if verify and not self._missed_window:
            if ok and ladder_x is not None and self.per.md.ladders:
                ladder = ladder or min(self.per.md.ladders, key=lambda item: abs(item.x - ladder_x))
                ok = self._verify_rope_climb(ladder, "up", getattr(self, "resumed_t", 0.0))
                if not ok:
                    self._run_try = None
            self._count_rope_jump(ok)
        return ok

    def _count_rope_jump(self, ok):
        n_ok, n_all = getattr(self, "_jl_stats", (0, 0))
        self._jl_stats = (n_ok + (1 if ok else 0), n_all + 1)
        if n_all + 1 >= 3 and (n_all + 1) % 5 == 0:
            self.log(f"    📊 跳梯成功率 {self._jl_stats[0]}/{self._jl_stats[1]}（以实际爬升为准）"
                     f"（{ {'tap': '点放', 'hold': '停下再跳'}.get(LADDER_JUMP_STYLE, '边走边跳') }模式）")

    RUN_ADJ_FILE = "跳梯学习.json"

    def _run_adj(self):
        d = getattr(self, "_run_adj_d", None)
        if d is None:
            try:
                with open(_layout.locate(self.RUN_ADJ_FILE), encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                d = {}
            if not d.get("_xhalf"):
                d = {"_xhalf": 1}                    # #50 修了小地图 X 偏差：以前为了抵消偏差学的值作废，重新学
            self._run_adj_d = d
        return d

    def _run_learn(self, ok):
        """平地中间助跑跳绳：没抓到就看落在哪——飞过头＝起跳点改近，不够远＝改远（每次 4px，最多 -24～+12）。"""
        t = getattr(self, "_run_try", None)
        self._run_try = None
        if not t or getattr(self,"_missed_window",False) or getattr(self,'_route_interrupted',False):
            return
        sample=getattr(self,'_rope_attempt85',None)
        if sample and not ok and sample.reason()!="窗内未确认抓绳":return
        key, lx, sign, takeoff = t
        journal=getattr(self,"journal",None)
        if journal:
            st=self.read() if ok else self.wait_stable(1.0)
            if getattr(self.per,'precision_active',False):
                if (not getattr(st,'scroll_trusted',True) or getattr(self.kb,'dry',False)
                        or (USE_HP_CHECK and (st.hp is None or self._route_hp is None or st.hp<self._route_hp-.01))
                        or getattr(self,'_route_launch_age',0)>.22 or (not ok and st.pid!=getattr(self,"_route_origin",None))):
                    return
            if key and journal.valid and st.ok and st.x is not None:
                k="抓绳/"+key
                over=(st.x-lx)*sign
                journal.learn.add(k,journal.learn.value(k,0)+(0 if ok else (-4 if over>8 else 4 if over<-8 else 0)),0,int(ok))
            return
        # Keep legacy calibration available only for explicitly enabled learning.
        from 数据与分析.学习记录 import settings
        if settings(_app_dir())[0]!="自动学习":return
        d = self._run_adj()
        if ok:
            return
        st = self.wait_stable(1.0)
        if not st.ok or st.x is None or st.on_ladder:
            return
        over = (st.x - lx) * sign
        old = float(d.get(key, 0.0))
        if over > 8:
            new = max(-24.0, old - 4)
            why = "飞过头"
        elif over < -8:
            new = min(12.0, old + 4)
            why = "不够远"
        else:
            return
        if new == old:
            return
        d[key] = new
        self.log(f"    📐 {key.split(':')[-1] == 'right' and '往右' or '往左'}跳绳{why}（落在离绳 {over:+.0f}px）→ "
                 f"这个方向起跳点改成离绳 {LADDER_RUN_TAKEOFF + new:.0f}px")
        try:
            with open(_layout.locate(self.RUN_ADJ_FILE), "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _verify_rope_climb(self, ladder, direction, resumed):
        """只用目标绳的新画面对比，确认按键后的爬升或下降。"""
        start = time.monotonic()
        deadline = start + 0.85 + (lag_now() if LAG_COMP else 0.0)
        sign = -1 if direction == "up" else 1
        baseline = baseline_at = None
        samples = 0
        prior_y = None
        last_frame = None
        confirmed = False
        self.kb.press(direction)
        try:
            while time.monotonic() < deadline:
                st = self.read()
                if getattr(self, "resumed_t", 0.0) != resumed:
                    return False
                captured = getattr(st,"position_time85",None) or getattr(self.per, "frame_captured_at", None)
                if captured is not None and (captured < start or (last_frame is not None and captured <= last_frame)):
                    time.sleep(0.02)
                    continue
                last_frame = captured
                if st.ok and st.on_ladder and st.ladder is not None and st.ladder.id == ladder.id and st.y is not None:
                    if prior_y is not None and (st.y-prior_y)*sign < -8:
                        baseline = None
                        samples = 0
                    samples += 1
                    if baseline is None:
                        baseline = st.y
                        baseline_at = captured if captured is not None else time.monotonic()
                    current_at = captured if captured is not None else time.monotonic()
                    supported = prior_y is not None and (prior_y-baseline)*sign >= 8
                    prior_y = st.y
                    if supported and samples >= 3 and current_at - baseline_at >= 0.12 and (st.y - baseline) * sign >= 16:
                        confirmed = True
                        self.log(f"    L{ladder.id} 爬升确认：沿目标方向移动 {abs(st.y-baseline):.0f}px")
                        return True
                else:
                    baseline = baseline_at = prior_y = None
                    samples = 0
                time.sleep(0.02)
        finally:
            if not confirmed:
                self.kb.release(direction)
        self.log(f"    L{ladder.id} 未确认持续爬升，重新对位（末段连续样本 {samples}，起点 {baseline}，末点 {prior_y}）")
        return False

    def _grab_or_jump(self, ladder, direction, st):
        """
        梯子底端在头上（要跳起来才抓得到，例如第3军营最下层）：改用『助跑斜跳＋按住上』，
        只要飞过梯子就抓得到，不用对得很准；原地垂直跳失败两次也会改用这招。
        梯子一路到地面（站着按上就抓得到）：照旧对准后按上。
        """
        self._run_try = None
        self._grab_run_attempt = False
        self._rope_attempt85=None
        self._missed_window = False
        resumed = getattr(self, "resumed_t", 0.0)
        origin = st.pid if st is not None else None
        side = ("left" if st.x > ladder.x else "right") if st is not None and st.x is not None else None
        retry_key = (self.per.md.id, origin, ladder.id, direction, side)
        ok=False
        self._hold_to_verify85=direction=="up"
        try:
            ok = self._grab_or_jump0(ladder, direction, st, retry_key)
        finally:
            self._hold_to_verify85=False
            if direction=="up" and not ok:
                self.kb.release(direction)
        if getattr(self, "resumed_t", 0.0) != resumed:
            self.kb.release(direction)
            return False
        if ok and direction in ("up", "down"):
            ok = self._verify_rope_climb(ladder, direction, resumed)
            if not ok:
                self._run_try = None  # 候选挂绳后的失败无法用落点反推起跳距离。
        if self._missed_window:
            return False
        if self._grab_run_attempt:
            self._count_rope_jump(ok)
            failures = getattr(self, "_run_fail", {})
            failures[retry_key] = 0 if ok else failures.get(retry_key, 0) + 1
            self._run_fail = failures
            if ok:
                for key in tuple(failures):
                    if key[:-1] == retry_key[:-1]:
                        failures.pop(key)
            if ok or failures.get(retry_key, 0) >= 4:
                self._vgrab_fail[retry_key[:-1]] = 0
        if direction == "up":
            try:
                self._run_learn(ok)
            except Exception:
                pass
        if ok:
            try:
                self._auto_ladder_tpl(ladder)
            except Exception as ex:
                self.log(f"    （自动存梯子模板失败：{ex}）")
        return ok

    def _yolo_climbing(self, since):
        """YOLO 在 since 之后看到主角色是『爬绳 / 爬梯』姿态（类别 主角色_中）→ 一定挂在梯子上。"""
        if not (MOB_BACKEND == "yolo" and PLAYER_BY_YOLO):
            return False
        det = getattr(self, "_mobdet", None)
        pos = getattr(getattr(self,"per",None),"last_state",None)
        if MODE == "platform" and not (pos and pos.ok and pos.on_ladder and getattr(pos,"scroll_trusted",True)):
            return False
        yv = yolo_player_view(det, 0.4)
        return bool(yv and yv.get("climbing") and getattr(det, "last_t", 0.0) > since)

    def _confirm_ladder(self, window=0.3):
        """小地图只看得出『人在梯子的位置、脚下没平台』——跳起来经过梯子时也会这样。
        真的抓住：这段时间一直在梯子上，而且高度没有往下掉（往下掉 > 6px 就是还在空中）。
        YOLO 看到爬绳姿态就直接算抓到。"""
        t0 = time.time()
        if self._yolo_climbing(t0 - 0.05):
            return True
        ys = []
        while time.time() - t0 < window:
            st = self.read()
            if not st.on_ladder or st.y is None:
                return False
            ys.append(st.y)
            time.sleep(0.03)
        return len(ys) >= 2 and ys[-1] - min(ys) <= 4

    def _auto_ladder_tpl(self, ladder):
        """抓上梯子/绳子的那一刻，梯子就在角色正中间：把头顶上方那一段切下来，当这条梯子的专用模板（#28）。
        这条已经有模板（地图包或手动框的）就不动。"""
        if not AUTO_LADDER_TPL:
            return
        lf = getattr(self, "ladder_finder", None)
        if lf is None or ladder.id in lf.map_tpls:
            return
        if not self._confirm_ladder(0.3):                  # 真的挂在梯子上（不是跳起来经过）才切
            return
        st = self.read()
        if not st.on_ladder or st.y is None or st.y - ladder.y1 < 220:
            return                                         # 头顶上面绳子不够长，切不到
        frame = self.per.frame
        if frame is None:
            return
        p = None
        fn = getattr(lf, "player_fn", None)
        if fn is not None:
            try:
                p = fn()
            except Exception:
                p = None
        if not p or not p.get("found"):
            p = lf.player.detect(frame)
        if not p or not p.get("found"):
            return
        px, fy = int(p["center"][0]), int(p["feet"][1])
        H, W = frame.shape[:2]
        x0, x1, y0, y1 = px - 26, px + 26, fy - 200, fy - 110
        if x0 < 0 or x1 > W or y0 < 0:
            return
        g = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        # 检查真的切到梯子 / 绳子：直线条（水平亮度变化）要集中在中间附近、上下每一段都有（不是砖墙或别人的角色）
        E = np.abs(cv2.Sobel(g.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3))
        col = E.mean(axis=0)
        mid = col[10:-10] if ladder.is_ladder else col[16:-16]
        j = int(np.argmax(col))
        strong = [i for i in range(len(col)) if col[i] > 0.5 * col[j]]
        rails = (max(strong) - min(strong) >= 20) if ladder.is_ladder else True     # 梯子要看得到左右两根直杆
        if float(mid.max()) < 3.0 * float(np.median(col)) or float(mid.max()) < 40 or not rails:
            self.log(f"    （L{ladder.id} 自动模板没切到直的梯子 / 绳子，不存）")
            return
        rows_ok = sum(1 for k in range(3) if float(E[k * 30:(k + 1) * 30, max(0, j - 3):j + 4].mean()) > 0.25 * float(col[j]))
        if rows_ok < 3:                                    # 直线条不是一路到底（中间被挡住 / 只是一小块亮边）
            self.log(f"    （L{ladder.id} 自动模板被挡住，不存）")
            return
        os.makedirs(_layout.locate("ladders"), exist_ok=True)
        from 视觉识别.梯子模板 import ladder_filename
        fn_ = _layout.locate(os.path.join("ladders", ladder_filename(self.per.md.id, ladder.id, ladder.is_ladder)))
        if os.path.exists(_layout.locate(fn_)):
            return
        cv2.imencode(".png", g)[1].tofile(fn_)
        lf.map_tpls[ladder.id] = g
        self.log(f"    🪜 自动存了 L{ladder.id}（{'梯子' if ladder.is_ladder else '绳子'}）的模板，之后对位用它")

    def _wall_side(self, ladder, st):
        """梯子所在平台有一头是『墙』（地图最边缘，走过去会被挡住，不会掉下去），而且离梯子 40～170px：
        回传 (墙的 x, 从墙往梯子的方向)，没有回传 None。"""
        pl = st.platform if st is not None else None
        if pl is None or not (pl.x_min - 4 <= ladder.x <= pl.x_max + 4):
            return None
        plats = self.per.md.platforms
        xs_min, xs_max = min(p.x_min for p in plats), max(p.x_max for p in plats)
        best = None
        for end, is_edge, d in ((pl.x_min, pl.x_min <= xs_min + 2, "right"), (pl.x_max, pl.x_max >= xs_max - 2, "left")):
            dist = abs(ladder.x - end)
            if is_edge and 40 <= dist <= 170 and (best is None or dist < best[2]):
                best = (end, d, dist)
        return (best[0], best[1]) if best else None

    def _wall_jump_grab(self, ladder, st):
        """贴墙起跳（使用者的做法，军营这类梯子靠墙的图很好用）：走到墙边顶住（位置一定准），
        按住上＋往梯子方向，起跳，空中一直按上抓。"""
        ws = self._wall_side(ladder, st)
        if ws is None:
            return None
        wall_x, d = ws
        md=self.per.md
        sign=1 if d=="right" else -1
        target=ladder.x+self.ladder_corr(ladder.id)
        if not any(w.lo<=(target-wall_x)*sign<=w.hi for w in
                   rope85.windows(physics(md),st.platform,ladder,sign,platforms=md.platforms,
                                  walls=rope85.walls_of(md),target=target)):
            return None
        back = "left" if d == "right" else "right"
        pl = st.platform
        self.walk_to_x(wall_x + (8 if d == "right" else -8), tol=10, stay_on=pl.id, timeout=4)
        self.kb.press(back)                                   # 往墙顶一下，确定贴到墙
        time.sleep(0.25)
        self.kb.release(back)
        time.sleep(0.08)
        start = self.read()
        if start.platform is None or start.pid != pl.id:
            return False
        if not self._still_rope_ready85(start,ladder,sign,pl.id):return False
        self.log(f"    贴墙起跳抓 L{ladder.id}（墙 x={int(wall_x)}，离梯子 {abs(ladder.x - wall_x):.0f}px）")
        self.kb.press("up")
        self.kb.press(d)
        time.sleep(0.03)
        self._nav_takeoff = (start.x, start.y)
        jumped_at = time.monotonic()
        self.kb.tap(KEY_JUMP, 0.08)
        try:
            ok = self._air_grab(d, jumped_at, ladder_id=ladder.id)
        finally:
            self.kb.release(d)
            self.kb.release("up")
        if not ok:
            self.wait_stable(1.2)
        return ok

    def _grab_or_jump0(self, ladder, direction, st, retry_key):
        if direction == "up" and WALL_JUMP_GRAB:
            wf = getattr(self, "_wall_fail", {})
            if wf.get(ladder.id, 0) < 2 and self._wall_side(ladder, st) is not None:
                ok = self._wall_jump_grab(ladder, st)
                if ok is not None:
                    wf[ladder.id] = 0 if ok else wf.get(ladder.id, 0) + 1
                    self._wall_fail = wf
                    if ok:
                        return True
                    st = self.read()
        # 低绳优先原地抓，悬空绳先算起跳窗口。平地助跑不能增加起跳高度。
        above = False
        feet = st.y if st is not None and st.y is not None else 0
        if direction == "up" and st is not None and st.ok and st.y is not None:
            feet = st.y
            try:
                if st.platform is not None:
                    feet = st.platform.surface_y_at(st.x)
            except Exception:
                pass
            if st.platform is not None and st.platform.x_min-4<=ladder.x<=st.platform.x_max+4:
                feet=st.platform.surface_y_at(max(st.platform.x_min,min(st.platform.x_max,ladder.x)))
            above = ladder.y2 < feet - 20
        fails = getattr(self, "_vgrab_fail", {})
        rf = getattr(self, "_run_fail", {})
        low = above and feet - ladder.y2 <= 0.7 * physics()["height"]     # 绳底原地跳摸得到
        attempts = rf.get(retry_key, 0)
        if MODE == "platform" and PATROL_STYLE == "full":
            attempts = sum(count for key, count in rf.items() if key[:-1] == retry_key[:-1])
        if MODE=="platform" and PATROL_STYLE=="full" and getattr(self,"_reposition_n",0)>=2:
            attempts=max(2,attempts)
        early85=(above and low and not fails.get(retry_key[:-1],0)
                 and rope85.low_start85(physics(self.per.md),st.platform,ladder,st.x))
        if above and low and (early85 or attempts >= 2) and fails.get(retry_key[:-1], 0) < 2:
            # 低绳首次按几何条件选原地抓，失败后仍可回到助跑方案。
            self.log("    低绳可达，优先对位原地抓" if early85 else "    斜跳未确认，改原地抓")
            ok = self.grab_ladder(ladder.x, direction, ladder=ladder)
            static_key = retry_key[:-1]
            fails[static_key] = 0 if ok else fails.get(static_key, 0) + 1
            if ok:
                for key in tuple(rf):
                    if key[:-1] == static_key:
                        rf.pop(key)
            self._vgrab_fail, self._run_fail = fails, rf
            return ok
        if above or fails.get(retry_key, 0) >= 2:
            corr = self.ladder_corr(ladder.id)
            side = "right" if (st.x or 0) < ladder.x + corr else "left"
            if direction=="up" and st and st.ok and st.platform is not None:
                md=self.per.md
                ph=physics(md)
                choices=rope85.approaches(ph,st.platform,ladder,platforms=md.platforms,
                         walls=rope85.walls_of(md),preferred=LADDER_RUN_TAKEOFF,target=ladder.x+corr)
                launch=rope85.select(choices,st.x)
                if launch:
                    side="right" if launch.window.side>0 else "left"
                elif rope85.upright(ph,st.platform.surface_y_at(ladder.x),ladder):
                    return self.grab_ladder(ladder.x,direction,ladder=ladder)
                else:
                    self._missed_window=True
                    self.log(f"    L{ladder.id} 没有可用起跳区间，重新规划")
                    return False
            self._grab_run_attempt = True
            self._vgrab_fail = fails
            return self.jump_to_ladder(side, ladder_x=ladder.x, verify=False, ladder=ladder)
        ok = self.grab_ladder(ladder.x, direction, ladder=ladder)
        fails[retry_key] = 0 if ok else fails.get(retry_key, 0) + 1
        self._vgrab_fail = fails
        return ok

    def _ladder_dx(self, ladder_x, lad=None):
        """
        角色到梯子的水平距离（梯子 - 角色，px）：
        先用主画面梯子模板（准到 1px）；找不到才用小地图（一格 16px）＋这条梯子的校正值。
        """
        st = self.read()
        corr = self.ladder_corr(lad.id) if lad is not None else 0.0
        mm_dx = (ladder_x + corr - st.x) if st.ok and st.x is not None else None
        try:
            dx = self.ladder_finder.offset(self.per.frame, expected_dx=mm_dx,
                                           ladder_id=lad.id if lad else None, region="above")
        except Exception:
            dx = None
        if dx is not None and (mm_dx is None or abs(dx - mm_dx) < 60):
            return dx, "画面"
        return mm_dx, "小地图"

    def _air_grab(self, direction, jumped_at, t_limit=1.6, *, ladder_id=None, departing_ladder_id=None):
        """已经起跳：方向键按着、空中一直按上，直到真的抓住（高度不再往下掉）或落地。回传有没有抓到。"""
        stop_evt = threading.Event()
        th = threading.Thread(target=self._up_pulser, args=(stop_evt,), daemon=True)
        th.start()
        t0 = time.time()
        grab_t = grab_y = grab_id = None
        seen_frame = None
        resumed = getattr(self, "resumed_t", 0.0)
        try:
            while time.time() - t0 < t_limit:
                st = self.read()
                if getattr(self, "resumed_t", 0.0) != resumed:
                    return False
                frame_at = getattr(st,"position_time85",None) or getattr(self.per, "frame_captured_at", None)
                if frame_at is not None and ((seen_frame is not None and frame_at<=seen_frame) or frame_at < jumped_at):
                    time.sleep(0.02)
                    continue
                seen_frame = frame_at
                before=getattr(self,"_route_hp",None)
                hp=getattr(st,"hp",None)
                if (USE_HP_CHECK and st.ok and getattr(st,"bars_valid",False)
                        and before is not None and hp is not None and hp<before-.01):
                    self._air_hit85=True
                if time.monotonic() - jumped_at < 0.15:               # #54：起跳 150ms 内不判断（低绳子容易一起跳就误判抓到）
                    time.sleep(0.02)
                    continue
                rope_id = st.ladder.id if st.on_ladder and st.ladder is not None else None
                if rope_id is not None and rope_id == departing_ladder_id:
                    grab_t = None
                    continue
                if rope_id is not None and rope_id == ladder_id and abs(st.x - st.ladder.x) <= 16:
                    self.kb.release(direction)
                if rope_id is not None and self._yolo_climbing(t0):
                    self.log(f"    初步识别挂绳 L{rope_id}：X={st.x} Y={st.y}（主画面爬绳）")
                    return ladder_id is None or ladder_id == rope_id
                if rope_id is not None and st.y is not None:
                    # 照原本（军3 跳得很好的版本）：在梯子上 0.15 秒、高度没往下掉超过 10px 就算抓到；
                    # 之后还会往上爬一小段确认，爬不动才当作没抓到
                    if grab_t is None or grab_id != rope_id:
                        grab_t, grab_y, grab_id = time.time(), st.y, rope_id
                    elif time.time() - grab_t >= 0.15:
                        if st.y - grab_y <= 10:
                            self.log(f"    初步识别挂绳 L{rope_id}：X={st.x} Y={st.y}（连续位置确认）")
                            return ladder_id is None or ladder_id == rope_id
                        grab_t, grab_y = time.time(), st.y
                else:
                    grab_t = None
                if st.platform is not None and time.time() - t0 > 0.3:
                    self.log(f"    抓绳失败：未确认目标绳，已落到 P{st.pid}")
                    return False
            self.log("    抓绳失败：空中确认超时")
            return False
        finally:
            stop_evt.set()
            th.join(0.3)
            self.kb.release(direction)

    def _rope_ready85(self,st,launch,dist,pid):
        now=time.monotonic()
        t=getattr(st,'position_time85',None) or getattr(self.per,'frame_captured_at',None)
        self._route_launch_age=now-t if t else float('inf')
        if (not st.ok or st.pid!=pid or st.on_ladder or not getattr(st,'scroll_trusted',True)
                or not 0<=self._route_launch_age<=.22 or not same_observation85(self.per,st,t)):
            self.log("    抓绳取消，起跳定位已失效")
        elif launch is None or not launch.window.lo<=dist<=launch.window.hi:
            self.log("    抓绳取消，当前位置不在起跳区间")
        else:
            return True
        self._missed_window=True
        return False

    def _still_rope_ready85(self,st,lad,sign,pid):
        md=self.per.md
        if not st.ok or st.platform is None or lad is None or st.x is None:
            self._missed_window=True
            return False
        target=lad.x+self.ladder_corr(lad.id)
        dist=(target-st.x)*sign
        launch=rope85.plan(physics(md),st.platform,lad,sign,platforms=md.platforms,
                           walls=rope85.walls_of(md),preferred=dist,target=target)
        self._rope_attempt85=rope85.Attempt(launch.window.lo,launch.window.hi,dist,dist,0) if launch else None
        if not self._rope_ready85(st,launch,dist,pid):return False
        self._nav_takeoff=(st.x,st.y)
        return True

    def _launch85(self,md,pl,lad,sign,target,preferred):
        ph=dict(physics(md))
        if not is_jq_map(md):
            ph["walk"]=self._walk60()
        lag=self._route_lag()
        launch=rope85.plan(ph,pl,lad,sign,walls=rope85.walls_of(md),platforms=md.platforms,
                           target=target,preferred=preferred,lag=lag)
        return ph,lag,launch

    def _jump_to_ladder_run(self, direction, ladder_x=None, *, ladder=None):
        """
        边走边跳（预设）：不在平台边缘停下来，一路往梯子走，走到起跳点就直接带着速度起跳，
        空中按住上抓梯子。停在边缘等的那一下最容易被怪撞下去，这样连贯又快。
          起跳点由绳高、平台斜率、角色速度和遮挡共同限制；设置的距离仅作为偏好。
          已经比起跳点更靠近梯子：先往回走一段再跑
        """
        md = self.per.md
        lad = ladder or rope85.by_x(md.ladders, ladder_x)
        if lad is None:
            self._missed_window=True
            return False
        if ladder_x is None and lad is not None:
            ladder_x = lad.x
        st = self.read()
        if not st.ok or st.platform is None or st.on_ladder or st.x is None:
            return st.ok and st.on_ladder and getattr(st.ladder,'id',None)==lad.id
        pl = st.platform
        sign = 1 if direction == "right" else -1
        lx = ladder_x + (self.ladder_corr(lad.id) if lad is not None else 0.0)
        takeoff = float(LADDER_RUN_TAKEOFF)             # 照原本（军3 跳得很好的版本）
        edge = pl.x_max if sign > 0 else pl.x_min
        self._run_try = None
        learn_key = None
        if lad is not None and (edge - lx) * sign > 120:
            # 平台内的绳子按绳号和方向分别校正起跳距离。
            learn_key = f"{md.id}:L{lad.id}:{direction}"
            journal=getattr(self,"journal",None)
            if journal:
                if getattr(self.per,'precision_active',False):
                    learn_key+=f":P{pl.id}"
                adj=journal.learn.value("抓绳/"+learn_key,0)
                takeoff+=adj
                if getattr(self.per,'precision_active',False):self._route_adjust=adj
            else:
                from 数据与分析.学习记录 import settings
                if settings(_app_dir())[0]=="自动学习":
                    takeoff += float(self._run_adj().get(learn_key, 0.0))
        dist = (lx - st.x) * sign
        approach = takeoff + 60
        if dist > approach + 90:
            # 长平台先走到助跑区，抓绳动作的计时从走近后开始。
            near_x = min(max(lx - sign * approach, pl.x_min + 10), pl.x_max - 10)
            timeout = abs(near_x - st.x) / max(60.0, physics(md)["walk"]) + 4.0
            self.log(f"    离绳 {dist:.0f}px，先走到助跑区 x≈{near_x:.0f}")
            reached = self.walk_to_x(near_x, tol=20, stay_on=pl.id, timeout=timeout)
            st = self.read()
            if st.on_ladder:
                return st.ok and getattr(st.ladder,"id",None)==lad.id
            if not reached or not st.ok or st.pid != pl.id or st.x is None:
                self._missed_window=bool(st.ok and st.pid==pl.id and MODE=="platform" and PATROL_STYLE=="full")
                from 数据与分析.证据复盘 import record as _record_review85
                _nav46(self,"重规划",getattr(self,"_action46",None),reason="未到助跑区",ladder=lad.id)
                _record_review85(getattr(self,"journal",None),"重规划",reason="未到助跑区",target=str(lad.id))
                self.log("    没到助跑区，重新规划抓绳路线")
                return False
            dist = (lx - st.x) * sign
        retry=max(getattr(self,"_route_retry60",0),getattr(self,"_reposition_n",0))
        preferred=motion60.retry_distance(takeoff,retry)
        planned_x=lx
        ph,lag,launch=self._launch85(md,pl,lad,sign,lx,preferred)
        if launch is None:
            self._missed_window=True
            self._no_launch85=True
            self.log(f"    P{pl.id} 到 L{lad.id} 无可用起跳区间")
            return False
        takeoff=launch.distance
        if dist < max(takeoff*.6,launch.window.lo+12):
            back = min(max(lx - sign * (takeoff + 30), pl.x_min + 10), pl.x_max - 10)   # 不退出这个平台
            if abs(back - st.x) > 10:
                self.walk_to_x(back, tol=12, stay_on=pl.id, timeout=2.5)
        start = self.read()
        full_patrol = MODE == "platform" and PATROL_STYLE == "full"
        if not start.ok or start.x is None or start.pid != pl.id:
            return False
        # 退回助跑后必须重新计算，避免沿用退步前的距离。
        if full_patrol and lad and getattr(self.per,'precision_active',False) and abs(lx-start.x)<175:
            expected=lx-start.x
            try:
                dx=self.ladder_finder.offset(self.per.frame,expected_dx=expected,search_px=32,ladder_id=lad.id,region="above")
            except (ValueError,cv2.error,AttributeError):
                dx=None
            age=time.monotonic()-(getattr(self.per,'frame_captured_at',None) or time.monotonic())
            if dx is not None and age<=.16 and abs(dx-expected)<=22 and dx*sign>0:
                shift=max(-10,min(10,(dx-expected)*.65))
                lx+=shift
                self.log(f"    主画面对绳 L{lad.id} 偏差{dx-expected:+.0f}px，本次修正{shift:+.0f}px")
        start_inside = (lx - start.x) * sign < takeoff
        if lx!=planned_x:
            ph,lag,launch=self._launch85(md,pl,lad,sign,lx,preferred)
            if launch is None:
                self._no_launch85=True
                self._missed_window=True
                return False
            takeoff=launch.distance
            start_inside=(lx-start.x)*sign<takeoff
        min_takeoff=launch.window.lo
        if (lx - start.x) * sign < min_takeoff:
            self._missed_window=True
            self.log("    抓绳助跑距离仍不足，松键重新对位")
            return False
        last_speed=None
        speed_sample=start
        t0 = time.time()
        jumped = False
        try:
            self.kb.press("up")
            self.kb.press(direction)
            while time.time() - t0 < 4.0:
                st = self.read()
                if st.on_ladder:
                    break
                if not st.ok or st.x is None or st.platform is None or st.pid != pl.id:
                    self.kb.release(direction)
                    self.kb.release("up")
                    return False                         # 掉下去了／被撞走：交给寻路重新规划
                xe = getattr(st, "x_eff", st.x)          # #51：双机延迟补偿后的位置
                dist = (lx - xe) * sign
                to_edge = (edge - xe) * sign
                if st.platform is not None and abs(edge - (st.platform.x_max if sign > 0 else st.platform.x_min)) <= 4:
                    g_ = self.edge_gap(st, "right" if sign > 0 else "left")       # #47 主画面量离边缘
                    if g_ is not None:
                        to_edge = g_ - (xe - st.x) * sign
                observed=getattr(st,"x_raw",None)
                if observed is not None:
                    dist=patrol_rope_distance((lx-observed)*sign,dist,ph["walk"],lag)
                measured=rope85.observed_speed(speed_sample,st,sign)
                if measured is not None:
                    speed_sample=st
                    last_speed=measured
                sample=rope85.Attempt(min_takeoff,launch.window.hi,dist,
                            (lx-observed)*sign if observed is not None else (lx-st.x)*sign,
                            ph["walk"],last_speed)
                self._rope_attempt85=sample
                if dist < min_takeoff:
                    self.kb.release(direction)
                    self.kb.release("up")
                    self._missed_window = True
                    self.log(f"    抓绳起跳窗已过（离绳 {dist:.0f}px），重新对位")
                    return False
                run_ready = not start_inside or time.time() - t0 >= 0.15 or to_edge <= 14
                if start_inside and dist <= min_takeoff + 22 and time.time()-t0 >= .055:
                    run_ready=True
                if (dist <= takeoff or to_edge <= 14) and run_ready:
                    if not rope85.launch_speed85(last_speed,ph["walk"]):
                        if to_edge>24 and dist>min_takeoff+18 and time.time()-t0<.35:
                            time.sleep(.01)
                            continue
                        self._missed_window=True
                        self.log("    抓绳取消，助跑速度或方向不稳定")
                        break
                    if not self._rope_ready85(st,launch,dist,pl.id):
                        break
                    self._nav_takeoff = (st.x, st.y)
                    jumped_at = time.monotonic()
                    self.kb.tap(KEY_JUMP, 0.06)         # 带着走路速度起跳，方向键不放（至少跑 0.15 秒有速度）
                    if learn_key is not None:
                        self._run_try = (learn_key, lx, sign, takeoff)
                    jumped = True
                    break
            if not jumped:
                self.kb.release(direction)
                self.kb.release("up")
                final=self.read()
                return final.ok and final.on_ladder and getattr(final.ladder,"id",None)==lad.id
            self.log(f"    L{lad.id} 起跳窗 {sample.lo}～{sample.hi}px，观测 {sample.observed:.1f}px，补偿后 {dist:.1f}px，离边 {to_edge:.1f}px")
            ok = self._air_grab(direction, jumped_at, ladder_id=lad.id if lad else None)
        except BaseException:
            self.kb.release(direction)
            self.kb.release("up")
            raise
        if ok:
            self.kb.press("up")  # 交给爬升确认，避免横向松键后继续滑过绳子。
            return True
        self.kb.release("up")
        st = self.wait_stable(1.5)
        if st.ok and st.pid==pl.id and getattr(st,"scroll_trusted",True) and self._nav_takeoff:
            self._reverse85=flow85.displaced(self._nav_takeoff[0],st.x,direction,
                                            md.world_w/max(1,md.canvas_w))
        if getattr(self,"_reverse85",False) or getattr(self,"_air_hit85",False):
            self._run_try=None
        where = "原平台" if st.pid == pl.id else (f"P{st.pid}" if st.platform else "空中/梯子")
        self.log(f"    跳梯没抓到：落在 {where} x={st.x}（梯子 x≈{lx:.0f}）")
        # 梯子下面有怪（多半是被撞开 / 被挡住）：失败后才清一下，平常不清（定点也适用）
        if st.platform is not None and time.time() - getattr(self, "_jl_clear_t", 0) > 8:
            near = [m for m in (self.mobs_rel() or []) if abs(st.x + m[0] - lx) <= 100 and abs(m[1]) <= 40]
            if near:
                self._jl_clear_t = time.time()
                self._clear_blockers()
        return False

    def _up_pulser(self, stop_evt):
        """首次交绳窗口保持上键连续，之后允许补按。"""
        try:
            while not stop_evt.is_set():
                self.kb.press("up")
                if stop_evt.wait(.68):
                    break
                self.kb.release("up")
                if stop_evt.wait(.012):break
        finally:
            self.kb.release("up")

    def _jump_to_ladder_hold(self, direction, ladder_x=None, *, ladder=None):
        """
        新版跳梯：
          1. 停稳，用主画面量出到梯子的准确距离（不准就用小地图＋校正）
          2. 太远（超过一次跳得到的距离）就先往前走近；太近就往后退一点，留一段助跑
          3. 方向键＋跳，『上』在空中一直按住（加脉冲），方向键一路按到抓到或落地
             → 只要飞过梯子的位置就会抓住；宁可跳过头落在对面平台，也不要不够远掉进中间的缝
        """
        md = self.per.md
        lad = ladder or rope85.by_x(md.ladders, ladder_x)
        if lad is None:
            self._missed_window=True
            return False
        if ladder_x is None and lad is not None:
            ladder_x = lad.x
        self.kb.release_all()
        time.sleep(0.3)
        before = self.read()
        if before.platform is None or before.on_ladder:
            self.log("    起跳前已经不在平台上（可能滑下去了），取消这次跳梯")
            return before.on_ladder
        sign = 1 if direction == "right" else -1
        dx, src = self._ladder_dx(ladder_x, lad)
        reach = JUMP_LADDER_REACH                       # 原地起跳一路按方向键，大约能飞多远
        if dx is not None:
            dist = dx * sign                            # 往跳的方向还有多远（负的＝已经过头）
            if dist > reach:                            # 太远：先走近，但不能走出平台
                pl = before.platform
                want = (ladder_x - sign * (reach * 0.8))
                lim_lo, lim_hi = pl.x_min + 6, pl.x_max - 6
                tx = min(max(want, lim_lo), lim_hi)
                if abs(tx - before.x) > 8:
                    self.walk_to_x(tx, tol=8, stay_on=pl.id, timeout=3)
                    self.kb.release_all()
                    time.sleep(0.25)
                    dx, src = self._ladder_dx(ladder_x, lad)
                    dist = dx * sign if dx is not None else dist
            elif dist < 30:                             # 太贴近梯子：往后退到 45px 左右，留一段助跑
                pl = before.platform
                tx = min(max(ladder_x - sign * 45, pl.x_min + 6), pl.x_max - 6)
                if abs(tx - before.x) > 8:
                    self.walk_to_x(tx, tol=8, stay_on=pl.id, timeout=2)
                    self.kb.release_all()
                    time.sleep(0.25)
            self.log(f"    跳梯：离梯子 {dist:+.0f}px（{src}量的），按住方向＋上")
        start = self.read()
        if not self._still_rope_ready85(start,lad,sign,before.pid):return False
        stop_evt = threading.Event()
        self.kb.press(direction)
        time.sleep(0.03)
        self.kb.tap(KEY_JUMP, 0.06)
        th = threading.Thread(target=self._up_pulser, args=(stop_evt,), daemon=True)
        th.start()
        t0 = time.time()
        grabbed = False
        grab_t = grab_y = None
        try:
            while time.time() - t0 < 1.6:
                st = self.read()
                if st.on_ladder and st.y is not None:
                    # 小地图只知道『人在梯子那一条上』，空中飞过、往下掉也会这样显示；
                    # 连续 0.15 秒高度没有往下掉才算真的抓住，不然继续按着上
                    if grab_t is None:
                        grab_t, grab_y = time.time(), st.y
                    elif time.time() - grab_t >= 0.15:
                        if st.y - grab_y <= 10:
                            grabbed = True
                            break
                        grab_t, grab_y = time.time(), st.y   # 还在往下掉：重新计时
                else:
                    grab_t = None
                if st.platform is not None and time.time() - t0 > 0.3:
                    break                                # 落地了
        finally:
            stop_evt.set()
            th.join(0.3)
            self.kb.release(direction)
        if grabbed:
            self.kb.release("up")
            return True
        st = self.wait_stable(1.5)
        where = "原平台" if st.pid == start.pid else (f"P{st.pid}" if st.platform else "空中/梯子")
        self.log(f"    跳梯没抓到：落在 {where} x={st.x}（起跳 x={start.x}，梯子 x={ladder_x}）")
        return False

    def _jump_to_ladder_tap(self, direction, ladder_x=None, *, ladder=None):
        """
        从平台边缘跳上梯子：
          1. 先完全停下来（带着跑步速度起跳会直接飞过梯子）
          2. 原地起跳，方向键只按 LADDER_JUMP_HOLD 秒
          3. 空中连续快速点「上」（游戏要『按下上』的瞬间碰到梯子才会抓）
        没抓到就依落点自动调整方向键时间。
        """
        global LADDER_JUMP_HOLD, LADDER_JUMP_SCALE
        self.kb.release_all()
        time.sleep(0.35)                                    # 停稳
        before = self.read()
        if ladder_x is None:
            ladder_x = self.per.md.ladders[0].x
        if before.platform is None or before.on_ladder:
            self.log("    起跳前已经不在平台上（可能滑下去了），取消这次跳梯")
            return before.on_ladder
        lad=ladder or rope85.by_x(self.per.md.ladders,ladder_x)
        if not self._still_rope_ready85(before,lad,1 if direction=="right" else -1,before.pid):return False
        if AUTO_PHYSICS:
            # 方向键按的时间 ≈ 到梯子的距离 / 走路速度（再乘上自动学习的修正倍率）
            dist = abs(before.x - ladder_x)
            hold = min(0.6, max(0.03, dist / self._walk60() * LADDER_JUMP_SCALE))
        else:
            hold = LADDER_JUMP_HOLD
        self.kb.press(direction)
        time.sleep(0.02)
        self.kb.tap(KEY_JUMP, 0.06)
        t0 = time.time()
        released = False
        grabbed = False
        while time.time() - t0 < 1.0:
            if not released and time.time() - t0 >= hold:
                self.kb.release(direction)
                released = True
            self.kb.tap("up", 0.035)                         # 连续点上
            time.sleep(0.015)
            st = self.read()
            if st.on_ladder:
                grabbed = True
                break
            if st.platform is not None and time.time() - t0 > 0.3:
                break                                        # 已经落地
        if not released:
            self.kb.release(direction)
        if grabbed:
            self.kb.release("up")
            return True
        st = self.wait_stable(1.5)
        self.log(f"    跳梯落点 x={st.x}（起跳 x={before.x}，梯子 x={ladder_x}），方向键 {hold:.2f}s")
        # 没抓到：判断是跳过头还是不够远，自动调整
        short = st.platform is not None and st.pid == before.pid
        over = st.ok and not short and ((direction == "left" and st.x < ladder_x - 20) or
                                        (direction == "right" and st.x > ladder_x + 20))
        if (short or over) and getattr(getattr(getattr(self,'journal',None),'learn',None),'mode',None)=='自动学习':
            if AUTO_PHYSICS:
                LADDER_JUMP_SCALE = min(2.0, LADDER_JUMP_SCALE * 1.15) if short else max(0.2, LADDER_JUMP_SCALE * 0.85)
                self.log(f"    跳梯{'不够远' if short else '跳过头'} → 修正倍率 {LADDER_JUMP_SCALE:.2f}")
            else:
                LADDER_JUMP_HOLD = min(0.6, LADDER_JUMP_HOLD + 0.03) if short else max(0.02, LADDER_JUMP_HOLD - 0.03)
                self.log(f"    跳梯{'不够远' if short else '跳过头'} → 方向键时间 {LADDER_JUMP_HOLD:.2f}s")
        return False

    def _align_tol(self, src_pid, dst_pid, normal):
        """#54：窄平台跳窄平台 → 精细（6px）；落点宽 → 放宽（24px），不浪费时间对位。"""
        if not NARROW_RULES:
            return normal
        pl = {p.id: p for p in self.per.md.platforms}
        a, b = pl.get(src_pid), pl.get(dst_pid)
        if MODE=="platform" and PATROL_STYLE=="full":
            from 地图与寻路.导航扩展 import tolerance
            return tolerance(a,b,normal)
        if is_short(a) and is_short(b):
            return 6
        if b is not None and not is_short(b):
            return max(normal, 24)
        return normal

    def jump_across(self, edge_x, direction, target_id, *, raw_edge=None):
        """同一层左右平台：先退到助跑点，跑到边缘起跳，方向键一路按到落地。"""
        back = -1 if direction == "right" else 1
        start = self.read()
        goal25=edge_x + back * CROSS_RUNUP
        if raw_edge is not None and NARROW_RULES:
            from 地图与寻路.导航扩展 import runup
            goal25=runup(getattr(start,"platform",None),goal25)
        if raw_edge is not None and getattr(self,'_patrolling60',False):
            expected=getattr(self,'_step_from63',None)
            if expected is not None and (not start.ok or start.on_ladder or start.pid!=expected):
                self.kb.release(direction)
                return start
        fast63=platform63.step_jump(self.per.md,start,target_id,direction,raw_edge)
        lined = fast63 or self.walk_to_x(goal25, tol=self._align_tol(start.pid, target_id, 16),
                               stay_on=start.pid, keep_dir=direction)
        if raw_edge is not None and (not lined or start.pid is None):
            self.kb.release(direction)
            return self.wait_stable(0.6)
        tgt = next((p for p in self.per.md.platforms if p.id == target_id), None)
        held_dir = True
        self.kb.press(direction)
        t0 = time.time()
        jumped = False
        try:
            while time.time() - t0 < 4.0:
                if fast63 and not jumped and time.time()-t0>.65:break
                st = self.read()
                xe = getattr(st, "x_eff", st.x)             # #51 延迟补偿
                at_takeoff = False
                if not jumped and raw_edge is not None:
                    raw = getattr(st, "x_raw", st.x)
                    if (not st.ok or raw is None or not getattr(st, "scroll_trusted", True)
                            or st.pid != start.pid or st.on_ladder):
                        break
                    from_edge = (raw_edge - raw) * (-back)
                    if from_edge < -4:
                        break
                    journal=getattr(self,"journal",None)
                    if journal and getattr(self.per,"precision_active",False):
                        self._route_adjust=journal.learn.value(self._route_key,0)
                    from 数据与分析.运行分析 import jump_cap
                    measured=jump_cap(journal.learn,self._route_key) if journal and getattr(self.per,"precision_active",False) else None
                    window=patrol_jump_window(raw_edge,-back,tgt,st.y,physics(),self._route_lag(),getattr(self,"_route_adjust",0),measured)
                    at_takeoff = from_edge <= window
                    if at_takeoff:
                        self._route_launch_age=time.monotonic()-(getattr(self.per,'frame_captured_at',None) or time.monotonic())
                        if self._route_launch_age>.22:
                            self.log("    跨台取消：起跳画面已过期")
                            break
                        self.log(f"    跨台起跳 P{start.pid}→P{target_id}：距边 {from_edge:.0f}px，起跳窗 {window:.0f}px")
                elif not jumped and st.ok:
                    at_takeoff = ((direction == "right" and xe >= edge_x - 16) or
                                  (direction == "left" and xe <= edge_x + 16))
                if at_takeoff:
                    self._nav_takeoff = (getattr(st, "x_raw", st.x) if raw_edge is not None else st.x, st.y)
                    self.kb.tap(KEY_JUMP, 0.10)
                    jumped, t_jump = True, time.time()
                if jumped and time.time() - t_jump > 0.3 and st.platform is not None:
                    break
                # 空中修正（#40）：目标是短平台，人已经飞到它上方 → 放开方向键，不要冲过头飞出另一边
                if jumped and held_dir and tgt is not None and st.ok and st.x is not None and is_short(tgt):
                    inside = (st.x >= tgt.x_min + 12) if direction == "right" else (st.x <= tgt.x_max - 12)
                    if inside:
                        self.kb.release(direction)
                        held_dir = False
                # #40-4 每帧检查（所有目标平台）：照现在速度推算会落到目标平台另一边外面 → 马上放开方向键
                if jumped and held_dir and tgt is not None and st.ok and st.x is not None and not is_short(tgt):
                    xe = getattr(st, "x_eff", st.x)
                    far = tgt.x_max - 16 if direction == "right" else tgt.x_min + 16
                    rest = max(0.0, physics()["air"] - (time.time() - t_jump))
                    land = xe + (1 if direction == "right" else -1) * self._walk60() * rest
                    if (land - far) * (1 if direction == "right" else -1) > 0:
                        self.kb.release(direction)
                        held_dir = False
                        log_throttled("air_fix", f"    空中修正：照速度会飞出 P{tgt.id} 另一边，先放开方向键", every=10.0)
                time.sleep(0.02)
        finally:
            self.kb.release(direction)
        st = self.wait_stable(1.5)
        if st.pid == target_id:
            self.post_land(direction)
        return st

    def _mob_detector(self):
        """怪物侦测器（第一次用到才载入；载入失败回传 None）。"""
        if not hasattr(self, "_mobdet"):
            self._mobdet = make_mob_detector(self.per.md, log=self.log)
            if self._mobdet is None:
                trace85=getattr(getattr(self,"journal",None),"trace85",None)
                if trace85 is not None:
                    with trace85.lock:trace85.count['detector_unavailable']+=1
        return self._mobdet

    def mobs_world(self):
        """画面上所有怪 → 地图座标 [(x, y, 平台id, 怪物id), ...]。"""
        det = self._mob_detector()
        frame, st = self.per.frame, getattr(self.per, "last_state", None)
        if det is None or frame is None or st is None:
            return []
        box = getattr(self.per, "last_box", None)
        excludes = [(0, 0, box[0] + box[2] + 10, box[1] + box[3] + 10)] if box else []
        hits = measure_mobs(det, frame, excludes, getattr(getattr(self.per,"md",None),"id","?"), MOB_SOURCE,getattr(self,"journal",None))
        p = choose_player(det, self.ladder_finder.player, frame)
        if getattr(getattr(self,'journal',None),'trace85',None) is not None:
            from 数据与分析.全局诊断 import pose_note
            pose_note(self.journal,frame,p,getattr(self.per,'frame_captured_at',None))
        return project_mobs(self.per.md, st, p, hits)

    def _ui_excludes(self, frame):
        """不在这些地方找怪：小地图、画面最下面的状态列/技能栏。"""
        H, W = frame.shape[:2]
        ex = [(0, H - UI_BOTTOM_PX, W, H)]
        box = getattr(self.per, "last_box", None)
        if box:
            bx, by, bw, bh = box
            ex.append((0, 0, bx + bw + 10, by + bh + 10))
        return ex

    # ---------------- 背景怪物辨识 ----------------
    def start_scanner(self):
        _scanner85.session(self).start(self)

    def stop_scanner(self):
        _scanner85.session(self).stop(self)

    def _scan_loop(self):
        loc = make_locator()                          # 自己一份定位器，不和主执行绪共用状态
        det = self._mob_detector()
        perf_at=time.monotonic()
        scan_samples=[]
        import 配置与维护.异常恢复 as recover66, 战斗与巡逻.巡逻决策 as patrol_decision85
        recovery=recover66.Recovery()
        import 视觉识别.目标身份 as identity71
        identity=identity71.Identity()
        anchor=precision.Anchor()
        last_mob=0.
        precise_only85=0
        last = -1
        last_stamp80=float("-inf")
        scanner = _scanner85.session(self)
        while scanner.active(self, STOP_EVENT):
            if getattr(self,'_recovery85',None) is not None:
                _watch85.note(self,'scan')
            if self._lie_hit or getattr(self, "lie_active", False):
                time.sleep(0.05)
                continue
            source_per = self.per
            origin = _observations85.source(source_per)
            snap = source_per.snapshot()
            if snap is None or snap[0] == last:
                self.per.wait_frame(last)
                continue
            last, frame, st, box, captured_at = snap
            def valid():
                return (self.per is source_per and _observations85.source(source_per) == origin
                        and same_observation85(source_per, st, captured_at))

            if not valid():
                self._mob_result=None
                self._route_frames=()
                identity.reset()
                continue
            if not last_stamp80<captured_at<=time.monotonic():
                continue
            last_stamp80=captured_at
            import 界面组件.预览性能 as perf62
            age64=time.monotonic()-captured_at
            tag85 = perf62.r2.exact(perf62.token(frame),captured_at)
            trace85 = getattr(getattr(self,'journal',None),'trace_r2',None)
            def finish85(reason, end):
                if valid():
                    self._scan_note85=(end,reason,round((end-captured_at)*1000))
                if trace85 is not None:
                    trace85.scan(tag85,captured_at,reason,end)
            perf62.record('扫描取帧',age64*1000,tag85)
            perf62.metrics.add("取帧时帧龄",age64*1000)
            if frame is None or age64 > .35 or age64+min(.13,getattr(self,'infer64',0)*.75)>.35:
                finish85('late_input' if age64>.35 else 'budget',time.monotonic())
                self.pressure64=perf62.pressure64(getattr(self,'pressure64',0),age64)
                self._mob_result = None
                self._route_frames = ()
                continue
            try:
                ex = [(0, frame.shape[0] - UI_BOTTOM_PX, frame.shape[1], frame.shape[0])]
                if box:
                    bx, by, bw, bh = box
                    ex.append((0, 0, bx + bw + 10, by + bh + 10))
                observed_at = captured_at
                scan_start=time.monotonic()
                scan_clock85=perf62.clock()
                priority=getattr(self.per,'precision_active',False)
                if priority and st.ok and (captured_at-last_mob<patrol_decision85.scan_interval(self,scan_start) or scan_start-captured_at>.18):
                    if scan_start-captured_at>.24:
                        finish85('precision_skip',scan_start)
                        self._route_frames=()
                        self._mob_result=None
                        continue
                    # 使用独立感知线程最新的帧，怪物线程先处理人物，不重复读取代理。
                    precise_only85+=1
                    try:
                        with _frame_budget85(captured_at), perf62.span('定位专帧',tag85):
                            fast=loc.detect(frame)
                    except _FrameExpired85:
                        finish85('expired',time.monotonic())
                        self._mob_result=None
                        self._route_frames=()
                        continue
                    finish85('precision',time.monotonic())
                    scanner.put(self, STOP_EVENT, valid, _nav_player=(frame,captured_at,anchor.update(frame,fast,captured_at),anchor.ref,anchor.misses))
                    continue
                last_mob=captured_at
                hits = measure_mobs(det, frame, ex, getattr(getattr(self.per,"md",None),"id","?"), MOB_SOURCE,getattr(self,"journal",None))
                if BOSS_ALERT60:
                    boss60.observe(self,getattr(getattr(self.per,"md",None),"id","?"),hits,frame,boss_alert62)
                if MODE == "platform":
                    hits = evidence.live(hits)
                mob_end=time.monotonic()
                person_clock85=perf62.clock()
                perf62.record('目标段',(person_clock85-scan_clock85)*1000,tag85)
                p=None
                if mob_end-captured_at<=.35:
                    try:
                        with _frame_budget85(captured_at), perf62.span('人物选择',tag85):
                            p=choose_player(det,loc,frame)
                    except _FrameExpired85:
                        perf62.record('定位预算耗尽',(time.monotonic()-captured_at)*1000,tag85)
                    if time.monotonic()-captured_at > .35:
                        p=None
                if MODE=="platform" and p is not None:
                    with perf62.span('身份复核',tag85):
                        p=identity.verified(frame,det,loc,st,self.per.md,captured_at,p,
                                        MOB_BACKEND=="yolo" and PLAYER_BY_YOLO,recovery,time.monotonic()-captured_at)
                    recovery_start85=perf62.clock()
                    self.identity71=(captured_at,identity.count,
                            "边缘复核" if p.get("source")=="边缘双帧复核" else "名牌复核" if "candidates71" in p else "已定位" if p.get("found")
                            else "镜头复核中" if identity.camera_hint85 is not None else "预测中" if identity.hint else "待确认")
                    request=getattr(self,'_idle_review66',None)
                    if request is not None:
                        self._idle_review66=None
                        if 0<=captured_at-request<=1 and not p.get("found"):
                            loc=make_locator()
                            identity.reset()
                            recovery.prev=None
                            recovery.snapshot(frame,captured_at,_app_dir())
                    if 0<=time.monotonic()-captured_at<.35 and recovery.stalled(captured_at,p.get("found") or not recover66.grounded(st)):
                        why70 = p.get("reason") or ("多个角色候选" if getattr(det,"player_ambiguous70",False) else "未匹配到本人")
                        self.log(f"定位复查 P{st.pid} 小地图有效，角色画面连续3秒未确认，重新搜索名牌，原因={why70} 帧龄={(mob_end-captured_at)*1000:.0f}ms")
                        recovery.snapshot(frame,captured_at,_app_dir())
                        identity.reset()
                        recovery.prev=None
                        loc=make_locator()
                        anchor=precision.Anchor()
                        self._role_anchor=self._confirmed_stamp=None
                        self._route_frames=()
                        self._mob_result=None
                    perf62.record('复核后恢复检查',(perf62.clock()-recovery_start85)*1000,tag85)
                scan_end=time.monotonic()
                if getattr(getattr(self,'journal',None),'trace85',None) is not None:
                    from 数据与分析.全局诊断 import pose_note
                    pose_note(self.journal,frame,p,captured_at)
                perf62.record('人物段',(perf62.clock()-person_clock85)*1000,tag85)
                finish85('expired' if scan_end-captured_at>.35 else 'no_pose' if p is None else 'timely',scan_end)
                perf62.metrics.add("怪物识别",(mob_end-scan_start)*1000)
                perf62.metrics.add("人物阶段",(scan_end-mob_end)*1000)
                perf62.metrics.add("识别完成帧龄",(scan_end-captured_at)*1000)
                if self._sstop or STOP_EVENT.is_set():
                    self._mob_result = None
                    self._route_frames = ()
                    return
                scan_samples.append(((scan_start-captured_at)*1000,(mob_end-scan_start)*1000,
                                     (scan_end-mob_end)*1000,(scan_end-captured_at)*1000))
                if scan_end-perf_at>=10:
                    tm=getattr(self.per,"timing",None) or {}
                    means=[sum(a)/len(a) for a in zip(*scan_samples)]
                    self.log(f"识别性能 {len(scan_samples)/(scan_end-perf_at):.1f}帧/秒 抓图{tm.get('grab',0):.0f}ms 小地图{tm.get('minimap',0):.0f}ms "
                             f"取帧时帧龄{means[0]:.0f}ms 怪物{means[1]:.0f}ms 人物{means[2]:.0f}ms 总帧龄均值{means[3]:.0f}ms "
                             f"峰值{max(a[3] for a in scan_samples):.0f}ms 超时{sum(a[3]>350 for a in scan_samples)}/{len(scan_samples)} 另定位专帧{precise_only85}")
                    precise_only85=0
                    journal=getattr(self,"journal",None)
                    if journal:
                        with journal.lock:
                            journal.performance.append([round(scan_end-perf_at,2),len(scan_samples),
                                round(tm.get("grab",0)),round(means[1]),round(means[2]),sum(a[3]>350 for a in scan_samples)])
                    scan_samples.clear()
                    perf_at=scan_end
                self.infer64=perf62.pressure64(getattr(self,'infer64',0),scan_end-scan_start)
                self.pressure64=perf62.pressure64(getattr(self,'pressure64',0),scan_end-captured_at)
                perf62.metrics.add("识别完成帧龄",(scan_end-captured_at)*1000)
                if p is None or scan_end-captured_at > .35:
                    self._mob_result=None
                    self._route_frames=()
                    log_throttled("scan_expired","怪物识别结果已超过 350ms，丢弃并读取最新帧",every=5)
                    continue
                self.scan_count = getattr(self,"scan_count",0)+1
                self.scan_ms = (time.monotonic()-captured_at)*1000
                self._cast_facing_sample = (captured_at,p.get('facing') if p.get('source')=='YOLO' else None)
                if MODE=="platform" and PATROL_STYLE=="full" and st.ok:
                    scanner.put(self, STOP_EVENT, valid, _nav_player=(frame,captured_at,anchor.update(frame,p,captured_at),anchor.ref,anchor.misses))
                if not scanner.pose(self, STOP_EVENT, valid, captured_at, frame, p):
                    continue
                perf62.record('姿态发布',(time.monotonic()-captured_at)*1000,tag85)
                p,terrain_feet=astra_terrain.fuse(self,frame,st,p,time.monotonic())
                if MODE == "platform":
                    moving = bool({"left", "right", "up", "down"}.intersection(self.kb.down))
                    self._role_state, self._role_anchor = evidence.role(
                        getattr(self, "_role_anchor", None), st, captured_at, p.get("found"), moving)
                    if self._role_state == "lost" or getattr(det, "_fails", 0):
                        self._mob_result = None
                        self._route_frames = ()
                if getattr(self,'_recovery85',None) is not None:
                    _watch85.note(self,'pose',getattr(getattr(source_per,'md',None),'id',None),
                              getattr(st,'pid',None),getattr(st,'on_ladder',False),
                              st.ok and p.get('found') and not p.get('predicted'),captured_at,last)
                seen60 = p.get("facing") if p.get("found") else None
                self._patrol_facing_sample = (captured_at, seen60)
                rows = getattr(self,"_turn60",())
                if (st.ok and st.pid is not None and not st.on_ladder and st.x is not None
                        and getattr(st,"scroll_trusted",True) and p.get("found") and not p.get("predicted")):
                    if not rows or captured_at > rows[-1][0]:
                        self._turn60 = rows[-1:] + ((captured_at,st.pid,st.x,seen60),)
                else:
                    self._turn60 = ()
                if not st.ok:
                    scanner.put(self, STOP_EVENT, valid, player_view=(time.time(), p))
                    self._route_frames = ()
                    continue
                now = time.time()
                if p.get("found"):
                    fx, fy = p["feet"]
                    ox, oy = st.x - fx, st.y - fy
                    hist = getattr(self, "_off_hist", [])
                    hist = [h for h in hist if now - h[0] < 2.5] + [(now, st.x, st.y, fx, fy)]
                    self._off_hist = hist[-30:]
                    self._last_pfound = p
                    scanner.put(self, STOP_EVENT, valid, player_view=(now, p))              # 给介面预览用（跟挂机用的是同一个结果）
                else:
                    # 认不到角色（技能光效盖住、在空中…）：用最近认到时「画面位置 ↔ 小地图位置」的关系推算一小段时间
                    pv = (None if MODE == "platform" and self._role_state == "lost"
                          else terrain_feet or self._predict_feet(st, now))
                    if pv is None:
                        self._route_frames = ()
                        scanner.put(self, STOP_EVENT, valid, player_view=(now, p))
                        if scanner.active(self, STOP_EVENT) and valid():
                            self._note_drops(det, None, None, frame)          # 至少让预览知道「这一帧没看」
                        continue
                    fx, fy = pv
                    ox, oy = st.x - fx, st.y - fy
                    lp = getattr(self, "_last_pfound", None) or {}
                    q = dict(lp)
                    if lp.get("feet") and lp.get("bbox"):
                        dxp, dyp = int(fx - lp["feet"][0]), int(fy - lp["feet"][1])
                        bx_, by_, bw_, bh_ = lp["bbox"]
                        q["bbox"] = (bx_ + dxp, by_ + dyp, bw_, bh_)
                        if lp.get("center"):
                            q["center"] = (lp["center"][0] + dxp, lp["center"][1] + dyp)
                        q.pop("tag_box", None)
                    q.update(found=True, feet=(int(fx), int(fy)), predicted=True, score=0.0,
                             source="地标辅助" if terrain_feet else "推算（被挡住）", method="推算")
                    scanner.put(self, STOP_EVENT, valid, player_view=(now, q if q.get("bbox") else p))
                with self._slock:
                    if self._sstop or STOP_EVENT.is_set():
                        return
                    if not valid():
                        continue
                    self.tracker.new_min = self._mob_new_min(det)
                    self.tracker.update([(h.x + ox, h.y + oy, h.w, h.h, h.score, h.mob_id) for h in hits])
                    scanner.put(self, STOP_EVENT, valid, _overlay60=overlay60.snapshot(
                        captured_at, frame, self.tracker, ox, oy))
                    self._remember_mobs()
                    if not getattr(det, "_fails", 0):
                        if MODE == "platform":
                            self._confirmed_stamp = captured_at if self._role_state == "confirmed" else None
                        visible70 = tuple(self.tracker.fresh())
                        result = _scanner85.freeze_result(
                            captured_at, visible70, (frame, ox, oy, self._combo_track_boxes()),
                            getattr(self, "_confirmed_stamp", None))
                        if not scanner.put(self, STOP_EVENT, valid, _mob_result=result):
                            continue
                        if getattr(self,'_confirmed_stamp',None)==captured_at:
                            if getattr(self,'_recovery85',None) is not None:
                                _watch85.note(self,'snapshot',captured_at)
                with scanner.gate:
                    if not scanner.active(self, STOP_EVENT) or not valid():
                        continue
                    if LOOT_ROUTE or (MODE == "platform" and PATROL_STYLE == "full"):
                        self._observe_route_frame(observed_at, frame.shape, ex, ox, oy, hits,
                                                  p.get("found") and getattr(st,"scroll_trusted",True) and not getattr(det, "_fails", 0))
                    elif sweep_can_rest():
                        self._observe_route_frame(captured_at, frame.shape, ex, ox, oy, hits,
                                                  self._role_state == "confirmed" and getattr(st,"scroll_trusted",True) and not getattr(det, "_fails", 0))
                if scanner.active(self, STOP_EVENT) and valid():
                    self._note_drops(det, ox, oy, frame)
            except Exception as e:
                finish85('error',time.monotonic())
                self._route_frames = ()
                if MODE == "platform":
                    self._mob_result = None
                log_throttled("scan", f"⚠ 背景怪物辨识出错：{e!r}")
                time.sleep(0.05)
            if not getattr(det, "on_gpu", False):
                self.per.wait_frame(last)  # 无新帧时等待，已有新帧直接处理

    def _observe_route_frame(self, observed_at, shape, excluded, ox, oy, hits, valid):
        """记录有限的识别帧供巡图诊断，画面遮住的范围仍视为未知。"""
        if not valid or not math.isfinite(observed_at) or not 0<=time.monotonic()-observed_at<=.55:
            self._route_frames = ()
            return
        frames = getattr(self, "_route_frames", ())
        if frames and observed_at - frames[-1][0] < (0.12 if PATROL_STYLE=="full" else 0.18):
            return
        height, width = shape[:2]
        feet = tuple((h.x + h.w / 2 + ox, h.y + h.h + oy) for h in hits)
        self._route_frames = (*frames[-4:], (observed_at, width, height, tuple(excluded), ox, oy, feet))

    def route_station_empty(self, platform, x_bounds=None):
        """只把连续三次可见、无怪的站记作跳过候选。"""
        from 视觉识别.可见范围 import EMPTY_TTL
        frames = getattr(self, "_route_frames", ())[-3:]
        now=time.monotonic()
        if len(frames) < 3 or not 0<=now-frames[0][0]<=1.2:
            return False
        if not frames[0][0]<frames[1][0]<frames[2][0] or not 0<=now-frames[2][0]<=EMPTY_TTL:
            return False
        left, right = platform.x_min - 20, platform.x_max + 20
        if x_bounds is not None:
            left = max(left, x_bounds[0] - 32)
            right = min(right, x_bounds[1] + 32)
        ends = [platform.surface_y_at(x) for x in (left, right)]
        for seg in platform.segments:
            for x_key, y_key in (("x1", "y1"), ("x2", "y2")):
                if left <= seg[x_key] <= right:
                    ends.append(seg[y_key])
        top, bottom = min(ends) - 90, max(ends) + 25
        for _, width, height, excluded, ox, oy, feet in frames:
            x0, x1, y0, y1 = left - ox, right - ox, top - oy, bottom - oy
            if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                return False
            if any(x0 < r and l < x1 and y0 < b and t < y1 for l, t, r, b in excluded):
                return False
            if any(left <= x <= right and top <= y <= bottom for x, y in feet):
                return False
        return True

    def _predict_feet(self, st, now):
        """最近 PLAYER_HOLD_SEC 秒内认到过角色：推算角色现在在画面哪里。
        镜头可能跟着角色动、也可能停住（地图边缘）——用最近几次的纪录估计「角色移动时画面位置跟着动多少」。"""
        hist = getattr(self, "_off_hist", [])
        if not hist or now - hist[-1][0] > PLAYER_HOLD_SEC:
            return None
        t, x0, y0, fx0, fy0 = hist[-1]

        def ratio(i):                                   # i=1：x；i=2：y
            num = den = 0.0
            for a, b in zip(hist, hist[1:]):
                dw = b[i] - a[i]
                ds = b[i + 2] - a[i + 2]
                if abs(dw) >= 3:
                    num += ds * dw
                    den += dw * dw
            return min(1.0, max(0.0, num / den)) if den > 0 else 1.0
        return fx0 + ratio(1) * (st.x - x0), fy0 + ratio(2) * (st.y - y0)

    def _junk_score(self, frame, x, y, w, h):
        jf = getattr(self, "_junk", None)
        if jf is None:
            from 战斗与巡逻.杂物过滤 import JunkFilter
            jf = self._junk = JunkFilter(_layout.locate(os.path.join(_app_dir(), "不捡样本")))
        x0, y0 = max(0, int(x)), max(0, int(y))
        crop = frame[y0:int(y + h), x0:int(x + w)]
        try:
            return jf.score(crop)
        except Exception:
            return 0.0, None

    def _inventory_visible(self, frame):
        if not hasattr(self, "_inventory_title"):
            path = _layout.locate(os.path.join(_app_dir(), "inventory_title.png"))
            self._inventory_title = cvio.imread(path, cv2.IMREAD_GRAYSCALE) if os.path.isfile(_layout.locate(path)) else None
        title = self._inventory_title
        if title is None:
            return False
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        for scale in (1.0, 0.8, 1.25, 1.5):
            template = title if scale == 1.0 else cv2.resize(title, None, fx=scale, fy=scale)
            th, tw = template.shape
            if height >= th and width >= tw and cv2.matchTemplate(
                    gray, template, cv2.TM_CCOEFF_NORMED).max() >= 0.89:
                return True
        return False

    def _check_pickup_interruption(self):
        started = getattr(self, "_pickup_started", None)
        if started is None:
            return
        if getattr(self, "resumed_t", 0) > started:
            raise PickupInterrupted("暂停后已取消原拾取路线")
        if time.time() - getattr(self, "_inventory_seen_at", 0) < 1.0:
            raise PickupInterrupted("道具栏打开，已取消原拾取路线")

    def _note_drops(self, det, ox, oy, frame=None):
        """记下 YOLO 看到的掉落物（地图座标）；顺便留一小张截图，去捡时存进『掉落截图』给你检查／重新训练用。"""
        if MODE == "platform":
            return  # 平台巡逻只靠宠物捡物，不跟踪掉落
        write = _scanner85.drop_writer(self, STOP_EVENT)
        if ox is None:                                  # 这一帧认不到角色、也推算不出来：没办法换算位置
            write(drops_seen=(time.time(), None))
            return
        drops = list(getattr(det, "last_drops", None) or ())
        extra = []
        enabled = (BARRACK_SCROLL and LOOT_ON_DROP and frame is not None
                   and MODE == "fixed")
        if not enabled:
            self._barrack = None
        if not drops and not enabled:
            write(drops_seen=(time.time(), []))
            return
        now = time.time()
        if frame is not None and now >= getattr(self, "_inventory_check_due", 0):
            self._inventory_check_due = now + 0.25
            self._inventory_open = self._inventory_visible(frame)
        if getattr(self, "_inventory_open", False):
            self._inventory_seen_at = now
            self._drop_hist = {}
            write(drops_seen=(now, []))
            write(drops_world=[])
            self._barrack = None
            return
        if enabled:
            try:
                from 界面组件.卷轴 import Scanner
                import 数据与分析.掉落查询 as astra_drops
                if getattr(getattr(self,"_barrack",None),"key",None) != (str(self.per.md.id),astra_drops.revision):
                    self._barrack = Scanner(self.per.md.id)
                    self.log(f"地图掉落库 {self.per.md.id} · {len(self._barrack.templates)} 个外观 · " +
                             ("本图选择" if self._barrack.strict else "YOLO 混合"))
                if self._barrack.strict:
                    drops = [d for d in drops if is_scroll(d[-1])]
                extra = self._barrack.scan(frame, self.per.md, ox, oy, drops,
                    min(1.,max(.75,BARRACK_THRESHOLD)), max(2,int(BARRACK_FRAMES)),
                    max(.15,BARRACK_MS/1000), BARRACK_SAVE, self.log)
            except Exception as err:
                log_throttled("barrack_scroll", f"卷轴模板异常，继续 YOLO：{err}", every=30)
        if not drops and not extra:
            write(drops_seen=(now, []))
            return
        keys = [k.strip() for k in (LOOT_DROP_KEYS or "").split(",") if k.strip()]
        # 掉落物是不会动的：同一个地图位置（±24px）连续看到 2 次以上才算数，滤掉一闪而过的误判
        hist = getattr(self, "_drop_hist", {})
        hist = {k: v for k, v in hist.items() if now - v[-1][0] < 2.5}
        excl = {k.strip() for k in (LOOT_EXCLUDE or "").split(",") if k.strip()}
        out = []
        seen = []                                         # 给预览画面看：每个掉落物 + 为什么捡 / 不捡
        hud_corner = None
        if frame is not None:
            height, width = frame.shape[:2]
            # 右下角经验提示和快捷栏会叠在游戏画面上，不能当成地面的卷轴。
            hud_corner = (width * 0.88, height * 0.68)
        for (x, y, w, h, sc, name) in drops:
            scroll = is_scroll(name)
            thr = LOOT_SCROLL_CONF if scroll else LOOT_DROP_CONF
            wx0, wy0 = x + w / 2 + ox, y + h + oy
            seen.append([x, y, w, h, name, sc, thr, "ok", wx0, wy0])  # 画面座标（预览直接画）＋地图座标
            if hud_corner is not None and x + w / 2 >= hud_corner[0] and y + h / 2 >= hud_corner[1]:
                seen[-1][7] = "右下角界面"
                continue
            if LOOT_ONLY_SCROLL and not scroll:
                seen[-1][7] = "只捡卷轴"
                continue
            if sc < thr:
                seen[-1][7] = "低于门槛"
                if sc >= 0.3:                            # 差一点没过门槛：记一笔，方便判断门槛要不要调低
                    log_seen("drop_low", f"{name}@{round(wx0 / 80)}", f"    👀 看到疑似掉落物 {name} 信心 {sc:.2f}（门槛 {thr:.2f}，没去捡）",
                                  gap=15.0)
                continue
            # 合并成一类的模型（valuable_drop / 高价值）一律算；其他照关键字过滤
            always = (any(k in name.lower() for k in ("valuable", "高價值", "高价值"))
                      or name in getattr(det, "valuable_names", ()))  # 独立类别：生成器标成值钱的物品
            if (keys and not always and not any(k in name for k in keys)) or name in excl:
                seen[-1][7] = "类别不捡"
                continue
            if JUNK_SIM > 0 and not scroll and frame is not None:
                js, jn = self._junk_score(frame, x, y, w, h)
                # 12/02：模型很有把握（例如黑和平之帽 0.95）时，『有点像』不捡样本（祖母绿母矿 0.61）不能否决它；
                # 不捡样本的像度要接近模型信心（差不到 0.15）才当垃圾
                if js >= JUNK_SIM and js >= sc - 0.15:
                    seen[-1][7] = "像不捡样本"
                    log_throttled("drop_junk", f"    🗑 {name}（{sc:.2f}）长得像不捡样本 {jn}（{js:.2f}）→ 当垃圾跳过", every=20.0)
                    continue
            wx, wy = wx0, wy0
            # 掉落物一定躺在地上：框的下缘要贴着某个平台表面。浮在半空的（宠物头上的光环、角色身上的装备、
            # 特效）不算（12/01：白雪人宠物的光环一直被认成红神圣之冠）
            if DROP_ON_GROUND and not (scroll and sc >= 0.8) and not self._on_ground(wx, wy):
                seen[-1][7] = "不在地上"
                log_seen("drop_air", f"{name}@{round(wx0 / 80)}", f"    👀 {name}（{sc:.2f}）没有贴在平台上（浮在半空，多半是宠物 / 角色身上的东西），不去捡",
                              gap=20.0)
                continue
            if DROP_NEED_MOB and not (scroll and SCROLL_MUST) and not getattr(self, "relax_mob", False) \
                    and not self._mob_was_near(wx, wy):
                seen[-1][7] = "附近没出现过怪"
                log_seen("drop_nomob", f"{name}@{round(wx0 / 80)}", f"    👀 {name}（{sc:.2f}）附近 {DROP_MOB_MEMORY:.0f} 秒内没出现过怪，"
                                            f"判断是认错（例如开着的道具窗口），不去捡", gap=20.0)
                continue
            # 同一个位置要连续看到几次、而且认成同一件才算（垃圾常在不同类别之间跳）
            k = (round(wx / 24), round(wy / 24))
            hs = [e for e in hist.get(k, []) if now - e[0] < 2.5][-6:] + [(now, name)]
            hist[k] = hs
            need = 2 if scroll else max(2, int(DROP_STABLE_N))
            same = sum(1 for e in hs if e[1] == name)
            if len(hs) < need:
                seen[-1][7] = "确认中"
                continue
            first = getattr(self, "_drop_first", {})
            if k not in first or now - first[k][1] > 2.5:
                first[k] = [now, now]
            first[k][1] = now
            self._drop_first = first
            if not scroll and DROP_STILL_SECS and now - first[k][0] < DROP_STILL_SECS:
                # 12/02：宠物头上的光环会跟着宠物走来走去；真的掉落物躺着不动 → 同一个位置要待满几秒才算
                seen[-1][7] = "确认中"
                continue
            if same < need or same < len(hs) * 0.8:
                seen[-1][7] = "类别不稳定"
                log_seen("drop_unstable", f"{k}", f"    👀 同一个位置一下认成 {'/'.join(sorted({e[1] for e in hs}))}，"
                                               f"类别不稳定（多半是垃圾），不去捡", gap=20.0)
                continue
            if True:
                out.append((wx, wy, name, sc, now))
                if frame is not None and DROP_SNAPSHOT:
                    H, W = frame.shape[:2]
                    x0, y0 = max(0, int(x) - 40), max(0, int(y) - 40)
                    x1, y1 = min(W, int(x + w) + 40), min(H, int(y + h) + 40)
                    crops = getattr(self, "_drop_crops", {})
                    crops[(round(wx / 40), round(wy / 40))] = (frame[y0:y1, x0:x1].copy(),
                                                               (int(x) - x0, int(y) - y0, int(w), int(h)))
                    if len(crops) > 30:
                        crops.pop(next(iter(crops)))
                    self._drop_crops = crops
        for x,y,w,h,score,name in extra:
            wx, wy = x+w/2+ox, y+h+oy
            if (LOOT_ONLY_SCROLL and not is_scroll(name)) or (hud_corner and x+w/2>=hud_corner[0] and y+h/2>=hud_corner[1]):
                continue
            if DROP_NEED_MOB and not (SCROLL_MUST and is_scroll(name)) and not getattr(self,"relax_mob",False) and not self._mob_was_near(wx,wy):
                continue
            nearby = [d for d in out if abs(d[0]-wx)<15 and abs(d[1]-wy)<15]
            if any(is_scroll(d[2]) for d in nearby):
                continue
            out = [d for d in out if d not in nearby]
            out.append((wx,wy,name,score,now))
            seen.append([x,y,w,h,name,score,BARRACK_THRESHOLD,"ok",wx,wy])
        if DROP_SNAPSHOT and frame is not None:
            self._record_scroll_candidates(frame, seen, now)
        self._drop_hist = hist
        write(drops_seen=(now, seen))
        if out:
            write(drops_world=out)

    def _record_scroll_candidates(self, frame, seen, now):
        from pathlib import Path
        recent = {k: t for k, t in getattr(self, "_scroll_rejected", {}).items() if now-t < 20}
        folder = _layout.locate(Path("掉落截图")) / "卷轴候选"
        reasons = {"低于门槛": "low", "不在地上": "air", "确认中": "pending", "类别不稳定": "unstable"}
        for x, y, w, h, name, score, _, reason, wx, wy in seen:
            if reason not in reasons or not is_scroll(name):
                continue
            key = (name, round(wx/40), round(wy/40), reason)
            if key in recent or len(recent) >= 12:
                continue
            crop = frame[max(0,int(y)-16):max(0,int(y+h)+16), max(0,int(x)-16):max(0,int(x+w)+16)]
            if not crop.size:
                continue
            try:
                folder.mkdir(parents=True, exist_ok=True)
                stamp = f"{int(now*1000)}_{round(wx)}_{round(wy)}_{reasons[reason]}_{score:.2f}"
                ok, png = cv2.imencode(".png", crop)
                if ok:
                    png.tofile(str(folder / (stamp + ".png")))
                    self.log(f"    卷轴候选留档：{name} {reason}（{stamp}.png）")
            except (OSError, cv2.error):
                pass
            recent[key] = now
        self._scroll_rejected = recent

    def _on_ground(self, wx, wy):
        """地图座标 (wx, wy＝框下缘) 是不是贴在某个平台表面上（上面 DROP_GROUND_UP、下面 12px 内；掉落物会上下浮一点）。"""
        for p in self.per.md.platforms:
            if p.x_min - 8 <= wx <= p.x_max + 8:
                sy = p.surface_y_at(min(max(wx, p.x_min), p.x_max))
                if -12 <= sy - wy <= DROP_GROUND_UP:
                    return True
        return False

    def _remember_mobs(self):
        """记下怪物出现过的位置（地图座标）：掉落物要在这些位置附近才算数。背景辨识、前景辨识都会呼叫。"""
        now = time.time()
        if now - getattr(self, "_mob_hist_t", 0.0) <= 0.3:
            return
        self._mob_hist_t = now
        grid = getattr(self, "_mob_grid", None)
        if grid is None:
            grid = self._mob_grid = {}
        for t in self.tracker.fresh():
            mx, my = t.feet
            grid[(round(mx / 40), round(my / 40))] = now
        if len(grid) > 4000:                               # 太多就清掉过期的
            self._mob_grid = {k: v for k, v in grid.items() if now - v <= DROP_MOB_MEMORY}

    def _mob_was_near(self, wx, wy):
        """DROP_MOB_MEMORY 秒内，这个位置附近有没有出现过怪（用 40px 格子记，记很久也不占记忆体）。"""
        grid = getattr(self, "_mob_grid", {})
        now = time.time()
        r = int(DROP_MOB_NEAR // 40) + 1
        gx, gy = round(wx / 40), round(wy / 40)
        for ix in range(gx - r, gx + r + 1):
            for iy in range(gy - 3, gy + 4):
                t = grid.get((ix, iy))
                if t is not None and now - t <= DROP_MOB_MEMORY and abs(ix * 40 - wx) <= DROP_MOB_NEAR + 20 \
                        and abs(iy * 40 - wy) <= 110:
                    return True
        return False

    def recent_drops(self, max_age=1.0):
        now = time.time()
        return [d for d in getattr(self, "drops_world", []) if now - d[4] <= max_age]

    def _combo_track_boxes(self):
        return tuple((t.tid, t.cx, t.cy, t.w, t.h, t.kind, t.score)
                     for t in self.tracker.fresh() if not t.misses)

    def _async_mobs(self, state=None, *, detected_only=False, snapshot=None):
        """使用同一份不可变怪物快照，按决策时的角色坐标计算距离。"""
        st = getattr(self.per, "last_state", None) if state is None else state
        result = snapshot if snapshot is not None else getattr(self, "_mob_result", None)
        if st is None or not st.ok or result is None:
            self._decision70 = None
            self.mob_result_captured_at = None
            return [], []
        captured_at, feet = result[:2]
        if captured_at is not None:
            perf62.metrics.add("取目标帧龄",(time.monotonic()-captured_at)*1000)
        self._decision70 = result
        self.mob_result_captured_at = captured_at
        now = time.time()
        ign = getattr(self, "ignore_tids", {})
        out, tracks = [], []
        if (detected_only or MODE == "platform") and (captured_at is None or time.monotonic() - captured_at > 0.35):
            return [], []
        selected = patrol_target_pid()
        if selected is not None and (st.pid != selected or st.on_ladder):
            return [], []
        for tid, tx, ty, updated_at, misses in feet:
            if selected is not None and not patrol_feet_match(self.per.md, selected, tx, ty):
                continue
            if (detected_only or MODE == "platform") and misses:
                continue
            if now - updated_at > FRESH_SEC or ign.get(tid, 0) > now:
                continue
            out.append((tx - st.x, ty - st.y))
            tracks.append((tid, tx - st.x, ty - st.y))
        return out, tracks

    def scan_mobs(self):
        if getattr(self, "_sthread", None) is not None:
            out, tracks = self._async_mobs()
            self._scan_tracks = tracks
            return out
        """
        侦测怪物 → 交给追踪器（地图座标）→ 回传『新鲜』目标相对角色脚底的位置 [(dx, dy), ...]。
        同一张画面只算一次（走路、停留、打怪共用结果）。没有怪物模板回传 None。
        """
        det = self._mob_detector()
        if det is None:
            return None
        frame = self.per.frame
        st = getattr(self.per, "last_state", None)
        if frame is None:
            if MODE == "platform":
                self.mob_result_captured_at = None
            self._scan_tracks = []
            return []
        cap=getattr(self.per,'frame_captured_at',None)
        md_id=getattr(getattr(self.per,"md",None),"id",None)
        epoch=getattr(self.per,"source_epoch85",None)
        if not same_observation85(self.per,st,cap) or self.per.frame is not frame:
            self.mob_result_captured_at=None
            self._scan_tracks=[]
            return []
        if getattr(self,"_scan_frame",None) is frame and getattr(self,"_scan_stamp85",None)==(cap,md_id,epoch):
            if cap is not None and MODE=="platform" and not 0<=time.monotonic()-cap<=.35:
                self.mob_result_captured_at=None
                self._scan_tracks=[]
                return []
            return self._scan_cache
        excluded = self._ui_excludes(frame)
        hits = measure_mobs(det, frame, excluded, getattr(getattr(self.per,"md",None),"id","?"), MOB_SOURCE,getattr(self,"journal",None))
        if BOSS_ALERT60:
            boss60.observe(self,getattr(getattr(self.per,"md",None),"id","?"),hits,frame,boss_alert62)
        if MODE == "platform":
            hits = evidence.live(hits)
            self.mob_result_captured_at = None
        if getattr(det, "_fails", 0) or getattr(det, "rebuilt", 0) != getattr(self, "_det_rebuilt", 0):
            self._det_rebuilt = getattr(det, "rebuilt", 0)
            log_throttled("yolo_fail", f"⚠ YOLO 显卡推理出错（{getattr(det, 'last_error', '')}），这几帧当作没看到；"
                                       f"连续出错会自动重建（已重建 {self._det_rebuilt} 次，目前：{det.backend}）。"
                                       f"常见原因：显卡太热 / 驱动重置 / 别的程式抢显卡", every=60.0)
        p = choose_player(det, self.ladder_finder.player, frame)
        if getattr(getattr(self,'journal',None),'trace85',None) is not None:
            from 数据与分析.全局诊断 import pose_note
            pose_note(self.journal,frame,p,getattr(self.per,'frame_captured_at',None))
        if (self.per.frame is not frame or cap!=getattr(self.per,'frame_captured_at',None)
                or epoch!=getattr(self.per,"source_epoch85",None)
                or md_id!=getattr(getattr(self.per,"md",None),"id",None)):
            self.mob_result_captured_at=None
            self._scan_tracks=[]
            return []
        if cap is not None:
            if MODE=="platform" and st is not None:
                import 视觉识别.目标身份 as identity71,配置与维护.异常恢复 as recover66
                if not hasattr(self,"_sync71"):
                    self._sync71=identity71.Identity()
                    self._sync_recovery80=recover66.Recovery()
                p=self._sync71.verified(frame,det,self.ladder_finder.player,st,self.per.md,cap,p,
                    MOB_BACKEND=="yolo" and PLAYER_BY_YOLO,self._sync_recovery80,time.monotonic()-cap)
                if time.monotonic()-cap>.35:
                    p=dict(found=False,score=0.,reason="人物画面已过期")
            import 配置与维护.运行状态 as runtime80
            if not runtime80.publish(self,cap,frame,p):
                self._scan_tracks=[]
                self.mob_result_captured_at=None
                return []
        self._cast_facing_sample = (cap,p.get('facing') if p.get('source')=='YOLO' else None)
        self.player_view = (time.time(), p)
        if not p.get("found"):
            self._route_frames = ()
            self._scan_tracks = []
            self._scan_stamp85=(cap,md_id,epoch)
            self._scan_frame, self._scan_cache = frame, []
            return []
        fx, fy = p["feet"]
        if st is not None and st.ok:
            ox, oy = st.x - fx, st.y - fy            # 画面 → 地图
            ref = (st.x, st.y)
        else:
            ox, oy, ref = 0, 0, (fx, fy)
        if MODE == "platform" and PATROL_STYLE == "full":
            self._observe_route_frame(time.monotonic(), frame.shape, excluded, ox, oy, hits,
                                      st is not None and st.ok and getattr(st,"scroll_trusted",True) and not getattr(det, "_fails", 0))
        elif sweep_can_rest():
            captured = getattr(self.per, "frame_captured_at", None)
            fresh = captured is not None and 0 <= time.monotonic()-captured <= .35
            self._observe_route_frame(captured, frame.shape, excluded, ox, oy, hits,
                                       fresh and st is not None and st.ok and getattr(st,"scroll_trusted",True) and not getattr(det, "_fails", 0))
        self.tracker.new_min = self._mob_new_min(det)
        self.tracker.update([(h.x + ox, h.y + oy, h.w, h.h, h.score, h.mob_id) for h in hits])
        self._overlay60 = overlay60.snapshot(cap, frame, self.tracker, ox, oy)
        if not getattr(det, "_fails", 0):
            self.mob_result_captured_at = getattr(self.per, "frame_captured_at", None)
        self._remember_mobs()
        self._note_drops(det, ox, oy, frame)
        out, tracks = [], []
        now = time.time()
        self._static_check(now)
        ign = getattr(self, "ignore_tids", {})
        selected = patrol_target_pid()
        for t in self.tracker.fresh():
            if MODE == "platform" and t.misses:
                continue
            tx, ty = t.feet
            if selected is not None and (not st or not st.ok or st.pid != selected or st.on_ladder
                                         or not patrol_feet_match(self.per.md, selected, tx, ty)):
                continue
            if ign.get(t.tid, 0) > now:              # 打很多次都不会消失的（多半是误判）先不理——除非贴脸（40px 内）
                if not (abs(tx - ref[0]) <= DANGER_X + 5 and -90 <= ty - ref[1] <= 30):
                    continue
            out.append((tx - ref[0], ty - ref[1]))
            tracks.append((t.tid, tx - ref[0], ty - ref[1]))
        self._scan_stamp85=(cap,md_id,epoch)
        self._scan_frame, self._scan_cache, self._scan_tracks = frame, out, tracks
        self._combo_view = (frame, ox, oy, self._combo_track_boxes())
        return out

    def _static_check(self, now):
        """怪物静止太久＝多半是背景认错（雕像、石头…）（#38）：同一个位置 STATIC_MOB_SECS 秒完全没动 →
        先忽略 2 分钟，记成这张图的『静止误认点』，之后在那个位置冒出来的直接略过（贴脸的照打）。"""
        if STATIC_MOB_SECS <= 0:
            return
        seen = getattr(self, "_static_seen", None)
        if seen is None:
            seen = self._static_seen = {}
        pts = getattr(self, "_static_pts", None)
        if pts is None or getattr(self, "_static_map", None) != self.per.md.id:
            pts = self._static_pts = []
            self._static_map = self.per.md.id
        alive = set()
        for t in self.tracker.fresh(now):
            alive.add(t.tid)
            if any(abs(t.cx - px) <= 12 and abs(t.cy - py) <= 12 for px, py in pts):
                self.ignore_track(t.tid, 120)
                continue
            s0 = seen.get(t.tid)
            if s0 is None or abs(t.cx - s0[0]) > 8 or abs(t.cy - s0[1]) > 8:
                seen[t.tid] = (t.cx, t.cy, now)
            elif now - s0[2] >= STATIC_MOB_SECS:
                self.ignore_track(t.tid, 120)
                pts.append((t.cx, t.cy))
                del pts[:-30]
                seen.pop(t.tid, None)
                self.log(f"    🗿 #{t.tid} 在同一个位置 {STATIC_MOB_SECS:.0f} 秒完全没动，多半是背景认错，之后这个位置的不理（贴脸照打）")
        for k in [k for k in seen if k not in alive]:
            seen.pop(k, None)

    def _danger_mob(self, want):
        """回传最危险的怪 (dx, dy)：贴身（左右 DANGER_X 内，不分前后）或正前方 DANGER_FRONT 内、同一层。没有回传 None。"""
        mobs = self.mobs_rel()
        if not mobs:
            return None
        sgn = 1 if want == "right" else -1
        best = None
        for dx, dy in mobs:
            if not (-90 <= dy <= 30):                      # 怪脚底要跟自己差不多高（同一层）
                continue
            if abs(dx) <= DANGER_X or 0 <= dx * sgn <= DANGER_FRONT:
                if best is None or abs(dx) < abs(best[0]):
                    best = (dx, dy)
        return best

    def _mob_new_min(self, det):
        """新出现的怪要多高分（只对 YOLO；模板比对分数本来就高，不用）。"""
        if det is None or getattr(det, "mob_keep_conf", None) is None:
            return 0.0
        return max(float(YOLO_CONF), float(MOB_NEW_CONF))

    def scan_tracks(self, state=None):
        """回传 [(追踪编号, dx, dy), ...]；背景辨识可传当前决策使用的角色状态。"""
        if state is not None and getattr(self, "_sthread", None) is not None:
            return self._async_mobs(state)[1]
        r = self.scan_mobs()
        if r is None:
            return None
        return list(getattr(self, "_scan_tracks", []))

    def ignore_track(self, tid, seconds=30):
        if not hasattr(self, "ignore_tids"):
            self.ignore_tids = {}
        self.ignore_tids[tid] = time.time() + seconds

    def nearby_mobs(self):
        """回传同一层、范围内的怪：[(水平距离, 方向), ...]，近的排前面。"""
        out = []
        for dx, dy in (self.scan_mobs() or []):
            if abs(dx) <= FIGHT_RANGE and abs(dy) <= FIGHT_Y_RANGE:
                out.append((abs(dx), "right" if dx > 0 else "left"))
        return sorted(out)

    def mobs_rel(self):
        """画面上所有（新鲜的）怪相对角色脚底的位置 [(dx, dy), ...]。没有怪物模板回传 None。"""
        return self.scan_mobs()

    def _drops_here(self, pl):
        """这一层（平台上下 80px 内）现在还看得到掉落物吗（0.6 秒内）。"""
        if pl is None:
            return False
        return any(pl.x_min - 20 <= d[0] <= pl.x_max + 20 and abs(d[1] - pl.surface_y_at(min(max(d[0], pl.x_min), pl.x_max))) <= 80
                   for d in self.recent_drops(0.6))

    def dwell_and_fight(self, seconds, pl=None):
        """停在原地最多 seconds 秒（让宠物捡东西）；侦测到同层附近有怪才打。
        pl：这一层。停满 LOOT_DWELL_MIN 秒后，这一层看不到掉落物、也没怪就提早走（不用每台都站满）。"""
        key = close_key()
        t0 = time.time()
        t_end, kills = t0 + seconds, 0
        while time.time() < t_end:
            self.read()
            if pl is not None and LOOT_DWELL_EARLY and time.time() - t0 >= LOOT_DWELL_MIN \
                    and not self._drops_here(pl) and not (LOOT_FIGHT != "none" and self.nearby_mobs()):
                break                                  # 没看到装备 / 卷轴就走（金币、材料不等，打怪效率优先）
            if LOOT_FIGHT == "none":
                time.sleep(0.1)
                continue
            mobs = self.nearby_mobs()
            if mobs and key:
                dist, side = mobs[0]
                self.face(side)
                if not control85.execute(self,key,STOP_EVENT):break
                kills += 1
                time.sleep(SKILL2_INTERVAL)
                t_end = max(t_end, time.time() + 1.0)     # 还在打怪就延长停留，打完再走
            else:
                time.sleep(0.15)
        return kills

    def post_land(self, direction):
        """落地后往内侧多走一点；附近有怪才打（不会盲放技能）。"""
        if POST_LAND_WALK > 0:
            self.kb.tap(direction, POST_LAND_WALK)
        if CLEAR_AFTER_LANDING:
            self.clear_mobs()

    def align_to_ladder(self, timeout=1.5, ladder_x=None, direction="up", *, ladder=None):
        """
        用主画面精准对准梯子：点一下方向键 → 看一次画面，最多调 timeout 秒；
        调不好就放弃（直接去试抓，不在梯子前原地抽搐）。成功回传 True。
        """
        t0 = time.time()
        if ladder_x is None:
            ladder_x = self.per.md.ladders[0].x
        lad = ladder or rope85.by_x(self.per.md.ladders, ladder_x)
        if lad is None:return False
        region = "below" if direction == "down" else "above"
        after_tap = None
        while time.time() - t0 < timeout:
            st = self.read()
            if after_tap is not None and getattr(self.per, "frame_captured_at", 0) < after_tap:
                continue
            exp = (ladder_x - st.x) if st.ok else None
            dx = self.ladder_finder.offset(self.per.frame, expected_dx=exp,
                                           ladder_id=lad.id if lad else None, region=region)
            if dx is None:
                self.log(f"    主画面对梯失败：{self.ladder_finder.reason}")
                return False
            if abs(dx) <= LADDER_ALIGN_TOL:
                self.log(f"    绳边对位偏差 {dx:+.1f}px，进入试抓")
                return True
            # 远就点久一点，近就只点一下（175px/s 时 35ms≈6px、20ms≈3px）
            walk = physics()["walk"]
            hold = min(0.15, max(0.02, abs(dx) / walk * 0.8)) if abs(dx) > 8 else 0.02
            self.kb.tap("right" if dx > 0 else "left", hold)
            after_tap = time.monotonic()
            time.sleep(0.05)
        self.log("    主画面对梯超时，直接试抓")
        return False

    def grab_ladder(self, ladder_x, direction, *, ladder=None):
        """
        抓梯子/绳子：
          1. 小地图走到附近（用『实际爬过时记下的位置』修正小地图的误差）
          2. 主画面 1:1 对准（梯子模板）
          3. 完全停住 0.13 秒（不带惯性斜跳）
          4. 往上：跳 → 离地 0.04 秒后按住↑，0.9 秒内抓到就成功；往下：按住↓
          5. 没抓到：落地后左右各挪一点（10px、20px、30px…轮流）再试
        """
        lad = ladder or rope85.by_x(self.per.md.ladders, ladder_x)
        if lad is None:return False
        corr = self.ladder_corr(lad.id) if lad else 0.0
        target = ladder_x + corr
        guard = direction=="up"
        origin = self.read().pid if guard else None
        if guard and origin is None:return False
        self.walk_to_x(target, tol=16, timeout=4, stay_on=origin)
        if guard and self.read().pid != origin:return False
        aligned = self.align_to_ladder(ladder_x=target, direction=direction, ladder=lad)    # 主画面精准对准
        walk = physics()["walk"]
        offs = [0, -8, 8, -16, 16, -24][:max(1, int(VGRAB_TRIES))]   # 相对梯子位置（不是相对上一次落点，免得越挪越远）
        pl0 = self.read().pid
        if guard and pl0 != origin:return False
        for attempt, off in enumerate(offs):
            if attempt and not aligned:
                self.walk_to_x(target + off, tol=8, stay_on=pl0, timeout=2.0)
                st_ = self.read()
                if guard and st_.pid != origin:return False
                rem = (target + off) - (st_.x if st_.ok and st_.x is not None else target + off)
                if abs(rem) > 6:                               # 小步补正（轻点），不长按
                    self.kb.tap("right" if rem > 0 else "left", max(0.02, min(0.12, abs(rem) / walk)))
            # 完全停住再起跳：方向键都放开，等水平速度归零
            self.kb.release("left")
            self.kb.release("right")
            time.sleep(0.13)
            if guard:
                check=self.read()
                if check.on_ladder:return getattr(check.ladder,'id',None)==lad.id
                if not check.ok or check.pid!=origin or check.x is None:return False
                stamp=getattr(check,'position_time85',None) or getattr(self.per,'frame_captured_at',None)
                if (not stamp or not 0<=time.monotonic()-stamp<=.22 or not same_observation85(self.per,check,stamp)
                        or not rope85.upright(physics(self.per.md),check.platform.surface_y_at(check.x),lad)):
                    self._missed_window=True
                    return False
                if not getattr(check,"scroll_trusted",True) or abs(check.x-target)>32:
                    self._missed_window=True
                    return False
                self._nav_takeoff=(check.x,check.y)
            if direction == "up":
                if attempt % 2 == 0:
                    self.kb.tap(KEY_JUMP, 0.06)              # 原地垂直起跳
                    time.sleep(0.04)                         # 离地后再按住↑
                    self.kb.press("up")
                else:                                        # 换一种按法：先按住↑再跳（有些版本这样更容易一跳就贴上）
                    self.kb.press("up")
                    time.sleep(0.03)
                    self.kb.tap(KEY_JUMP, 0.06)
                t0 = time.time()
                got = False
                airborne=False
                while time.time() - t0 < 0.9:
                    sample=self.read()
                    if guard and sample.ok and getattr(sample,"scroll_trusted",True) and sample.y is not None:
                        airborne |= sample.on_ladder or sample.y < check.y-6
                    if sample.on_ladder and getattr(sample.ladder,"id",None)==lad.id and self._confirm_ladder():
                        got = True
                        break
                    time.sleep(0.01)
                # Keep up continuous from initial contact through climb confirmation.
                if not (got and getattr(self,"_hold_to_verify85",False) is True):
                    self.kb.release("up")
                if got:
                    return True
                if guard and not airborne:
                    self._nav_takeoff=None
                    self._missed_window=True
                    self.log("    原地抓绳未确认离地，停止连续补跳，重新对位")
                    return False
            else:
                self.kb.press("down")
                time.sleep(0.45)
                self.kb.release("down")
                if self.read().on_ladder:
                    return True
            time.sleep(0.2)
            st = self.wait_stable(1.0)
            if st.on_ladder:
                return True
            self.log(f"    抓梯子失败（第 {attempt + 1} 次，x={st.x}，梯子 x={ladder_x}"
                     + (f"，修正 {corr:+.0f}" if corr else "") + "）")
            if guard and st.pid!=origin:
                self.log(f"    原地抓绳已离开 P{origin}，结束本次尝试，按当前落点重新规划")
                return False
            if CLIMB_BLOCK_FAILS and attempt + 1 == CLIMB_BLOCK_FAILS and st.platform is not None:
                self._clear_blockers()
            if aligned:                                      # 对准了还失败，下一次重新对准
                aligned = self.align_to_ladder(timeout=1.0, ladder_x=target, direction=direction, ladder=lad)
        return False

    def _clear_blockers(self):
        """抓梯子受阻时，允许战斗才清理梯子下的怪。"""
        if self.no_fight:
            return
        key = close_key()
        if not key or CLIMB_BLOCK_ATTACK <= 0:
            return
        self.log(f"    抓梯子受阻 → 先清怪 {CLIMB_BLOCK_ATTACK:.1f} 秒")
        self.kb.release_all()
        t0 = time.time()
        i = 0
        while time.time() - t0 < CLIMB_BLOCK_ATTACK:
            mobs = self.nearby_mobs()
            side = mobs[0][1] if mobs else ("left" if i % 2 == 0 else "right")
            if self.attack(key, side) is False:break
            time.sleep(SKILL2_INTERVAL if KEY_SKILL2 else ATTACK_INTERVAL)
            i += 1

    # ---- 梯子位置自动校正：真的爬在梯子上时，小地图读到的 x 和地图资料的梯子 x 差多少 ----
    def ladder_corr(self, lid):
        """这条梯子的校正值；还没爬过的话，用同一张地图其他梯子校正值的中位数（小地图的整体偏差）。"""
        d = self._load_corr()
        k = f"{self.per.md.id}:{lid}"
        if k in d:
            return float(d[k])
        others = sorted(float(v) for kk, v in d.items() if kk.startswith(f"{self.per.md.id}:") and kk.count(":") == 1)
        return others[len(others) // 2] if len(others) >= 2 else 0.0

    def _load_corr(self):
        if not hasattr(self, "_corr"):
            try:
                with open(pick_file("梯子校正.json", "ladder_calib.json"), encoding="utf-8") as f:
                    self._corr = json.load(f)
            except Exception:
                self._corr = {}
            self._corr_dirty = 0
            # #50 小地图 X 改成半格居中后，读到的位置都往右 0.5 格（8px）：旧的梯子位置校正一起 +8，不用重学
            if self._corr and not self._corr.get("_xhalf"):
                import 地图与寻路.地图数据 as _md
                sh = _md.MINI_X_HALF * 16
                for k in list(self._corr):
                    p = k.split(":")
                    if len(p) == 2 and p[0].isdigit() and p[1].isdigit():
                        try:
                            self._corr[k] = round(float(self._corr[k]) + sh, 1)
                        except (TypeError, ValueError):
                            pass
                self._corr["_xhalf"] = 1
                try:
                    with open(_layout.locate("梯子校正.json"), "w", encoding="utf-8") as f:
                        json.dump(self._corr, f, ensure_ascii=False, indent=1)
                except Exception:
                    pass
        return self._corr

    def _learn_ladder(self, st):
        """在梯子上时每次读到位置就学一点（指数平均），累积几次就存档。"""
        if not st.ok or not st.on_ladder or st.ladder is None:
            return
        d = self._load_corr()
        k = f"{self.per.md.id}:{st.ladder.id}"
        off = float(st.x - st.ladder.x)
        if abs(off) > 40:
            return
        d[k] = round(0.9 * float(d.get(k, off)) + 0.1 * off, 1)
        self._corr_dirty += 1
        if self._corr_dirty >= 30:
            self._corr_dirty = 0
            try:
                with open(_layout.locate("梯子校正.json"), "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
            except Exception:
                pass

    def _learn_exit(self, key, h, st, exit_dir):
        """
        跳下梯子落地后：看落点离平台边缘（靠梯子那边）多远，自动调整下次在梯子上爬多高才跳。
        落在边缘（容易被怪撞下去）→ 下次爬高一点；跳过头 → 低一点。存在 梯子校正.json。
        """
        pl = st.platform
        if pl is None or st.x is None:
            return
        inset = (pl.x_max - st.x) if exit_dir == "left" else (st.x - pl.x_min)
        target = EXIT_TARGET_IN or min(90.0, (pl.x_max - pl.x_min) / 2.0)
        nh = h
        if inset < target - 30:
            nh = min(float(EXIT_MAX_ABOVE), h + 20.0)
        elif inset > target + 50:                         # 跳过头（太高 / 太远）也会往下调
            nh = max(20.0, h - 15.0)
        d = self._load_corr()
        if nh != h or key not in d:
            d[key] = round(nh, 1)
            try:
                with open(_layout.locate("梯子校正.json"), "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
            except Exception:
                pass
        self.log(f"    跳下梯子落点：离边缘 {inset:.0f}px（目标约 {target:.0f}px，这次在平台上方 {h:.0f}px 起跳"
                 + (f"，下次改 {nh:.0f}px）" if nh != h else "）"))

    def _upper_gap(self, feet_y, x, exit_dir):
        """要跳上去的那一侧，上一层平台离目标平台多高（px）；没有回传 None。"""
        md = self.per.md
        xs = (x - 200, x) if exit_dir == "left" else (x, x + 200)
        above = [feet_y - p.y for p in md.platforms
                 if p.y < feet_y - 20 and p.x_max >= xs[0] and p.x_min <= xs[1]]
        return min(above) if above else None

    def _safe_rope_drop(self, st, target_pid, side):
        """同一段横移走廊的第一个可落平台必须是目标台。"""
        if st.ladder is None or side not in ("left", "right"):
            return False
        md = self.per.md
        target = next((p for p in md.platforms if p.id == target_pid), None)
        if target is None:
            return False
        x = st.ladder.x
        span = max(48, 0.38 * physics(md)["walk"])
        far = x + (span if side == "right" else -span)
        lo, hi = sorted((x, far))
        margin = max(24, WALK_SAFE_MARGIN)
        if lo < target.x_min + margin or hi > target.x_max - margin:
            return False
        high, low = sorted(target.surface_y_at(v) for v in (lo, hi))
        limit=420 if platform63.role(md,target_pid)=='主平台' else 160
        if high - st.y < 12 or low - st.y > limit:
            return False
        for p in md.platforms:
            left, right = max(lo, p.x_min), min(hi, p.x_max)
            if p.id == target_pid or left > right:
                continue
            top, bottom = sorted(p.surface_y_at(v) for v in (left, right))
            if top <= low and bottom >= st.y - 48:
                return False
        for f in md.raw.get("footholds", {}).values():
            if (abs(f["x1"] - f["x2"]) < 2 and lo + 3 < f["x1"] < hi - 3
                    and min(f["y1"], f["y2"]) < low and max(f["y1"], f["y2"]) > st.y - 48):
                return False
        return True

    def climb(self, target_feet_y, exit_dir, timeout=12.0, stuck_dir=None, uf=1, target_pid=None):
        """
        在梯子上爬到目标高度，再往 exit_dir 跳下梯子。
        exit_dir=None：一直爬到顶/底自己上平台；卡在端点不动（绳子底端在空中）就往 stuck_dir 跳下去。
        """
        t0 = time.time()
        held = next((k for k in ("up", "down") if k in getattr(self.kb, "down", ())), None)   # 抓梯子时已经按着就接着用
        last_y, t_move = None, time.time()
        _exit_h, _exit_key = None, None                  # 这条梯子往这边跳要在平台上方多高起跳（会自动学）
        try:
            landed = 0
            landing_pid = None
            landing_since = None
            rope_seen = None
            last_capture = None
            lateral = None
            climb_direction = None
            while time.time() - t0 < timeout:
                st = self.read()
                capture = getattr(self.per, "frame_captured_at", None)
                if capture is not None and capture == last_capture:
                    time.sleep(0.02)
                    continue
                last_capture = capture
                rope = st.ladder if st.on_ladder else None
                control_x = st.x
                if (rope is not None and rope.id == rope_seen and st.x is not None
                        and not {"left", "right"}.intersection(self.kb.down)
                        and abs(st.x - rope.x) <= self.per.md.world_w / self.per.md.canvas_w):
                    control_x = rope.x
                rope_seen = rope.id if rope is not None else None
                if (st.platform is not None and exit_dir is None and held == "up" and st.y is not None
                        and flow85.needs_exit(st, target_pid, self.per,
                                             self._yolo_climbing(time.time() - 0.25))):
                    landed = 0
                    landing_since = None
                    # 小地图点已经到平台高度（误差几 px），但 YOLO 画面上人物还是爬绳姿态 → 还没真的上去
                    # 往上爬到顶：小地图说『在平台上』，但脚其实还在平台表面下面（挂在绳子顶端）→ 不能算到了，
                    # 上键继续按着；在那里 0.4 秒没动就是绳子顶端没接到平台 → 马上往平台那边跳上去
                    if last_y is None or abs(st.y - last_y) > 3:
                        last_y, t_move = st.y, time.time()
                    elif time.time() - t_move > (0.15 if uf == 0 else 1.5):     # uf=1 卡 1.5 秒才当作上不去（保险）
                        # #43：官方资料说这条绳子顶端出不去（uf=0）→ 到顶一停就往平台那边跳上去
                        # uf=1 的绳子顶端可以直接爬上去：上键继续按着等它上去，不乱跳
                        jd = exit_dir or stuck_dir or "left"
                        self.log(f"    爬到绳子顶端上不去（脚在平台下 {st.y - st.platform.surface_y_at(st.x):.0f}px），马上往{'左' if jd == 'left' else '右'}跳上平台")
                        lateral = jd
                        self.kb.press(jd)
                        time.sleep(0.03)
                        self.kb.tap(KEY_JUMP, 0.10)
                        time.sleep(0.35)
                        self.kb.release(jd)
                        self.kb.release("up")
                        held = None
                        return self.wait_stable(1.5)
                    time.sleep(0.03)
                    continue
                if st.platform is not None:          # 已经离开梯子落在平台上（爬到底/顶）：连续 2 帧确认
                    if landing_pid != st.pid or landing_since is None:
                        landing_since = time.monotonic()
                    landed = landed + 1 if landing_pid == st.pid else 1
                    landing_pid = st.pid
                    top_exit = target_pid == st.pid and exit_dir is None and held == "up"
                    fast_exit63=top_exit and platform63.role(getattr(self.per,'md',None),st.pid)=='通行'
                    if landed >= 2 and (not top_exit or fast_exit63 or time.monotonic() - landing_since >= 0.18):
                        if top_exit:
                            self.log(f"    绳顶出绳确认 P{st.pid}：连续画面确认站台")
                        if target_pid is not None and st.pid != target_pid:
                            self.log(f"    爬绳落台：计划 P{target_pid}，实际 P{st.pid}，重新规划")
                        return st
                    time.sleep(.015 if fast_exit63 else .03)
                    continue
                landed = 0
                landing_since = None
                if not st.on_ladder:
                    time.sleep(0.05)
                    continue
                if exit_dir is None and climb_direction is None:
                    climb_direction = "up" if st.y > target_feet_y else "down"
                side63=None
                if (climb_direction=="down" and target_pid is not None and rope is not None
                        and getattr(st,'scroll_trusted',True)
                        and time.monotonic()>=getattr(self,"_rope_drop_retry_at",0.)):
                    other="right" if stuck_dir=="left" else "left"
                    side63=next((d for d in (stuck_dir,other) if self._safe_rope_drop(st,target_pid,d)),None)
                if side63:
                    self._rope_drop_retry_at = time.monotonic() + 2.0
                    if held:self.kb.release(held)
                    held = None
                    lateral = side63
                    self.log(f"    安全侧跳脱绳：L{rope.id} → P{target_pid}，向{lateral}跳")
                    self.kb.press(lateral)
                    time.sleep(0.04)
                    self.kb.tap(KEY_JUMP, 0.10)
                    time.sleep(0.10)
                    self.kb.release(lateral)
                    lateral = None
                    return self.wait_stable(1.5)
                if last_y is None or abs(st.y - last_y) > 3:
                    last_y, t_move = st.y, time.time()
                elif held and time.time() - t_move > (0.9 if exit_dir is None else 1.2):
                    # 爬不动了：真的到了端点才跳下；半路停住（多半被怪撞到硬直）就放开再按、继续爬，最多再等 3 秒
                    lad_ = st.ladder
                    # 顶端多留一点（有些绳子顶端在平台下面一截，爬到底也上不去，要往旁边跳上去）
                    near_end = lad_ is None or (
                        (climb_direction != "down" and abs(st.y - lad_.y1) <= 90)
                        or (climb_direction != "up" and abs(st.y - lad_.y2) <= 40)
                    )
                    if near_end and lad_ is not None and abs(st.y - lad_.y1) <= 90 and time.time() - t_move < 0.4:
                        time.sleep(0.03)                   # 顶端：0.4 秒没动就跳（不要等 0.9 秒挂在那里给怪撞）
                        continue
                    if not near_end and time.time() - t_move < 4.0:
                        if time.time() - getattr(self, "_mid_stall_log", 0) > 3:
                            self._mid_stall_log = time.time()
                            self.log(f"    爬绳停滞 L{lad_.id}：Y={st.y}，目标Y={target_feet_y}，"
                                     f"停滞 {time.time()-t_move:.2f}s，{held}键={'按住' if held in self.kb.down else '已松'}，"
                                     f"偏移={getattr(st, 'scroll_source', '固定或未知')}；重按继续")
                        k_ = held
                        self.kb.release(k_)
                        time.sleep(0.06)
                        self.kb.press(k_)
                        t_move = time.time() - (0.9 if exit_dir is None else 1.2) + 0.5   # 0.5 秒后再检查
                        continue
                    jd = exit_dir or stuck_dir or "left"
                    if climb_direction == "down" and near_end:
                        self.log(f"    绳尾脱绳：L{lad_.id if lad_ else '?'}，松开下键后向{jd}跳离")
                    else:
                        self.log(f"    爬绳停滞，往{'左' if jd == 'left' else '右'}跳离梯子")
                    self.kb.release(held)
                    held = None
                    lateral = jd
                    self.kb.press(jd)
                    time.sleep(0.05)
                    self.kb.tap(KEY_JUMP, 0.10)
                    time.sleep(0.5)
                    self.kb.release(jd)
                    return self.wait_stable(1.5)
                if exit_dir and _exit_h is None:
                    _exit_key = f"exit:{self.per.md.id}:{int(target_feet_y)}:{exit_dir}"
                    _exit_h = float(self._load_corr().get(_exit_key, max(EXIT_ABOVE, 90)))
                    _exit_h = min(_exit_h, float(EXIT_MAX_ABOVE))
                    if st.ladder is not None:              # 不能高过梯子顶端
                        _exit_h = min(_exit_h, max(EXIT_ABOVE, target_feet_y - st.ladder.y1 - 8))
                    up = self._upper_gap(target_feet_y, control_x, exit_dir)
                    if up is not None:                     # 离上一层平台至少留 EXIT_UPPER_GAP
                        _exit_h = min(_exit_h, max(EXIT_ABOVE, up - EXIT_UPPER_GAP))
                dy = st.y - (target_feet_y - (_exit_h if exit_dir else EXIT_ABOVE))   # 正 = 还在起跳点下方
                # 小地图 y 每格约 16px，所以用一个 24px 的窗口
                if exit_dir and -12 <= dy <= 12:
                    if held:
                        self.kb.release(held)
                        held = None
                    # 方向键一路按到落地，空中才会一直往平台方向飘
                    lateral = exit_dir
                    self.kb.press(exit_dir)
                    time.sleep(0.05)
                    self.kb.tap(KEY_JUMP, 0.10)
                    t1 = time.time()
                    on = 0
                    confirmed_pid = None
                    while time.time() - t1 < 1.4:           # 方向键按到『真的站稳』（连续 3 帧在平台上）才放
                        st = self.read()
                        if st.platform is not None and time.time() - t1 > 0.25:
                            on = on + 1 if st.pid == confirmed_pid else 1
                            confirmed_pid = st.pid
                        else:
                            on, confirmed_pid = 0, None
                        if on >= 3:
                            break
                        time.sleep(0.03)
                    self.kb.release(exit_dir)
                    st = self.wait_stable(1.5)
                    if st.platform is not None and (target_pid is None or st.pid == target_pid):
                        self._learn_exit(_exit_key, _exit_h, st, exit_dir)
                        self.post_land(exit_dir)
                    return st
                want = climb_direction or ("up" if dy > 0 else "down")
                if held != want or want not in self.kb.down:
                    if held:
                        self.kb.release(held)
                    self.kb.press(want)
                    held = want
                time.sleep(0.02)
        finally:
            if lateral:
                self.kb.release(lateral)
            if held:
                self.kb.release(held)
        return self.read()

    def _route_hook(self, st):
        if getattr(self,"bench",None) is not None:return False
        """寻路途中每一步（站在平台上时）：有设 route_hook（回定点顺路捡）就问一下。回传 True＝做了事，要重新规划。"""
        fn = getattr(self, "route_hook", None)
        if fn is None or self.looting:
            return False
        try:
            return bool(fn(st))
        except StopBot:
            raise
        except Exception as e:
            self.log(f"    ⚠ 顺路捡出错：{e}")
            return False

    def clear_mobs(self, facing=None, at=None):
        """
        附近有怪才打（用副技能；没设副技能才用主技能）。
        没侦测到怪就什么都不做 —— 巡图时不会乱放技能。
        at：梯子/起跳点的世界 x。巡逻模式改成只清这个点附近（绳口）的怪。
        """
        if CLEAR_BEFORE_LADDER <= 0:
            return 0
        key = close_key()
        if not key or self.no_fight or (self.looting and LOOT_FIGHT != "all"):
            return 0                            # 巡图中且设定为不在路上打怪 → 直接走
        n = 0
        for _ in range(CLEAR_BEFORE_LADDER * 3):
            self.read()
            mobs = self.nearby_mobs()
            if not mobs:
                break
            self.face(mobs[0][1])
            if not control85.execute(self,key,STOP_EVENT):break
            n += 1
            time.sleep(SKILL2_INTERVAL)
        return n

    def use_graph(self, md):
        if getattr(md, "atlas85", None):
            return True
        if NAV_MODE == "graph":
            return True
        if NAV_MODE == "legacy":
            return False
        return getattr(self,"loot_trace85",None) is not None or len(md.ladders) != 1

    def graph(self, md):
        from 地图与寻路.寻路层 import NavGraph
        set_cur_map(md)
        tele = teleport_skill()
        key = (id(md), SPEED_PCT, JUMP_PCT, SPEED_BONUS, LAYER_COST, str(tele), is_jq_map(md), EXIT_ABOVE, LADDER_RUN_TAKEOFF)
        if getattr(self, "_graph_key", None) != key:
            self._graph = NavGraph(md, physics(md), EXIT_ABOVE, layer_cost=float(LAYER_COST), tele=tele)
            self._graph_key = key
            self._graph.risk = self._load_risk(md)
        return self._graph

    # ---- 路线学习（#25）：每条边记住危险度，存档、半衰期 ROUTE_RISK_HALF 秒 ----
    def _risk_file(self):
        return _risk_records85.location("路线学习.json", _layout.locate("路线学习.json"))

    def _load_risk(self, md):
        now = time.time()
        record = _risk_records85.load(self._risk_file(), md.id, ROUTE_RISK_VER, now, ROUTE_RISK_HALF)
        self._risk_source85 = record
        self._risk_t = {k: now for k in record.risk}
        _risk_records85.notify(self, record.status)
        return record.risk.copy()

    def _save_risk(self, md):
        g = getattr(self, "_graph", None)
        if g is None:
            return
        try:
            self._risk_source85, status = _risk_records85.commit(
                self._risk_file(), md.id, ROUTE_RISK_VER, time.time(), ROUTE_RISK_HALF,
                g.risk, vars(self).get('_risk_source85'))
        except BlockingIOError:
            status = 'conflict'
        except OSError:
            status = 'io'
        except (TypeError, ValueError, OverflowError, RecursionError):
            status = 'invalid'
        _risk_records85.notify(self, status)

    def _learn_edge(self, md, g, e, ok):
        """走完一条边：成功就慢慢降危险度，失败就加。"""
        if not ROUTE_LEARN:
            return
        k = str(e)
        old = g.risk.get(k, 0.0)
        if ok:
            if old > 0:
                g.risk[k] = old * 0.6
                if g.risk[k] < 0.3:
                    g.risk.pop(k, None)
        else:
            st_ = self.read()
            if st_.platform is not None and e.frm[0] == "P" and st_.pid not in (e.frm[1],):
                return                                     # 跑到别的平台去了（多半路上被怪撞走）：不算这条路的错
            g.risk[k] = min(40.0, old + float(ROUTE_RISK_FAIL))
            from 地图与寻路.寻路层 import describe
            self.log(f"    📒 记住：{describe(e)} 容易出事（危险度 {g.risk[k]:.0f}），之后路程差不多就走别条")
        self._save_risk(md)

    def navigate(self, md, target_id, max_steps=30):
        try:
            return self._navigate(md, target_id, max_steps)
        finally:
            ch = getattr(self, "_chained", None)
            self.nav_preview = ()
            self.topo_plan = ((), ())
            self.nav_diagnostic = None
            if ch:                                       # #36 导航结束：留着的方向键一定放掉
                self.kb.release(ch)
                self._chained = None

    @staticmethod
    def _patrol_route_plan(g, start, target_id, x, blocked, now, dynamic=None):
        """Plan with active cooldowns; report when a temporarily blocked path can reopen."""
        for key, until in tuple(blocked.items()):
            if until <= now:
                blocked.pop(key, None)
        def plan(excluded):
            return g.path(start, target_id, x, blocked_edges=excluded, prefer_safe_transfers=True, **({"dynamic85":dynamic} if dynamic else {}))
        path = plan(blocked)
        if path or not blocked:
            return path, None
        # Use the first deadline that actually reopens a route, not an unrelated
        # edge's timer. Never walk down an edge that is still on cooldown.
        for until in sorted(set(blocked.values())):
            later = plan({key for key, deadline in blocked.items() if deadline > until})
            if later:
                return None, until
        return None, None

    def _navigate(self, md, target_id, max_steps=30):
        """用导航图走到 target 平台。每走一步重新规划（被撞、掉下去都会自动改路线）。"""
        from 地图与寻路.寻路层 import describe
        g = self.graph(md)
        if getattr(self,'_drop_graph_g',None) is not g:
            self._drop_graph_g=g
            self._bad_drop={}
            self._drops60={}
            self._bad_until_g={}
        if target_id not in g.plat:
            self.log(f"  ⚠ 这张图没有 P{target_id}")
            return False
        import 战斗与巡逻.巡逻决策 as decisions85
        fails = 0
        trip46 = _nav46(self,"请求",goal=target_id,map_id=getattr(md,"id",None))
        full_patrol = MODE == "platform" and PATROL_STYLE == "full"
        if full_patrol:
            guard60=getattr(self,"guard60",None) if getattr(self,"_patrolling60",False) else None
            cleared_platforms = set()
            travel85=decisions85.Travel()
            retry_edge = None
            clear_travel = getattr(self, "full_patrol_clear_travel", None)
            map_key = str(md.id)
            blocked = (getattr(self, "_full_nav_blocked", {})
                       if getattr(self, "_full_nav_map", None) == map_key else {})
            self._full_nav_map = map_key
            self._full_nav_blocked = blocked
            waited_for_route = False
        self._reposition_n=0
        self._edge_fail = {}
        self._loop_hist = {}
        g.penalty.clear()
        uncertain_since = None
        align_counts={}
        progress85=flow85.Progress()
        steps_left = max_steps
        while steps_left > 0:
            steps_left -= 1
            st = self.read()
            if full_patrol and (not st.ok or (st.platform is None and st.ladder is None)):
                observed = time.monotonic()
                if uncertain_since is None:
                    uncertain_since = observed
                    self.kb.release_all()
                    self._chained = None
                if observed - uncertain_since >= 2.5:
                    self.log(f"    全图巡逻：落台或挂绳未确认，结束去 P{target_id} 的动作，等待定位恢复")
                    return False
                time.sleep(0.05)
                continue
            uncertain_since = None
            if not st.ok:
                time.sleep(0.05)
                continue
            if st.pid == target_id:
                if not full_patrol or (not getattr(st,"on_ladder",False) and st.platform is not None and getattr(st,"scroll_trusted",True)):
                    return True
                self.kb.release_all()
                time.sleep(.05)
                continue
            reconsider=vars(self).get('_reconsider_trip')
            if reconsider and st.platform is not None and reconsider(st):
                self._trip_changed=True
                return None
            if st.platform is not None and not platform63.transit(md,st.pid) and self._route_hook(st):
                continue                                 # 顺路捡了东西：从现在的位置重新规划
            if st.platform is not None:
                start = ("P", st.pid)
            elif st.ladder is not None:
                start = ("L", st.ladder.id)
            else:
                self.wait_stable(1.5)
                continue
            reopen_at = None
            if full_patrol and progress85.expired(start,time.monotonic(),fails+sum(align_counts.values())):
                self.kb.release_all()
                self._chained=self._next_edge=self._drop_try=None
                self.log(f"    去 P{target_id} 连续失败且没有新进展，交回巡逻重新选站")
                return False
            from 地图与寻路.寻路层 import NavGraph
            dynamic=None
            for pair,deadline in tuple(self._bad_until_g.items()):
                if time.monotonic()>=deadline:
                    self._bad_drop.pop(pair,None)
                    self._bad_until_g.pop(pair,None)
            if (isinstance(g,NavGraph) and start[0]=="P" and getattr(st,"scroll_trusted",True)
                    and not getattr(md,"recover85",False) and not getattr(md,"flower85",False)
                    and (getattr(self,"dynamic_loot85",False) is True or (getattr(self,"_patrolling60",False) is True
                         and getattr(self,"loot_trace85",None) is None))):
                dynamic=(getattr(self,"_bad_drop",{}),CROSS_RUNUP,CROSS_TAKEOFF)
            begin46=time.monotonic()
            if full_patrol:
                if isinstance(g,NavGraph):
                    g.route_learner=getattr(getattr(self,"journal",None),"learn",None)
                path, reopen_at = self._patrol_route_plan(g, start, target_id, st.x, blocked, time.monotonic(), dynamic)
            else:
                path = g.path(start, target_id, st.x, **({"dynamic85":dynamic} if dynamic else {}))
            plan46=_nav46(self,"规划" if path else "无路线",pos=st,trip=trip46,goal=target_id,
                          source=start,ms=round((time.monotonic()-begin46)*1000,3),
                          steps=len(path) if path else 0,blocked=len(blocked) if full_patrol else 0)
            if not path:
                self.atlas_plan85 = (time.monotonic(), f"到 P{target_id} 暂无可用路径", ())
                self.kb.release_all()
                self._chained = self._next_edge = None
                if reopen_at is not None:
                    delay = max(0.0, reopen_at - time.monotonic())
                    self.log(f"    从 {start[0]}{start[1]} 到 P{target_id} 的可走路线暂在冷却（约 {delay:.1f} 秒）")
                    if not waited_for_route and delay <= 2.0:
                        waited_for_route = True
                        retry_edge = None
                        if self.wait_watch(delay + 0.05, st.pid):
                            steps_left += 1
                            continue  # Re-read location and plan again once the cooldown is over.
                    return False  # Let full patrol try a different station; this is not a disconnected map.
                if getattr(self,'journal',None):
                    self.journal.event('诊断/地图或路线待检查',target=target_id)
                astra_checks.warn(self,f"从 {start[0]}{start[1]} 找不到路到 P{target_id}（移速 {SPEED_PCT}% 跳跃 {JUMP_PCT}%）")
                return False
            if (full_patrol and retry_edge is not None and retry_edge.frm == start
                    and str(retry_edge) not in blocked):
                e = retry_edge
                self._next_edge = None
            else:
                e = path[0]
                self._next_edge = path[1] if len(path) > 1 else None
            if full_patrol:
                retry_edge = None
                progress85.allow(getattr(e,"cost",0))
                if (isinstance(g,NavGraph) and start[0]=="P" and e.kind=="jump_to_ladder"
                        and LADDER_JUMP_STYLE not in ("tap","hold") and e.dir in ("left","right")):
                    rope=g.lad[e.to[1]]
                    x85=rope.x+self.ladder_corr(rope.id)
                    _,_,launch85=self._launch85(md,st.platform,rope,1 if e.dir=="right" else -1,
                                                x85,float(LADDER_RUN_TAKEOFF))
                    if launch85 is None:
                        self.kb.release_all()
                        self._chained=self._next_edge=None
                        blocked[str(e)]=time.monotonic()+8
                        self.log(f"    {e} 实测速度和绳位无起跳窗，暂避8秒另选路线")
                        continue
                if guard60 and start[0]=="P" and not platform63.transit(md,start[1]):
                    outcome60=guard60(st,e)
                    if outcome60:
                        cleared_platforms.add(start[1])
                        if outcome60=="avoid":
                            blocked[str(e)]=time.monotonic()+6
                        continue
                if (clear_travel is not None and start[0] == "P" and start[1] not in cleared_platforms
                        and not platform63.transit(md,start[1])):
                    cleared_platforms.add(start[1])
                    if clear_travel(st, e.x):
                        steps_left += 1  # 每个平台只暂停一次，下一轮重新验证落点
                        retry_edge = e
                        continue
      
            ch = getattr(self, "_chained", None)
            if ch and not (getattr(e, "dir", None) == ch and e.kind in ("walk_step", "jump_across")):
                self.kb.release(ch)                      # 重新规划后不是同方向的动作：上一步留着的方向键放掉
            self._chained = None
            plan = path if e is path[0] else [e]
            import 地图与寻路.地图导航规则 as atlas85
            rules85 = getattr(md,'atlas85',None)
            pref85 = atlas85.preferences(rules85, ("P",target_id), getattr(md,"recover85",False)) if rules85 else {}
            reason85 = ("回正" if getattr(md,"recover85",False) else "指定") if atlas85.match(e,pref85) else (
                "替代路线" if atlas85.name(start) in pref85 else "自动寻路")
            self.atlas_plan85 = (time.monotonic(), reason85, tuple(plan))
            self.nav_preview = g.preview(plan, st.x, st.y) if st.x is not None and st.y is not None else ()
            arcs = []
            segment = 0
            for leg in plan:
                if leg.frm[0] == "P" and leg.x is not None:
                    segment += 1
                if leg.kind=="rope_transfer":
                    segment+=17
                    continue
                if leg.extra.get("launches85"):
                    segment+=16
                    continue
                if leg.kind in ("jump_up", "jump_across", "jump_to_ladder", "down_jump"):
                    arcs.append(segment)
                segment += 1
            self.topo_plan = (self.nav_preview, tuple(arcs))
            self.nav_diagnostic = (e, (st.x, st.y), None, None)
            self.log(f"  {st} → {describe(e)}" + (f"（还有 {len(path) - 1} 步）" if len(path) > 1 else ""))
            hp0 = st.hp
            self._nav_takeoff = None
            try:
                started_edge = time.monotonic()
                action46=_nav46(self,"动作",pos=st,trip=trip46,plan=plan46,goal=target_id,
                            edge=str(e),source=start,expected=e.to,retry=e is not path[0])
                resume_before=getattr(self,"resumed_t",0)
                self.per.in_transfer=e.kind not in ("walk","walk_step")
                self.per.precision_active=full_patrol and e.kind in ("down_jump","teleport","drop","grab","jump_across","jump_up","jump_to_ladder")
                self._route_key="起跳/跨台/"+str(e)
                self._route_hp=hp0
                self._air_hit85=self._reverse85=False
                self._route_origin=st.pid
                self._route_adjust=0
                self._route_launch_age=0.
                self._rope_attempt85=None
                self._rope_verified85=None
                self._route_interrupted=False
                try:
                    self._missed_window=False
                    self._no_launch85=False
                    self._reposition_n=align_counts.get(str(e),0)
                    self._route_retry60=getattr(self,"_edge_fail",{}).get(str(e),0) if full_patrol else 0
                    journal=getattr(self,'journal',None)
                    if (full_patrol and clear_travel and getattr(self,"_patrolling60",False) is True
                            and not getattr(md,"recover85",False) and not getattr(md,"flower85",False)
                            and start[0]=="P" and not platform63.transit(md,start[1])
                            and e.kind in ("down_jump","jump_across","jump_up","grab","jump_to_ladder")):
                        self._ground_walk85=(travel85,start[1],resume_before)
                    if journal:
                        if action46 is not None:self._action46=action46
                        with journal.doing("寻路"):self.run_edge(g,e,st)
                    else:self.run_edge(g,e,st)
                finally:
                    if action46 is not None:self._action46=None
                    self._ground_walk85=None
                    self._approach_until85=0.
                    self.per.in_transfer=False
                    self.per.precision_active=False
                    self._reposition_n=0
                    self._route_retry60=0
            except decisions85.YieldTravel:
                _nav46(self,"途中复核",action46)
                self.kb.release_all()
                self._chained=self._next_edge=self._drop_try=None
                current85=self.read()
                if (decisions85.available(self,current85,start[1],resume_before) and not STOP_EVENT.is_set()
                        and self._game_focused()):
                    if journal:journal.event("途中复核",reason="发现新怪群")
                    self.log(f"赶路复核 P{start[1]}：前方新怪群，暂缓换层")
                    clear_travel(current85,e.x)
                    travel85.last=time.monotonic()
                steps_left+=1
                retry_edge=None
                continue
            except StopBot:
                _nav46(self,"停止",action46)
                raise
            except Exception as ex:                          # 单一步骤出错不要让整个挂机停掉
                _nav46(self,"动作异常",action46,reason=type(ex).__name__)
                self._route_interrupted=True
                self.log(f"    ⚠ 动作失败：{ex}")
            after = self.read()
            if full_patrol and (self._route_interrupted or getattr(self,"resumed_t",0)!=resume_before):
                self.kb.release_all()
                self._chained = self._drop_try = None
                _nav46(self,"中断",action46)
                # Interrupted input or resuming a session provides no edge outcome.
                if getattr(self, "_transfer_trace", None) is not None:
                    self._trip_changed=True
                    return None
                return False
            now=flow85.arrival85(after,e.to,self._rope_verified85)
            _nav46(self,"落点",action46,after,trip=trip46,actual=now,expected=e.to,
                   goal=target_id,takeoff=self._nav_takeoff,ms=round((time.monotonic()-started_edge)*1000,2))
            if (full_patrol and e.to[0]=="L" and flow85.passed_rope85(
                    e,self._next_edge,now,self._rope_verified85,after,
                    getattr(after,"position_time85",None) or getattr(self.per,"frame_captured_at",None),
                    time.monotonic())):
                self.kb.release_all()
                self._chained=self._next_edge=self._drop_try=None
                self.topo_trace=(time.monotonic(),self._nav_takeoff,(after.x,after.y),True)
                _nav46(self,"绳梯越站",action46)
                if journal:journal.event("绳梯已越站",ladder=e.to[1],landed=after.pid)
                if after.pid==target_id:return True
                continue
            if (full_patrol and guard60 and not self._route_interrupted and
                    getattr(self,"resumed_t",0)==resume_before):
                hurt60=USE_HP_CHECK and hp0 is not None and after.hp is not None and after.hp<hp0-.01
                self.threats60.fallen(after,e,time.monotonic(),hurt60,now!=e.to)
            if (full_patrol and after.ok and now == ("P",target_id) and now != e.to
                    and not after.on_ladder and getattr(after,"scroll_trusted",True)):
                self.kb.release_all()
                self._chained = self._drop_try = None
                self.topo_trace = (time.monotonic(), self._nav_takeoff, (after.x,after.y), True)
                _nav46(self,"提前到站",action46)
                self.log(f"    导航提前到站 P{target_id}，跳过中间站 {e.to}，不计单步失败")
                return True
            if (full_patrol and e.kind=="grab" and e.dir=="up" and self._nav_takeoff is None
                    and now==start and not self._route_interrupted and getattr(self,"resumed_t",0)==resume_before):
                self._missed_window=True
            attempt85=getattr(self,"_rope_attempt85",None) if e.to[0]=="L" else None
            rope_reason85=None
            if e.to[0]=="L" and now!=e.to:
                stamp85=getattr(after,'position_time85',None) or getattr(self.per,'frame_captured_at',None)
                stale85=(not after.ok or not getattr(after,'scroll_trusted',True)
                    or self._route_launch_age>.22 or (stamp85 is not None and not 0<=time.monotonic()-stamp85<=.35))
                hit85=self._air_hit85 or bool(USE_HP_CHECK and hp0 is not None and after.hp is not None and after.hp<hp0-.01)
                wrong85=bool(now and now[0]=="L")
                if attempt85:
                    rope_reason85=attempt85.reason(stale=stale85,hit=hit85,wrong=wrong85,
                                                   interrupted=self._route_interrupted)
                elif wrong85 or hit85 or stale85:
                    rope_reason85="定位过期或不可信" if stale85 else ("受击干扰" if hit85 else "抓到其他绳梯")
                else:
                    rope_reason85="未找到起跳区间或对位未完成" if self._missed_window else "未确认爬升"
                if self._reverse85 and not (hit85 or stale85 or wrong85 or self._route_interrupted):
                    rope_reason85="反向位移，疑似击退"
                prefix85="未起跳" if self._missed_window else "未到达"
                self.log(f"    L{e.to[1]} {prefix85} · {rope_reason85}")
                if journal and hasattr(journal,'event'):
                    journal.event("绳梯诊断",edge=str(e),reason=rope_reason85,stage=prefix85,
                                  data=vars(attempt85) if attempt85 else {})
            if (full_patrol and self._missed_window and after.ok and now==start
                    and start[0]=="P" and not after.on_ladder):
                self.kb.release_all()
                key=str(e)
                align_counts[key]=n=align_counts.get(key,0)+1
                _nav46(self,"重新对位",action46,attempt=n,reason="错过起跳窗")
                action63="下跳" if e.kind=="down_jump" else "抓绳"
                self.log(f"    {action63}重新对位 {n}/3，未起跳，不计失败")
                if e.kind=='down_jump' and n>=2:
                    blocked[key]=time.monotonic()+1.5
                    align_counts.pop(key,None)
                    retry_edge=None
                    continue
                if n<3 and not self._no_launch85:
                    retry_edge=e
                else:
                    delay63=3 if e.kind=="down_jump" else 8
                    blocked[key]=time.monotonic()+delay63
                    align_counts.pop(key,None)
                    self.log(f"    连续错过起跳窗，暂避该步 {delay63} 秒")
                continue
            align_counts.pop(str(e),None)
            why=rope_reason85 or ("到达" if now==e.to else "落点偏离")
            elapsed = time.monotonic() - started_edge
            if full_patrol and e.kind in ("grab","jump_across","jump_up","jump_to_ladder"):
                age=max(self._route_launch_age,time.monotonic()-(getattr(self.per,"frame_captured_at",None) or time.monotonic()))
                hit=USE_HP_CHECK and hp0 is not None and after.hp is not None and after.hp<hp0-.01
                target=next((pl for pl in getattr(md,"platforms",()) if pl.id==e.to[1]),None) if e.kind=="jump_across" else None
                why,delta=precision.classify(e,after,now==e.to,self._nav_takeoff,hit,age,target)
                if rope_reason85:why,delta=rope_reason85,0
                if self._route_interrupted or getattr(self,'resumed_t',0)!=resume_before:
                    why,delta="操作中断",0
                if now!=e.to:
                    self.log(f"    寻路诊断 {e} · {why} · 延迟{self._route_lag()*1000:.0f}ms 帧龄{age*1000:.0f}ms 修正{self._route_adjust:+.0f}px")
                if (journal and getattr(journal,"valid",False) and now and elapsed<20 and not getattr(self.kb,"dry",False)
                        and self._nav_takeoff and e.kind=="jump_across" and (why=="到达" or delta)):
                    journal.learn.add(self._route_key,self._route_adjust+delta,0,int(now==e.to))
            if getattr(self,'bench',None) is not None:
                self.bench.add(e,now==e.to,elapsed,why)
            self.nav_diagnostic = (e, (st.x, st.y), (after.x, after.y) if after.ok else None, self._nav_takeoff)
            self.topo_trace = (time.monotonic(), self._nav_takeoff, self.nav_diagnostic[2], now == e.to)
            if full_patrol and now!=e.to and rope_reason85 in ("受击干扰","反向位移，疑似击退"):
                self.kb.release_all()
                self._chained=self._next_edge=None
                fails+=1
                blocked[str(e)]=time.monotonic()+1.2
                if fails>=5:return False
                continue
            recordable=flow85.recordable85(after,now,elapsed,getattr(self.kb,"dry",False),
                           self._route_interrupted or getattr(self,"resumed_t",0)!=resume_before)
            if recordable:
                try:
                    astra_terrain.record(md.id,e,now,elapsed)
                except OSError as err:
                    log_throttled("rope_write",f"绳梯统计保存失败 {err}",every=60)
            _nav46(self,"判定",action46,recordable=bool(recordable),matched=now==e.to,reason=why)
            if full_patrol and recordable:
                if getattr(self,"journal",None):
                    self.journal.edge(e,now==e.to,elapsed,self._nav_takeoff,after,reason=why)
                if (e.kind=="down_jump" and self._drop_try and not self._route_interrupted
                        and self._drop_try[:2]==(e.frm,e.to) and now[0]=="P"):
                    point = self._drop_try[2]
                    seconds = round(time.monotonic()-self._drop_start60,3)
                    if not hasattr(self,"_drops60"):
                        self._drops60 = {}
                    history = self._drops60.setdefault((e.frm,e.to),[])
                    history.append((point,now==e.to,seconds))
                    del history[:-12]
                    self.log(f"下跳实测 {e.frm} → {e.to} 起跳 x={point:.0f} 落点 {now} 耗时 {seconds}s")
                    from 地图与寻路.下跳验证 import remember
                    land_x=getattr(after,'x_raw',None)
                    if land_x is None:land_x=after.x
                    delta_g=None
                    if e.extra.get('drop85') and getattr(after,'scroll_trusted',True):
                        delta_g=remember(g,e,point,land_x,now==e.to)
                        if delta_g is not None and abs(delta_g)>40 and now!=e.to:
                            self._drop_drift_g=True
                            blocked[str(e)]=time.monotonic()+1.5
                    if journal:
                        journal.event("下跳实测",edge=str(e),x=point,seconds=seconds,success=now==e.to,
                                      land_x=land_x,land_pid=now[1],delta_x=delta_g,window=e.extra.get('drop85'))
                self.nav_stats = g.record(e, elapsed, now == e.to, st.x)
                self.log(f"路线统计 {e} 本次{elapsed:.2f}s {self.nav_stats}")
            if now != e.to:
                carry = getattr(self, "_chained", None)
                if carry:
                    self.kb.release(carry)
                    self._chained = None
                raw_x = getattr(after, "x_raw", after.x)
                scroll = getattr(after, "scroll", None)
                captured = getattr(self.per, "frame_captured_at", None)
                age = f"{max(0, time.monotonic() - captured) * 1000:.0f}ms" if captured is not None else "未知"
                from 数据与分析.证据复盘 import record as _record_review85
                _nav46(self,"重规划",action46,reason="落点偏差" if now else "落点未确认",actual=now)
                _record_review85(getattr(self,"journal",None),"重规划",reason="落点偏差" if now else "落点未确认",
                                 target=str(e.to),actual=str(now),edge=str(e))
                self.log(f"    导航落点：目标 {e.to}，实际 {now or '未确认'}，重新规划"
                         f"｜起跳={self._nav_takeoff}，落点原始X={raw_x}／定位=({after.x},{after.y})，"
                         f"画面年龄={age}，小地图偏移及分数={scroll}，来源={getattr(after, 'scroll_source', '固定或未知')}")
            if full_patrol and now != e.to:
                if (e.kind == "down_jump" and self._drop_try and recordable
                        and not getattr(self,'_drop_drift_g',False)):
                    self._drop_failed(self._drop_try)
                self._drop_try = None
                key = str(e)
                tries = self._edge_fail[key] = self._edge_fail.get(key, 0) + 1
                fails += 1
                same_platform = after.ok and not after.on_ladder and now == start and start[0] == "P"
                rope_jump = e.kind == "jump_to_ladder" or (e.kind == "grab" and e.dir == "up")
                recent=list(getattr(g,"samples",{}).get(key,()))[-6:]
                repeated=len(recent)>=3 and not any(row[0] for row in recent[-3:])
                limit = 1 if repeated else (3 if same_platform and rope_jump else 2)
                if (same_platform and rope_jump and tries<limit and (tries==2 or elapsed>=5 or (tries==1 and len(recent)>=3 and sum(not r[0] for r in recent)>=2))
                        and after.x is not None and isinstance(g,NavGraph)):
                    alternate=g.path(start,target_id,after.x,blocked_edges=set(blocked)|{key},
                                     prefer_safe_transfers=True)
                    if alternate:
                        limit=tries
                        self.log(f"    抓绳近期反复失败，改走备选路径 {alternate[0]}")
                from 配置与维护.专项规则 import matches
                if (same_platform and tries < limit and e.kind in ("jump_up","jump_across")
                        and matches("jump_retry",getattr(md,"id",""),start[1])
                        and after.x is not None and isinstance(g,NavGraph)
                        and (elapsed>=5 or sum(not r[0] for r in recent)>=2)):
                    alternate=g.path(start,target_id,after.x,blocked_edges=set(blocked)|{key},
                                     prefer_safe_transfers=True)
                    if alternate and str(alternate[0])!=key:
                        limit=tries
                        self.log(f"    P16 跳跃未离站，优先备选路径 {alternate[0]}")
                if same_platform and tries < limit:
                    if tries == 1 and clear_travel is not None and not platform63.transit(md,start[1]):
                        clear_travel(after, e.x)
                    self.log(f"    全图巡逻：仍在原平台，重试 {describe(e)}（已失败 {tries}/{limit} 次）")
                    # A failed drop invalidates its target window, so use the fresh route.
                    retry_edge = None if e.kind=='down_jump' else e
                if tries >= limit:
                    cooldown=90 if repeated else 45
                    if e.kind=="down_jump" and platform63.role(md,start[1])=='辅助':
                        cooldown=6 if repeated else 3
                    blocked[key] = time.monotonic()+cooldown
                    retry_edge=None
                    self.log(f"    全图巡逻：{describe(e)} 本轮失败 {tries} 次，最近{len(recent)}次成功{sum(int(r[0]) for r in recent)}次，暂避{cooldown}秒")
                if fails >= 5:
                    self.log(f"    全图巡逻：到 P{target_id} 已失败 {fails} 次，结束本站寻路")
                    return False
                continue
            # 被怪撞到：掉血、或旁边贴着怪而没到目标 → 不算这条路失败，直接重新规划
            if now != e.to:
                hit = (USE_HP_CHECK and hp0 is not None and after.hp is not None and after.hp < hp0 - 0.01)
                if not hit:
                    try:
                        hit = any(abs(dx) <= 80 and -90 <= dy <= 30 for dx, dy in (self.mobs_rel() or []))
                    except Exception:
                        hit = False
                if hit:
                    self._drop_try = None
                    self._hit_n = getattr(self, "_hit_n", 0) + 1
                    self.log("    💥 被怪撞到/旁边有怪，不算这条路失败，重新规划")
                    if e.kind in ("grab", "jump_to_ladder") and self._hit_n % 2 == 0:
                        try:
                            self._clear_blockers()
                        except StopBot:
                            raise
                        except Exception:
                            pass
                    continue
            if full_patrol:
                self._edge_fail.pop(str(e), None)
            if not (e.to[0]=="L" and (self._missed_window or rope_reason85 in ("受击干扰","定位过期或不可信","操作中断"))):
                self._learn_edge(md, g, e, now == e.to)
            if e.kind == "down_jump" and now != e.to and getattr(self, "_drop_try", None):
                self._drop_failed(self._drop_try)
            self._drop_try = None
            # 循环侦测：同一招 30 秒内用了 3 次以上（状态来回跳、每次都不算『原地失败』）→ 当成失败换路
            k_loop = str(e)
            tnow = time.time()
            hist = [t for t in self._loop_hist.get(k_loop, []) if tnow - t < 30.0] + [tnow]
            self._loop_hist[k_loop] = hist
            if len(hist) >= 3 and now != e.to:
                g.penalty[k_loop] = g.penalty.get(k_loop, 0.0) + 100.0
                self._loop_hist[k_loop] = []
                astra_checks.warn(self,f"路径反复失败 {describe(e)}")
                fails += 1
                self.log(f"    🔁 {describe(e)} 30 秒内重复 {len(hist)} 次都没成功 → 这招先停用，改走别条路　失败 {fails} 次")
                if fails >= 7:
                    return False
                continue
            if now == start:
                fails += 1
                k = str(e)
                tries = self._edge_fail.get(k, 0) + 1
                self._edge_fail[k] = tries
                # 同一招失败 2 次就这次导航不再用它，改走别条路
                g.penalty[k] = g.penalty.get(k, 0.0) + (100.0 if tries >= 2 else 6.0)
                self.log(f"    没有到 {e.to[0]}{e.to[1]}（x={after.x}），"
                         + ("这招先停用，改走别条路" if tries >= 2 else "再试一次") + f"　失败 {fails} 次")
                if fails == 3:
                    self._escape("wiggle")                    # 第一级：反方向走一下 + 跳
                elif fails == 5:
                    self._escape("drop")                      # 第三级：直接往下跳，换个地方重新规划
                if fails >= 7:
                    return False
        return False

    def _escape(self, level):
        """分级脱困。wiggle：往反方向走 0.4 秒再跳一下；drop：下跳到下面的平台（下面没平台就往旁边跳）。"""
        st = self.read()
        self.kb.release_all()
        if level == "wiggle":
            d = random.choice(["left", "right"])
            if st.ok and st.platform is not None:
                d = "left" if st.x > st.platform.center_x else "right"     # 往平台中间方向
            self.log(f"    脱困：往{'左' if d == 'left' else '右'}走一下再跳")
            self.kb.press(d)
            time.sleep(0.4)
            self.kb.tap(KEY_JUMP, 0.10)
            time.sleep(0.3)
            self.kb.release(d)
        else:
            below = platform_below(self.per.md, st.platform, st.x) if st.ok and st.platform else None
            if below is not None:
                self.log(f"    脱困：下跳到 P{below.id} 重新规划")
                self.down_jump()
            elif st.ok:
                self.log("    脱困：往旁边跳")
                d = random.choice(["left", "right"])
                self.kb.press(d)
                self.kb.tap(KEY_JUMP, 0.10)
                time.sleep(0.4)
                self.kb.release(d)
        self.wait_stable(1.5)

    def _pulse_walk(self, x, tol, pl, timeout, *, patrol_should_yield=None):
        """短平台上移动：每次轻点方向键 SHORT_PULSE 秒，放开等滑步停住再看位置，不长按（#35）。"""
        x = min(max(x, pl.x_min + 10), pl.x_max - 10)      # #54 窄平台边缘留 10px（参考 8～12）
        t0 = time.time()
        while time.time() - t0 < timeout:
            st = self.read()
            if not st.ok:
                time.sleep(0.05)
                continue
            if st.platform is None or st.pid != pl.id:
                return False
            if patrol_should_yield is not None and patrol_should_yield(st):
                return False
            dx = x - st.x
            if abs(dx) <= max(tol, 6):
                return True
            d = "right" if dx > 0 else "left"
            self.kb.release("left")
            self.kb.release("right")
            pulse = float(SHORT_PULSE)
            if not getattr(st,"on_ladder",False) and getattr(st,"scroll_trusted",True):
                speed=self._walk60()
                room=pl.x_max-st.x if dx>0 else st.x-pl.x_min
                pulse=flow85.pulse(pulse,abs(dx),room,speed,tol)
            self.kb.tap(d, pulse)
            time.sleep(float(SHORT_SETTLE))
        return False

    def _drop_x(self, e, st):
        """下跳点：在可以下跳的区间里挑离自己最近的位置，避开之前在这段失败过的点（左右 24px）。"""
        lo, hi = e.extra.get("lo", e.x), e.extra.get("hi", e.x)
        bad = getattr(self, "_bad_drop", {}).get((e.frm, e.to), [])
        here = st.x if st.ok and st.x is not None else e.x
        cands = []
        x = lo
        while x <= hi + 0.1:
            if all(abs(x - b) > 24 for b in bad):
                cands.append(x)
            x += 8
        if not cands:
            return e.x
        return min(cands, key=lambda c: abs(c - here))

    def _drop_failed(self, x_key):
        frm, to, x = x_key
        bad = getattr(self, "_bad_drop", None)
        if bad is None:
            bad = self._bad_drop = {}
        lst = bad.setdefault((frm, to), [])
        lst.append(x)
        vars(self).setdefault('_bad_until_g',{})[frm,to]=time.monotonic()+30
        del lst[:-6]
        self.log(f"    下跳点 x={int(x)} 没落到 {to[0]}{to[1]}，这个点先不用")

    def run_edge(self, g, e, st):
        self._drop_drift_g=False
        self._drop_try = None  # 对位失败提前返回时，不沿用上一次起跳点
        import 战斗与巡逻.巡逻决策 as decisions85
        k = e.kind
        if k in ("walk_step", "walk_off"):
            self._walk_through(e)
        elif k == "down_jump":
            choice=e.extra.get("drop85")
            x=choice[0] if choice else self._drop_x(e,st)
            if choice or (MODE=="platform" and PATROL_STYLE=="full"):
                if choice:
                    from 地图与寻路.下跳验证 import approach_window
                    x,lo,hi=choice
                    raw=getattr(st,"x_raw",None)
                    stop_in=approach_window(lo,hi,st.x if raw is None else raw)
                else:
                    lo, hi = e.extra.get("lo", x), e.extra.get("hi", x)
                    lo,hi=drop_window(g,e,x,lo,hi,getattr(self,"_bad_drop",{}).get((e.frm,e.to),()))
                    pair60 = (e.frm,e.to)
                    lo,hi = patrol60.drop_band(lo,hi,getattr(self,"_bad_drop",{}).get(pair60,()),
                                                getattr(self,"_drops60",{}).get(pair60,()),
                                                lambda v:g.can_drop_at(e,v))
                    if hi>lo:x=(lo+hi)/2
                    if hi-lo>=48:
                        stop_in=(lo+16,hi-16)
                    else:
                        stop_in=(lo,hi) if hi>lo else (lo-8,hi+8)
                self.kb.release_all()
                direct65=None if choice else platform63.drop65(self.per.md,st,e.to[1],lo,hi,lambda q:g.can_drop_at(e,q))
                if choice:
                    raw=getattr(st,"x_raw",None)
                    x=max(stop_in[0],min(x,stop_in[1]))
                    direct65=(raw if raw is not None and stop_in[0]<=raw<=stop_in[1]
                              and g.can_drop_at(e,raw) else None)
                if direct65 is not None:
                    x=direct65
                speed85=getattr(g,"ph",{}).get("walk") if choice else None
                if choice and vars(self).get("_ground_walk85"):speed85=self._walk60()
                seconds85=decisions85.budget(x-st.x,speed85,2.8) if choice else 2.8
                arrived = direct65 is not None or self.walk_to_x(x, stay_on=st.pid, timeout=seconds85, fixed_return=True,
                                         stop_in=stop_in, stop_raw=True)
                if arrived:
                    time.sleep(0.09)  # 松开方向后的新画面，再验原始坐标及首个落点
                aligned = self.read()
                launch_x = getattr(aligned, "x_raw", aligned.x)
                if (not arrived or not aligned.ok or aligned.on_ladder or aligned.pid != st.pid
                        or not getattr(aligned, "scroll_trusted", True) or launch_x is None
                        or not (lo <= launch_x <= hi if hi > lo else abs(launch_x - lo) <= 8)
                        or (choice and (STOP_EVENT.is_set() or not self._game_focused()))
                        or (choice and any(abs(launch_x-b)<=24 for b in getattr(self,"_bad_drop",{}).get((e.frm,e.to),())))
                        or not g.can_drop_at(e, launch_x)):
                    self._missed_window=True
                    self.log(f"    下跳对位未确认：原始X={launch_x}，当前P={aligned.pid}，目标窗口 [{lo:.0f}, {hi:.0f}]")
                    return
                self._drop_try = (e.frm, e.to, launch_x)
                self._drop_start60 = time.monotonic()
            else:
                self._drop_try = (e.frm, e.to, x)
                self.walk_to_x(x, tol=min(18, self._align_tol(st.pid, e.to[1], 16)), stay_on=st.pid)
            if choice:
                self._drop_guard_g=(g,e,*stop_in)
            try:
                self.down_jump()
            finally:
                self._drop_guard_g=None
        elif k == "jump_up":
            vertical85="up85" in e.extra
            if not vertical85 and not self.walk_to_x(e.x, tol=self._align_tol(st.pid, e.to[1], 14), stay_on=st.pid):
                return
            self.kb.release_all()
            time.sleep(0.15)
            if vertical85 or e.extra.get("vertical_only"):
                from 地图与寻路.平台转移 import vertical
                aligned=self.read()
                raw=getattr(aligned,"x_raw",None)
                if raw is None: raw=aligned.x
                target=g.plat[e.to[1]]
                if (not aligned.ok or aligned.on_ladder or aligned.pid!=st.pid or raw is None
                        or not getattr(aligned,"scroll_trusted",True)
                        or (vertical85 and (not vertical(g,e,raw) or STOP_EVENT.is_set() or not self._game_focused()))
                        or not target.x_min+8<=raw<=target.x_max-8
                        or g._first_above(raw,g.s(st.platform,raw),exclude=st.platform) is not target
                        or g.s(st.platform,raw)-g.s(target,raw)>g.ph["height"]*.80):
                    self.log(f"    原地上跳重新对位 P{st.pid}→P{target.id}，实测 X={raw}")
                    return
            tw = None if vertical85 else e.extra.get("toward")
            if tw:                                   # 起跳时往平台内侧带一点，落点不会刚好在边缘
                self.kb.press(tw)
            self.kb.tap(KEY_JUMP, 0.10)
            time.sleep(0.15)
            if tw:
                self.kb.release(tw)
            time.sleep(0.2)
            self.wait_stable(1.5)
        elif k == "jump_across":
            m = CROSS_TAKEOFF
            launch = e.x - m if e.dir == "right" else e.x + m
            if MODE == "platform" and PATROL_STYLE == "full":
                self.jump_across(launch, e.dir, e.to[1], raw_edge=e.x)
            else:
                self.jump_across(launch, e.dir, e.to[1])
        elif k == "grab":
            L = g.lad[e.to[1]]
            self.clear_mobs(at=L.x)
            self._rope_verified85=self._grab_or_jump(L, e.dir, st)
        elif k == "jump_to_ladder":
            L = g.lad[e.to[1]]
            m = int(edge_margin())
            takeoff = e.x - m if e.dir == "right" else e.x + m
            launch=rope85.select(e.extra.get("launches85",()),st.x)
            if launch:takeoff=launch.x
            if LADDER_JUMP_STYLE not in ("tap", "hold"):      # 边走边跳：不先走到边缘停下
                self.clear_mobs(e.dir, at=self.read().x)
                self._rope_verified85=self.jump_to_ladder(e.dir, ladder_x=L.x, ladder=L)
            elif self.walk_to_x(takeoff, tol=6 if launch else 12, stay_on=st.pid):
                if not launch:self.step_back_from_edge(st.platform, e.dir)
                self.clear_mobs(e.dir, at=self.read().x)
                self._rope_verified85=self.jump_to_ladder(e.dir, ladder_x=L.x, ladder=L)
        elif k == "rope_transfer":
            self._rope_verified85=self._transfer_rope(e)
        elif k == "climb_exit":
            L = g.lad[e.frm[1]]
            tgt = g.plat[e.to[1]]
            side = "right" if tgt.center_x > L.x else "left"
            landed=self.climb(e.y, e.dir, stuck_dir=side, uf=getattr(L, "uf", 1), target_pid=tgt.id)
            next63=getattr(self,'_next_edge',None)
            if (getattr(self,'_patrolling60',False) and landed is not None and next63
                    and next63.kind=='jump_across' and next63.frm==e.to and landed.pid==tgt.id
                    and platform63.step_jump(self.per.md,landed,next63.to[1],next63.dir,next63.x)
                    and not STOP_EVENT.is_set() and not self._route_interrupted):
                self.log(f'台阶连续通行 P{tgt.id} → P{next63.to[1]}，直接向内起跳')
                self._route_key="起跳/跨台/"+str(next63)
                self.per.precision_active=True
                self._step_from63=tgt.id
                try:
                    result=self.jump_across(next63.x,next63.dir,next63.to[1],raw_edge=next63.x)
                    self.log(f'台阶落点 P{getattr(result,"pid",None)}，目标 P{next63.to[1]}')
                finally:
                    self._step_from63=None
        elif k == "portal":                                  # 图内传送门（#33）：走到门口按上
            if self.walk_to_x(e.x, tol=10, stay_on=st.pid, timeout=6):
                self.kb.release_all()
                time.sleep(0.08)
                self.kb.tap("up", 0.12)
                time.sleep(0.7)
                self.wait_stable(1.5)
        elif k == "teleport":                                # 瞬移（#34）
            self._teleport(e, st)

    def _transfer_rope(self, edge):
        """在源绳上对齐起跳高度，跳向目标绳并验证抓取。"""
        deadline = time.monotonic() + 5.0
        resumed = getattr(self, "resumed_t", 0.0)
        held = None
        self.kb.release_all()
        try:
            while time.monotonic() < deadline:
                st = self.read()
                if getattr(self, "resumed_t", 0.0) != resumed:
                    return False
                if not st.ok:
                    self.kb.release_all()
                    return False
                if not st.on_ladder or st.ladder is None or st.ladder.id != edge.frm[1]:
                    return False
                if not getattr(st,"scroll_trusted",True) or st.y is None:return False
                delta = edge.y - st.y
                if abs(delta) <= 16:
                    stamp=getattr(st,"position_time85",None) or getattr(self.per,"frame_captured_at",None)
                    if not stamp or not 0<=time.monotonic()-stamp<=.22 or not same_observation85(self.per,st,stamp):return False
                    dest=next((l for l in self.per.md.ladders if l.id==edge.to[1]),None)
                    if dest is None or not rope85.intersects(dest,rope85.crossing(
                            physics(self.per.md),st.y,abs(dest.x-st.ladder.x))):return False
                    if held:
                        self.kb.release(held)
                    self.log(f"    绳间转移 L{edge.frm[1]}→L{edge.to[1]}，起跳 y={st.y}")
                    self._nav_takeoff = (st.x, st.y)
                    self.kb.press(edge.dir)
                    jumped_at = time.monotonic()
                    self.kb.tap(KEY_JUMP, 0.07)
                    caught = self._air_grab(edge.dir, jumped_at, ladder_id=edge.to[1],
                                            departing_ladder_id=edge.frm[1])
                    if not caught:
                        return False
                    return self._verify_rope_climb(dest, "up", resumed)
                direction = "down" if delta > 0 else "up"
                if held != direction:
                    if held:
                        self.kb.release(held)
                    self.kb.press(direction)
                    held = direction
        finally:
            self.kb.release_all()
        return False

    def _teleport(self, e, st):
        """方向键和瞬移键几乎同时按（方向最多早 15ms），瞬移键按住 60ms 防被吞；
        左右瞬移先走到起点（走的时候方向键不放，直接接瞬移）；上下瞬移在重叠区站好再按。"""
        tl = teleport_skill()
        if not tl:
            return
        if e.dir in ("left", "right"):
            self.walk_to_x(e.x, tol=14, stay_on=st.pid, timeout=5)
            if MODE=="platform" and PATROL_STYLE=="full" and hasattr(self.kb,"route_chord"):
                self._transfer25(e.dir,tl["key"],.06,st)
            else:
                self.kb.press(e.dir)
                time.sleep(0.015)
                self.kb.tap(tl["key"], 0.06)
                time.sleep(0.25)
                self.kb.release(e.dir)
        else:
            self.walk_to_x(e.x, tol=16, stay_on=st.pid, timeout=5)
            self.kb.release("left")
            self.kb.release("right")
            if MODE=="platform" and PATROL_STYLE=="full" and hasattr(self.kb,"route_chord"):
                self._transfer25(e.dir,tl["key"],.06,st)
            else:
                self.kb.press(e.dir)
                time.sleep(0.015)
                self.kb.tap(tl["key"], 0.06)
                time.sleep(0.25)
                self.kb.release(e.dir)
        self.wait_stable(1.2)

    def _walk_through(self, e):
        """走过相邻平台的台阶（往上的要跳）或走出边缘掉下去。"""
        up = e.extra.get("up", False)
        start = self.read()
        dist = abs((start.x or 0) - e.x)
        timeout = dist / physics()["walk"] + 3.0
        self.kb.press(e.dir)
        jumped = False
        last_x, t_still = start.x, time.time()
        st = start
        t0 = time.time()
        try:
            while time.time() - t0 < timeout:
                st = self.read()
                if st.pid == e.to[1]:
                    break
                if st.ok and st.platform is None and not st.on_ladder and e.kind == "walk_off":
                    break                                    # 已经掉下去了，放开方向键让它直直落
                if st.ok:
                    if last_x is None or abs(st.x - last_x) > 3:
                        last_x, t_still = st.x, time.time()
                    near = abs(st.x - e.x) < 30
                    stuck = time.time() - t_still > 0.5
                    if not jumped and ((up and near) or stuck):
                        self.kb.tap(KEY_JUMP, 0.10)            # 台阶 / 被墙挡住 → 带方向跳过去
                        jumped = True
                        t_still = time.time() + 0.5
                    elif jumped and stuck:
                        jumped = False                       # 再给一次机会
                time.sleep(0.02)
        finally:
            nx = getattr(self, "_next_edge", None)
            # #36：下一步是同方向的走 / 跳（不是走下边缘）→ 方向键不放，接着做
            landed = st.ok and st.pid == e.to[1]
            target = next((p for p in self.per.md.platforms if p.id == e.to[1]), None)
            safe_to_chain = landed and target is not None and not is_short(target)
            if not (CHAIN_SAME_DIR and safe_to_chain and e.kind == "walk_step" and nx is not None
                    and getattr(nx, "dir", None) == e.dir and nx.kind in ("walk_step", "jump_across")):
                self.kb.release(e.dir)
                self.log(f"    导航松键：{'落台未确认' if not landed else '下一步需对位或停稳'}")
            else:
                self._chained = e.dir
                self.log(f"    导航续按 {e.dir}：已到 P{st.pid}，下一步同向")
        return self.wait_stable(1.5)

    def go_to_platform(self, md, target_id, max_steps=16):
        if self.use_graph(md):
            return self.navigate(md, target_id)
        ladder = md.ladders[0]
        tl_from = []                                   # 每次 to_ladder 出发的平台
        for _ in range(max_steps):
            st = self.read()
            if st.ok and st.platform is not None and st.pid != target_id and self._route_hook(st):
                continue
            action = plan_step(md, st, target_id)
            # 12/02：往下去（P5→P2）抓上绳子后又回到原平台，连续重复 7 次（爬下来时碰到平台边就站回去了）。
            # 同一个平台出发的 to_ladder 已经 2 次又回到原地，而且目标在下面、那一边是会掉下去的边缘
            # → 改成直接走下边缘掉下去
            if action[0] == "to_ladder" and st.platform is not None:
                tgt = next((q for q in md.platforms if q.id == target_id), None)
                if tl_from.count(st.pid) >= 2 and tgt is not None and tgt.y > st.platform.y:
                    side = action[2]
                    try:
                        wall = self.edge_is_wall(st.platform, side)
                    except Exception:
                        wall = False
                    if not wall:
                        ex = st.platform.x_min - 40 if side == "left" else st.platform.x_max + 40
                        self.log(f"    抓绳子往下又回到 P{st.pid} 好几次 → 改成直接从{'左' if side == 'left' else '右'}边缘走下去")
                        self.walk_to_x(ex, tol=10, timeout=2.0)
                        self.wait_stable(1.5)
                        tl_from.clear()
                        continue
                tl_from.append(st.pid)
            self.log(f"  {st}  → {action}")
            kind = action[0]
            if kind == "done":
                return True
            if kind == "wait":
                self.wait_stable(1.5)
            elif kind == "down_jump":
                self.walk_to_x(action[1], tol=20, stay_on=st.pid)
                self.down_jump()
            elif kind == "to_ladder" and LADDER_JUMP_STYLE not in ("tap", "hold"):
                self.clear_mobs(action[2], at=self.read().x)
                self.jump_to_ladder(action[2], ladder_x=ladder.x if ladder is not None else None, ladder=ladder)
            elif kind == "to_ladder":
                if self.walk_to_x(action[1], tol=12, stay_on=st.pid):
                    self.step_back_from_edge(st.platform, action[2])
                    self.clear_mobs(action[2], at=self.read().x)
                    self.jump_to_ladder(action[2])
            elif kind == "walk_grab":
                self.clear_mobs("left" if st.x > ladder.x else "right", at=ladder.x)
                self._grab_or_jump(ladder, action[2], st)
            elif kind == "climb":
                self.climb(action[1], action[2])
            elif kind == "jump_across":
                self.jump_across(action[1], action[2], target_id)
        return False


# =================================================================
# 主回圈
# =================================================================
import 地图与寻路.平台分析 as platform63


def _station_edge(self, visit, st, p, pid, drop_sides, edge_margin, resume_margin, waiting_for_skill):
    """True while actively retreating or verifying stable footing."""
    effective_x = getattr(st, "x_eff", st.x)
    effective_x = st.x if effective_x is None else effective_x
    gaps = {"left": min(st.x, effective_x) - p.x_min,
            "right": p.x_max - max(st.x, effective_x)}
    nearest = min(drop_sides, key=gaps.__getitem__)
    if gaps[nearest] < edge_margin:
        if waiting_for_skill and visit.retreat_side is None:
            log_throttled("patrol_move_during_wait",
                          f"    巡逻技能仍需等 {max(0,visit.patrol_cast_ready_at-time.monotonic()):.2f} 秒，先离开落台边", every=1.0)
        if visit.retreat_side is None:
            control85.clear_intent(visit)
        visit.retreat_side = nearest
    if visit.retreat_side is not None:
        self._release_patrol_attack()
        if gaps[visit.retreat_side] >= resume_margin:
            if visit.retreat_settled is None:
                visit.retreat_settled = time.monotonic()
            if time.monotonic() - visit.retreat_settled < 0.18:
                time.sleep(0.03)
                return True
            self.log(f"    巡逻回撤完成：P{pid} x={st.x}，恢复战斗")
            visit.retreat_side = visit.retreat_settled = None
            # The pre-retreat scan cannot authorize a new chase.
            control85.phase(self,"复核","回撤后重新感知")
            return True
        else:
            visit.retreat_settled = None
            self._patrol_pause_log("边缘回撤", st, pid)
            retreat = (min(p.center_x, p.x_min + resume_margin + 32) if visit.retreat_side == "left"
                       else max(p.center_x, p.x_max - resume_margin - 32))
            log_throttled("patrol_edge_retreat",
                          f"    巡逻边缘回撤：P{pid} x={st.x}，距{visit.retreat_side}侧约 "
                          f"{gaps[visit.retreat_side]:.0f}px → x={retreat:.0f}", every=1.0)
            self.motion.walk_to_x(retreat, tol=16, stay_on=pid, timeout=0.65,
                                  patrol_should_yield=lambda _: False)
            return True
    return False


def _station_cast(self, visit, act, now, pid, st, tracks, locked_track, single_skill, hold_skills,
                  ranged, stamp, trusted, danger60, all_seen60, feedback64, monitor_patrol_cast_wait):
    """Execute a selected attack. True only when stop was requested."""
    import 战斗与巡逻.战斗逻辑 as combat64
    key, side, wait = act
    visit.last_seen = now
    visit.last_seen_mono85 = time.monotonic()
    visit.chase = None
    visit.progress80.reset()
    visit.replace80=visit.redirect80=None
    if single_skill is not None and visit.locked_tid is None:
        candidates = self._patrol_hold_targets(single_skill, side, tracks)
        if candidates:
            visit.locked_tid, dx, dy = min(candidates, key=lambda t: abs(t[1]))
            visit.locked_world = (st.x + dx, st.y + dy)
            visit.repressed = False
            visit.key_held_since = time.monotonic()
            facing = {"left": "左", "right": "右"}.get(side, "不限方向")
            self.log(f"    单打锁定 #{visit.locked_tid}：朝{facing}（dx={dx:.0f}, dy={dy:.0f}）")
    holding = key in hold_skills
    def edge_sample85(cast):
        if MODE=="platform" and PATROL_STYLE=="full" and getattr(self,"journal",None) is not None:
            from 战斗与巡逻.边缘证据 import observe
            observe(feedback64,self,SKILLS,key,pid,side,all_seen60,visit.locked_tid,stamp,trusted,
                    time.monotonic(),danger60,cast,skill_box,in_skill_y)
    def follow85(remaining):
        tick=time.monotonic()
        delay=combat64.followup65(len(tracks),stamp,tick,remaining)
        if stamp is None or not trusted or len(tracks)!=1 or not ranged:
            return delay
        from 战斗与巡逻.巡逻证据 import claw_recheck85
        from 战斗与巡逻.巡逻证据 import boundary_poll85
        same85 = ranged.get("key")==key
        delay = claw_recheck85(hold_skills[key],MODE=="platform" and PATROL_STYLE=="full",
                              same85,tick-stamp,delay)
        return boundary_poll85(delay,abs(tracks[0][1]),float(ranged["rx"]),tick-stamp,same85)
    if holding:
        if getattr(self, "_patrol_hold", None) != (key, side) or key not in self.kb.down:
            visit.key_held_since = time.monotonic()
            if locked_track is not None and visit.locked_tid == locked_track[0]:
                facing = {"left": "左", "right": "右"}.get(side, "不限方向")
                self.log(f"    单打继续 #{visit.locked_tid}：朝{facing}（dx={locked_track[1]:.0f}）")
            visit.next_hold_count = 0.0
            log_throttled("warrior_hold", f"⚔ 巡逻长按：{hold_skills[key]['name']}", every=5.0)
        if (visit.locked_tid is not None and not visit.repressed
                and time.monotonic() - visit.key_held_since >= PATROL_REPRESS_SECS):
            self.log(f"    单打补按 #{visit.locked_tid}：松开后重新按住攻击键")
            self._release_patrol_attack()
            self._set_patrol_action(f"单打 #{visit.locked_tid} · 补按", "松开攻击键，重新确认目标")
            time.sleep(0.06)
            visit.repressed = True
            return False  # 下一轮重新确认角色位置与目标，再按下攻击键
        was_holding = getattr(self, "_patrol_hold", None) == (key, side) and key in self.kb.down
        if not self._hold_patrol_attack(key, side, pid, visit.locked_tid):
            self._gaps.note("转向后站位改变或输入未受理")
            return False
        if MODE == "platform" and trusted and stamp is not None and tracks:
            hits85=self._patrol_hold_targets(hold_skills[key],side,tracks)
            if hits85 and (visit.locked_tid is None or any(t[0]==visit.locked_tid for t in hits85)):
                self._contact85=(pid, key, side, stamp, st.x, visit.locked_tid, getattr(self.motion,'resumed_t',0))
        if MODE == "platform" and not was_holding:
            journal=getattr(self,"journal",None)
            if journal and journal.valid and ranged and tracks:
                dist=min(abs(t[1]) for t in tracks)
                ratio=dist/max(1,float(ranged["rx"]))
                if .45<=ratio<=1:
                    journal.learn.add("站位/"+key,max(.72,min(.88,ratio)),.85)
            self._gaps.submit(key, True, self.log)
        if hold_skills[key].get("type") == "aoe":
            combat64.note_aoe_target(visit, MODE, stamp, trusted, time.monotonic())
        if visit.locked_tid is not None:
            sampled_at = time.monotonic()
            if was_holding and visit.last_hold_sample is not None and visit.last_hold_sample[0] == visit.locked_tid:
                elapsed = sampled_at - visit.last_hold_sample[1]
                if elapsed <= 0.35:
                    visit.held_seconds[visit.locked_tid] = visit.held_seconds.get(visit.locked_tid, 0.0) + elapsed
            visit.last_hold_sample = (visit.locked_tid, sampled_at)
            facing = {"left": "朝左", "right": "朝右"}.get(side, "")
            self._set_patrol_action(f"单打 #{visit.locked_tid} · {facing}攻击", "目标在技能范围内")
        if now < visit.next_hold_count:
            edge_sample85(False)
            if danger60 is not None and trusted:
                skill60=hold_skills[key]
                feedback64.observe85(self,skill60,side,all_seen60,visit.locked_tid,pid,stamp,
                                   danger60,time.monotonic(),skill_box(skill60)[0],False)
            delay85 = follow85(visit.next_hold_count-now)
            if trusted and stamp is not None and 0 <= time.monotonic()-stamp < .20:
                delay85 = control85.cast_poll85(visit.next_hold_count-time.time(), delay85)
            time.sleep(delay85)
            return False
        visit.next_hold_count = now + max(0.6, wait)
    else:
        self._release_patrol_attack()
        if self.motion.attack(key, side) is False:return False
        if MODE == "platform":
            self._gaps.submit(key, False, self.log, wait)
    if MODE == "platform":
        self._patrol_pause_log(None, st, pid)
    from 战斗与巡逻.控制入口 import commit_skill
    commit_skill(self,key,now)
    edge_sample85(True)
    visit.casts += 1
    # 空挥保护：同一只怪被打很多次都不消失（多半是背景误判）→ 先不理它
    if holding:
        inr = self._patrol_hold_targets(hold_skills[key], side, tracks)
        ignore_secs = min(30.0, max(1.0, float(PATROL_CHASE_IGNORE)))
    else:
        inr = [t for t in tracks if abs(t[1]) <= max(ATTACK_RANGE_X, FIGHT_RANGE)
               and abs(t[2]) <= max(max(main_range_ud()), FIGHT_Y_RANGE)]
        ignore_secs = 30
    if danger60 is not None and trusted:
        skill60=next((s for s in SKILLS if s.get("key")==key),None)
        if skill60:
            feedback64.observe85(self,skill60,side,all_seen60,visit.locked_tid,pid,stamp,
                               danger60,time.monotonic(),skill_box(skill60)[0],True)
    if inr:
        tid = visit.locked_tid if visit.locked_tid is not None else min(inr, key=lambda t: abs(t[1]))[0]
        memory85=getattr(danger60,"memory",None)
        progress85=getattr(memory85,"live",{}).get((pid,tid),{}).get("progress85")
        if trusted and stamp is not None and progress85 is not None and 0<=stamp-progress85<=.35:
            # Reset only if this is new HP evidence, not a repeated decision on one image.
            old85=visit.hit_t.get(tid)
            # Frame evidence and attack wall time have different epochs.
            consumed=vars(visit).setdefault('_hp_seen85',{})
            previous=consumed.get((pid,tid),-1)
            if progress85>previous:
                consumed[(pid,tid)]=progress85
                if len(consumed)>512:consumed.pop(next(iter(consumed)))
            if old85 and progress85>previous:
                visit.hits[tid]=0
                visit.hit_t.pop(tid,None)
                visit.held_seconds.pop(tid,None)
        visit.hits[tid] = visit.hits.get(tid, 0) + 1
        ht = visit.hit_t.get(tid)
        if ht is None or now - ht[1] > 1.5:          # 中间隔太久没打它 → 重新计时
            ht = visit.hit_t[tid] = [now, now]
        ht[1] = now
        if visit.hits[tid] >= PATROL_MAX_HITS:
            self.motion.ignore_track(tid, ignore_secs)
            prefix = "单打解除 " if tid == visit.locked_tid else ""
            self.log(f"    {prefix}#{tid} 攻击估计 {visit.hits[tid]} 次仍可见，先忽略 {ignore_secs:g} 秒")
            if tid == visit.locked_tid:
                visit.locked_tid = None
            if holding:
                visit.hits.pop(tid, None)
                visit.hit_t.pop(tid, None)
                visit.held_seconds.pop(tid, None)
        elif (PATROL_MAX_HIT_SECS > 0
              and (visit.held_seconds.get(tid, 0.0) if tid == visit.locked_tid and holding else now - ht[0])
              >= (max(8.0, PATROL_MAX_HIT_SECS) if tid == visit.locked_tid else PATROL_MAX_HIT_SECS)):
            self.motion.ignore_track(tid, ignore_secs)
            visit.hit_t.pop(tid, None)
            if holding:
                visit.hits.pop(tid, None)
            prefix = "单打解除 " if tid == visit.locked_tid else ""
            attack_seconds = visit.held_seconds.pop(tid, now - ht[0])
            self.log(f"    {prefix}#{tid} 实际攻击键累计 {attack_seconds:.1f} 秒仍可见，先忽略 {ignore_secs:g} 秒")
            if tid == visit.locked_tid:
                visit.locked_tid = None
    if holding or not monitor_patrol_cast_wait:
        # Keep the skill down, but check safety and changes before the next cast count.
        if holding and trusted and stamp is not None:
            STOP_EVENT.wait(follow85(.12))
        else:
            time.sleep(0.12 if holding else wait)
    else:
        visit.patrol_cast_ready_at = time.monotonic() + max(0.0,wait)
        self._patrol_cast_ready_at = visit.patrol_cast_ready_at
        if STOP_EVENT.wait(min(.035,max(0.0,wait))):
            return True
    return False


def _station_sweep(self, visit, pid, st, now, tracks, sweep_ends, available, groups_at,
                   priority60, travel_clear, safe, single_skill, try_blink, tele, full, timed):
    """Return whether to end the station after this sweep step."""
    import 战斗与巡逻.巡逻定位 as patrol_position
    plan = None
    if tracks and SKILLS and not available() and self._patrol_attack_ready(
            (sk for sk in SKILLS if sk.get("key") and sk.get("type") != "teleport"), tracks):
        # 已在射程里且所有攻击技能冷却中，等新帧，避免走穿目标。
        time.sleep(.04)
        return False
    if tracks and PATROL_APPROACH and (not travel_clear or priority60):
        previous = visit.previous_goal[0] if visit.previous_goal and now-visit.previous_goal[1] < .5 else None
        sweep=getattr(self,'_platform_sweep',None)
        heading=0
        if (sweep and not priority60 and not travel_clear and not visit.redirect80
                and sweep[0]==(self.md.id,pid,*sweep_ends)
                and sweep_ends[0]+32<st.x<sweep_ends[1]-32):
            heading=sweep[1]
        groups=groups_at(st,tracks,available())
        plan=(patrol_position.choose(st.x,sweep_ends,groups,previous,heading)
              if heading else patrol_position.choose(st.x,sweep_ends,groups,previous))
    if plan and abs(plan[0]-st.x) <= max(8, walk_stop_early()):
        plan = None
    if plan:
        target, count = plan
        visit.previous_goal = (target, now)
        log_throttled("patrol_group", f"    巡逻选位 P{pid} x={st.x} → {target:.0f}，预计覆盖 {count} 只", every=2)
    else:
        visit.previous_goal = None
        if priority60:
            target=max(safe[0],min(safe[1],st.x+priority60[0][1]))
        else:
            target = self._platform_sweep_target(pid, st.x, sweep_ends, tracks, now)
    if visit.redirect80 and not priority60 and not travel_clear and not self.flower_due():
        side,until=visit.redirect80
        visit.redirect80=None
        if time.monotonic()<until and not self._patrol_attack_ready(available(),tracks):
            target=max(sweep_ends[0],min(sweep_ends[1],st.x+side*48))
            if (target-st.x)*side>24:
                plan=(target,0)
                visit.previous_goal=None
            else:
                return False
    if target is None:
        time.sleep(0.12)
        if timed:
            return False
        return True
    if not SKILLS:
        if self.motion.walk_to_x(target, tol=20, stay_on=pid, timeout=0.6) and not full:
            return True
        return False

    def reassess_sweep(walking):
        if not walking.ok or walking.on_ladder or walking.pid != pid:
            visit.progress80.reset()
            return True
        current_tracks = self._same_platform_tracks(walking, self.motion.scan_tracks(walking) or [])
        ready = available()
        if self._patrol_attack_ready(ready, current_tracks) or self.flower_due():
            visit.progress80.reset()
            return True
        if not ready and current_tracks and not travel_clear and not priority60:
            from 战斗与巡逻.巡逻证据 import coast_stop85
            if coast_stop85(self,walking,current_tracks,SKILLS,
                            getattr(self.motion,"mob_result_captured_at",None),time.monotonic()):
                visit.progress80.reset()
                return True
        if MODE=="platform" and abs(target-walking.x)>max(24,walk_stop_early()):
            raw=getattr(walking,"x_raw",None)
            direction80=1 if target>walking.x else -1
            stage=visit.progress80.observe((pid,direction80),walking.x if raw is None else raw,time.monotonic())
            if stage:
                visit.previous_goal=visit.braked_for=None
                if stage==2:
                    area=(self.md.id,pid,*sweep_ends)
                    self._platform_sweep=(area,-direction80,None)
                    visit.redirect80=(-direction80,time.monotonic()+.45)
                    visit.progress80.reset()
                log_throttled("sweep_stall80",f"P{pid} 走位停滞 · "+("重选方向" if stage==2 else "松键复核"),every=.5)
                return True
        if plan and plan[1] and not current_tracks:
            return True
        ahead = 1 if target > walking.x else -1
        forecast = getattr(walking, "x_eff", None)
        lead = (forecast - walking.x)*ahead if forecast is not None else 0
        # 只在已有前移证据时提前松键，出招仍需实测命中。
        if 0 < lead <= 40 and current_tracks:
            shift = ahead * min(40, lead + max(0,walk_stop_early()))
            if safe[0] <= walking.x + shift <= safe[1]:
                predicted = [(tid,dx-shift,dy) for tid,dx,dy in current_tracks]
                if self._patrol_attack_ready(ready, predicted):
                    tid = min(current_tracks,key=lambda t:abs(t[1]))[0]
                    if tid != visit.braked_for:
                        visit.braked_for = tid
                        log_throttled("patrol_early_brake", f"    巡逻提前松键 P{pid}，预计滑行 {shift:.0f}px", every=1)
                        return True
        if plan:
            return (target-st.x)*(target-walking.x) <= 0
        # 到达当前边界由走路动作自己结束，下一轮才切换方向。
        if abs(target - walking.x) <= max(24, walk_stop_early()):
            return False
        return self._platform_sweep_target(
            pid, walking.x, sweep_ends, current_tracks, time.time()) != target

    if single_skill is not None:
        direction = "右" if target > st.x else "左"
        self._set_patrol_action(f"单打 · 向{direction}巡逻", "附近无可攻击目标")
    if try_blink(target):
        return False
    travel_time = abs(target - st.x) / max(60.0, physics()["walk"])
    if self.motion.walk_to_x(target, tol=8 if plan else 20, stay_on=pid,
                             timeout=min(.55, travel_time+.2) if plan else (.85 if tele else travel_time+2.0),
                             patrol_should_yield=reassess_sweep) and not full and not plan:
        return True
    return False


def _station_chase(self, visit, pid, st, now, near, reach, safe, adaptive25, ranged, try_blink, interrupt_walk):
    d = 1 if near[1] > 0 else -1
    tid, dist = near[0], abs(near[1])
    # 追击熔断：追太久 / 距离一直没缩短 → 先不理这只
    if visit.chase is None or visit.chase[0] != tid:
        visit.chase = [tid, now, dist, now]
    elif dist < visit.chase[2] - 8:
        visit.chase[2], visit.chase[3] = dist, now
    why = None
    if now - visit.chase[1] > (min(1.4,PATROL_CHASE_TIMEOUT) if adaptive25 else PATROL_CHASE_TIMEOUT):
        why = f"追了 {now - visit.chase[1]:.1f} 秒还没进攻击范围"
    elif now - visit.chase[3] > PATROL_CHASE_STALL:
        why = f"{now - visit.chase[3]:.1f} 秒距离都没缩短（追不上）"
    if why:
        visit.gave_up[tid] = visit.gave_up.get(tid, 0) + 1
        if visit.gave_up[tid] >= 2:                  # 同一站放弃两次：这一站都不再追它（#31）
            visit.no_chase[tid] = float("inf")
            self.log(f"    #{tid} {why}（第 2 次），这一站不再追它")
        else:
            visit.no_chase[tid] = now + PATROL_CHASE_IGNORE
            self.log(f"    #{tid} {why}，{PATROL_CHASE_IGNORE:.0f} 秒内不追它（走进攻击范围照打）")
        visit.chase = None
        return True
    # 射程提前量：怪往远处走 → 多走一点；迎面走来 → 少走、等它进来
    k = 0.6
    if PATROL_CHASE_LEAD:
        vx = next((t.vx for t in self.motion.tracker.tracks if t.tid == tid), 0.0)
        if vx * d > 20:
            k = 0.4
        elif vx * d < -20:
            k = 0.9
    if ranged:
        # 保留24px余量，避免241px目标落入24px移动死区。
        k = .90 if MODE=="platform" and PATROL_STYLE=="full" and _claw240(ranged) and reach==240 else .75
    want = min(max(st.x + near[1] - d * reach * k, safe[0]), safe[1])
    if abs(want - st.x) <= 24 and abs(near[1]) > reach + 20:
        # 已经走到安全线了，怪还在攻击范围外（在边缘外 / 别的平台）：这只这一站不追了
        visit.gave_up[tid] = visit.gave_up.get(tid, 0) + 2
        visit.no_chase[tid] = float("inf")
        self.log(f"    #{tid} 走到安全线还打不到（差 {abs(near[1]) - reach:.0f}px），这一站不追它")
        visit.chase = None
        return True
    if abs(want - st.x) > 24:
        if MODE=="platform" and getattr(st,"scroll_trusted",True):
            # 站定追击每个短步最长 0.7 秒，跨目标编号保留同向位移证据。
            raw=getattr(st,"x_raw",None)
            stage=visit.progress80.observe((pid,d),st.x if raw is None else raw,time.monotonic(),gap=.95)
            if stage:
                visit.chase=None
                visit.no_chase[tid]=max(visit.no_chase.get(tid,0),now+(.25 if stage==1 else 1.5))
                if stage==2:visit.progress80.reset()
                self.log(f"追击停滞 P{pid} · 重新选敌，阶段{stage}")
                return True
        if try_blink(want):
            return True
        self.motion.walk_to_x(want, tol=20, stay_on=pid, timeout=0.7,
                              patrol_should_yield=interrupt_walk if ranged else None)   # 短步走，好每步检查趋势
        if not visit.gave_up.get(tid):               # 放弃过的怪：追它不算『有怪』，没怪几秒就走照样计时
            visit.last_seen = time.time()
            visit.last_seen_mono85 = time.monotonic()
        return True
    if k > 0.6 and now - visit.chase[1] < 2.0:      # 怪正迎面走来：原地等它进攻击盒（最多等 2 秒）
        from 战斗与巡逻.巡逻证据 import claw_recheck85
        capture=getattr(getattr(self,"per",None),"frame_captured_at",None)
        from 战斗与巡逻.巡逻证据 import boundary_poll85
        valid85 = getattr(st,"scroll_trusted",False) and st.ok and st.pid==pid
        age85 = time.monotonic()-capture if capture is not None else 1
        delay85 = claw_recheck85(ranged,MODE=="platform" and PATROL_STYLE=="full",valid85,age85,.08)
        mob85 = getattr(self.motion,"mob_result_captured_at",None)
        if ranged and mob85 is not None and 0 <= time.monotonic()-mob85 < .2:
            delay85 = boundary_poll85(delay85,dist,reach,age85,valid85)
        time.sleep(delay85)
        return True
    return False


def _station_without_detector(self, visit, pid, timed, deadline, stay_min, t0):
    if timed:
        # 无识别源时只等待，定时时长不能放大原来的盲放次数。
        from 战斗与巡逻.站点等待 import wait_timed
        wait_timed(pid, deadline, time, lambda: self.motion.read(), lambda: self.flower_due())
        return visit.casts
    for i in range(int(PATROL_BLIND_CASTS)):
        if self.main_key():
            if ATTACK_DIRECTIONAL:
                self.motion.face("left" if i % 2 == 0 else "right")
            from 战斗与巡逻.控制入口 import execute
            if not execute(self,self.main_key(),STOP_EVENT):break
            visit.casts += 1
            time.sleep(ATTACK_INTERVAL)
    self.motion.dwell_and_fight(max(0.0, stay_min - (time.monotonic() - t0)))
    return visit.casts


# 共享实际核心模块，保留运行时配置、停止事件和异常类型的身份。
_task_api85 = sys.modules[__name__]


class Bot:
    def __init__(self, dry_run=False):
        apply_mode_overrides()
        self.md = MapData(MAP_JSON)
        if MODE=="platform":
            import 地图与寻路.地图导航规则 as atlas85
            rules85 = atlas85.read(self.md)
            if any(rules85.values()):
                self.md.atlas85 = rules85
                self.md.avoid50 = set(AVOID50.get(str(self.md.id),[]))
                self.md.avoid50.update(i for i,(r,_) in platform63.load(self.md).items() if r=='禁入')
        if MODE=="platform" and PATROL_STYLE=="full":
            self.md.roles63=platform63.load(self.md)
            self.md.avoid50=set(AVOID50.get(str(self.md.id),[]))
            self.md.avoid50.update(i for i,(r,_) in self.md.roles63.items() if r=='禁入')
        link = remote_link(self.log)
        if link is not None:
            from 连接与构建.远程连接 import RemoteKeyboard
            self.kb = RemoteKeyboard(link, dry_run, jump_key=KEY_JUMP, trace=self._log_input, stop_event=STOP_EVENT)
        else:
            self.kb = Keyboard(dry_run, trace=self._log_input, stop_event=STOP_EVENT)
        self.per = Perception(self.md, WINDOW_KEYWORD)
        self.per.gameplay=True
        self.kb = PortalGuardKb(self.kb, self.per, self.log)
        self.motion = Motion(self.kb, self.per, self.log)
        from 战斗与巡逻.威胁判断 import Threats
        self._threat60 = Threats(self.md)
        self.motion.bars60=COMBAT_BARS60
        if COMBAT_BARS60:
            self._active_threat60=self._threat60
        if any(v.seeks for v in self._threat60.types.values()):
            self._active_threat60=self.motion.threats60=self._threat60
            self.motion.guard60=lambda st,e:self._threat60.gate(self,st,e)
        if not dry_run:
            if link is None:self.kb._kb.local_owner_only=True
            self.kb._local_motion=self.motion
        self.home_plat = next((p for p in self.md.platforms if p.id == HOME_PLATFORM), None)
        if self.home_plat is None and fixed_like():
            raise ValueError(f"这张地图没有定点平台 P{HOME_PLATFORM}，请到『快速开始』重新选定点平台")
        self.plat_plat = next((p for p in self.md.platforms if p.id == PLAT_PLATFORM), None)
        if self.plat_plat is None and MODE == "platform" and PATROL_STYLE != "full":
            raise ValueError("平台巡逻还没选平台（或这张地图没有这个平台），请到『快速开始』或『平台巡逻』页选平台")
        self.home_x = HOME_X if HOME_X is not None else (self.home_plat.center_x if self.home_plat else 0)
        if fixed_like() and not self.home_plat.x_min <= self.home_x <= self.home_plat.x_max:
            self.log(f"⚠ 定点 x={self.home_x} 不在 P{HOME_PLATFORM}，本次从平台中心开始；不改保存的坐标")
            self.home_x = self.home_plat.center_x
        self.buff_last = {}
        self.motion.attack_picker = self.pick_attack
        self.last_attack = self.last_pot = 0.0
        self.stats = {"loot": 0, "home": 0, "recover": 0, "patrol": 0, "stations": 0, "rounds": 0}
        self._mob_count, self._last_mob_check = 1, 0.0
        self.next_loot = time.time() + random.uniform(*LOOT_EVERY)
        self.flower = BuffIcon(FLOWER_ICON, FLOWER_THRESHOLD) if FLOWER_ENABLED else None
        if FLOWER_ENABLED and (self.flower is None or not self.flower.ok):
            self.log(f"⚠ 接花：找不到花的图示 {FLOWER_ICON}，接花功能先关闭")
            self.flower = None
        self.flower_got = None          # 上次吃到花的时间
        self.flower_seen = None         # 上一次看到图示了没
        self.flower_sec = None
        self.flower_retry = 0.0
        self.flower_next_check = 0.0
        if self.flower is not None and FLOWER_DIGITS60:
            self.motion.flower_sample62=self._sample_flower62
        self.stats["flower"] = 0
        self.skill_last = {}

    @staticmethod
    def log(msg):
        LOG_FN(f"{time.strftime('%H:%M:%S')} {msg}")

    def _log_input(self, message):
        now = time.time()
        key = getattr(self, "_combo_trace_key", None)
        if key and f"点按 {key} " in message and message.endswith("· 发送"):
            self._combo_sent_at = now
        st = getattr(getattr(self, "per", None), "last_state", None)
        position = f"P{st.pid} ({st.x:.0f},{st.y:.0f})" if st is not None and st.ok else "定位未确认"
        self.log(f"[操作 {time.strftime('%H:%M:%S', time.localtime(now))}.{int(now * 1000) % 1000:03d}] {position} · {message}")

    def potions(self, st):
        if not USE_HP_CHECK or not getattr(st,"bars_valid",True):
            return
        if time.time() - self.last_pot < POT_COOLDOWN:
            return
        if time.monotonic()<getattr(self,"_pot_retry85",0):return
        if st.hp < HP_POT_BELOW and KEY_HP_POT:
            key,label=KEY_HP_POT,f"HP {st.hp:.0%} → 喝红水"
        elif st.mp < MP_POT_BELOW and KEY_MP_POT:
            key,label=KEY_MP_POT,f"MP {st.mp:.0%} → 喝蓝水"
        else:return
        if self.kb.tap(key) is False:
            self._pot_retry85=time.monotonic()+.25
            journal=getattr(self,"journal",None)
            if journal:journal.event("补给按键未确认",resource85=label[:2])
            return
        self.last_pot=time.time()
        self.log("🧪 "+label)

    def loot_tour(self):
        self.log(f"🧹 开始巡图捡物（{'宠物捡：平台中间停留' if LOOT_MODE == 'pet' else '边走边捡'}，"
                 f"打怪={ {'none': '不打', 'dwell': '停留时', 'all': '全程'}.get(LOOT_FIGHT, LOOT_FIGHT) }）")
        # 出发前在定点放主技能清场（龙咆哮范围大，巡图要经过的平台一次清掉）
        if LOOT_PRECLEAR and KEY_ATTACK:
            self.motion.face(ATTACK_FACING)
            for _ in range(int(LOOT_PRECLEAR)):
                if not control85.execute(self,KEY_ATTACK,STOP_EVENT):break
                time.sleep(ATTACK_INTERVAL)
        self.motion.looting = True
        try:
            self._loot_route()
        finally:
            self.motion.looting = False
        self.stats["loot"] += 1
        self._away_until = time.time()
        self.next_loot = time.time() + random.uniform(*LOOT_EVERY)
        self.log(f"🧹 巡图结束，下次在 {int(self.next_loot - time.time())} 秒后")

    def _loot_skip(self, route):
        """Compatibility entry for old callers and route comparisons."""
        return loot_follow85.legacy_loot_skip(self, _task_api85, route)

    def _loot_shot(self, pid):
        """巡图每到一个平台：日志写位置＋看到的掉落物，存一张画面（日志\\巡图截图\\日期\\），之后分析用。"""
        try:
            st = self.motion.read()
            seen = []
            ds = getattr(self.motion, "drops_seen", (0, None))
            for it in (ds[1] or []):
                try:
                    seen.append(f"{it[4]} {it[5]:.2f}{'' if it[7] == 'ok' else '（' + str(it[7]) + '）'}")
                except Exception:
                    pass
            fn = ""
            fr = getattr(self.per, "frame", None)
            if fr is not None:
                d = _layout.locate(os.path.join(_app_dir(), "日志", "巡图截图", time.strftime("%Y%m%d")))
                os.makedirs(_layout.locate(d), exist_ok=True)
                fn = os.path.join(d, f"{time.strftime('%H%M%S')}_P{pid}.jpg")
                cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(fn)
                fn = _layout.relative(fn, _app_dir())
            self.log(_station_records85.tour(pid, st, seen, fn))
        except Exception as e:
            self.log(f"  （巡图截图失败：{e}）")

    def _loot_order(self, route, ids):
        """Compatibility entry for old callers and route comparisons."""
        return loot_follow85.legacy_loot_order(self, _task_api85, route, ids)

    def _loot_route(self):
        return loot_follow85.run(self,_task_api85)

    # ---------------- 接花（神圣祈祷） ----------------
    def _sample_flower62(self):
        # Same execution thread as flower_due, including long movement and combat.
        if getattr(self,"_flower_wait60",False):
            return
        try:
            self._flower_observe()
        except (ValueError, IndexError, cv2.error) as exc:
            self._defer60=True
            log_throttled("flower_read62",f"花图标暂时无法读取 {exc}",every=10)

    def _flower_observe(self, now=None):
        """看一次右上角的花，更新『吃到花的时间』。回传 (看得到, 剩不到一分钟)。"""
        now = now or time.time()
        import 战斗与巡逻.增益计时 as buff_clock60
        stamp=getattr(self.per,"frame_captured_at",None)
        frame=self.per.frame
        active=FLOWER_DIGITS60 and isinstance(frame,np.ndarray) and isinstance(stamp,(float,int))
        clk=getattr(self,"_clock60",None)
        if clk is None:clk=self._clock60=buff_clock60.Clock()
        self._defer60=False
        reading=None
        if FLOWER_DIGITS60 and frame is None:
            self._defer60=True
            return self.flower_seen,getattr(self,'flower_sec',None)
        if active:
            age=time.monotonic()-stamp
            if not 0<=age<=1 or (clk.stamp is not None and stamp<=clk.stamp):
                self._defer60=True
                return self.flower_seen,getattr(self,'flower_sec',None)
            clk.stamp=stamp
        seen = self.flower.seen(frame)
        sec = seen and self.flower.seconds_phase()
        if active:
            digit=buff_clock60.read(frame,self.flower.box) if seen else None
            sec=bool(sec or digit is not None or (seen and buff_clock60.yellow(frame,self.flower.box)))
            if seen and FLOWER_DURATION>60 and digit is None and buff_clock60.white_minute65(frame,self.flower.box):
                sec=False
            reading=clk.confirm(digit,now-age)
            phase='absent' if not seen else 'sec' if sec else 'min'
            prior='absent' if not self.flower_seen else 'sec' if getattr(self,'flower_sec',False) else 'min'
            if not clk.filter_phase(phase,prior,now):
                journal=getattr(self,'journal',None)
                if journal and hasattr(journal,'flower_sample63'):
                    journal.flower_sample63(stamp,seen,True)
                self._defer60=True
                return self.flower_seen,getattr(self,'flower_sec',None)
            clk.show_min=bool(seen and not sec and FLOWER_DURATION>60)
            if not sec:
                clk.synced=clk.pending=clk.deadline=clk.value=None
        prev_seen, prev_sec = self.flower_seen, getattr(self, "flower_sec", None)
        if seen:
            if prev_seen is None:                                   # 刚开始挂机就有花
                if sec:
                    self.flower_got = None                          # 剩不到 1 分钟、不知道确切几秒 → 当作快没了
                    self.log("🌸 身上的花剩不到 1 分钟")
                else:
                    # 只知道『剩 1 分钟以上』：保守当成只剩约 61 秒（宁可早到等一下，#32）
                    self.flower_got = None if active else now - max(0.0, FLOWER_DURATION - 61)
                    self.log("🌸 已见花图标，分钟阶段等待数字校时" if active else "🌸 分钟阶段，保守估算剩余时间")
            elif not prev_seen:                                     # 没花 → 有花：吃到新的
                self.flower_got = now
                self._flower_fail = 0
                ws = getattr(self, "_flower_wait_start", None)
                if ws is not None:                                  # 接花点在定点旁边：照常打怪时吃到的
                    self._flower_wait_start = None
                    self.stats["flower"] = self.stats.get("flower", 0) + 1
                    self.log(f"🌸 吃到花了（在定点等了 {now - ws:.0f} 秒，没停下来）")
                    announce62("flower")
            elif prev_sec and not sec:                              # 黄字（秒）→ 白字（分）：被续上了
                self.flower_got = now
            elif sec and prev_sec is False and FLOWER_DURATION > 60:  # 白字 → 黄字：这一刻刚好剩 60 秒，对时
                self.flower_got = now - (FLOWER_DURATION - 60)
        renewed=False
        if reading is not None and reading<=FLOWER_DURATION:
            predicted=None if self.flower_got is None else self.flower_got+FLOWER_DURATION-now
            # A small correction is not a recast. Never extend on an isolated jump.
            if clk.synced is None or predicted is None or abs(reading-predicted)<=3 or (
                    reading>=FLOWER_DURATION-4 and predicted<reading-6):
                renewed=bool(predicted is not None and reading>=FLOWER_DURATION-4 and predicted<reading-6)
                if clk.synced is None or renewed:
                    self.log(f"🌸 数字校时 · 剩余 {reading} 秒")
                self.flower_got=now-age+reading-FLOWER_DURATION
                clk.synced=now-age
                clk.value=reading
        if renewed or (seen and self.flower_got==now and (not prev_seen or (prev_sec and not sec))):
            clk.cast62=now
            self._flower_pending=False
            self.flower_retry=0.
            self._flower_pause_until=0.
            self._flower_fail=0
        journal=getattr(self,'journal',None)
        if journal and isinstance(stamp,(float,int)) and hasattr(journal,'flower_sample63'):
            journal.flower_sample63(stamp,seen,getattr(self,'_defer60',False))
        self.flower_seen, self.flower_sec = seen, sec
        self._flower_observed_at=stamp if frame is not None else None
        return seen, sec

    def flower_due(self):
        """该去接花了吗？（花没了，或快到期）"""
        if self.flower is None or not FLOWER_POINT or not holy_symbol.valid(self.md,FLOWER_POINT):
            return False
        now = time.time()
        if now < self.flower_next_check:
            return getattr(self, "_flower_pending", False) and now >= self.flower_retry
        self.flower_next_check = now + 0.3
        stamp=getattr(self.per,"frame_captured_at",None)
        if (isinstance(stamp,(float,int)) and stamp==getattr(self,"_flower_observed_at",None)
                and 0<=time.monotonic()-stamp<=1):
            seen,sec=self.flower_seen,self.flower_sec
        else:
            seen, sec = self._flower_observe(now)
        if getattr(self,'_defer60',False):
            self._flower_pending=False
            return False
        if now < self.flower_retry:
            return False
        clock=getattr(self,'_clock60',None)
        if FLOWER_DIGITS60 and seen and clock and clock.stamp is not None:
            if clock.show_min or (sec and self.flower_got is None):
                self._flower_pending=False
                return False
        self._flower_pending = not seen or (sec if self.flower_got is None else
            now - self.flower_got >= FLOWER_DURATION - self._flower_lead())
        return self._flower_pending

    def _flower_lead(self):
        """按当前平台、位置和实际寻路动作估算接花时间。"""
        try:
            st=self.motion.read()
            if not st.ok or (not st.on_ladder and st.platform is None):
                return max(float((3 if FLOWER_AUTO else FLOWER_LEAD)),30.)
            cache_key=(st.pid,st.on_ladder,round(st.x/40),round(st.y/40))
            now=time.monotonic()
            cache=getattr(self,"_fl_cache",None)
            if cache and len(cache)==3 and cache[0]==cache_key and now-cache[1]<1:
                return cache[2]
            travel=holy_symbol.return_seconds(self.motion.graph(self.md),st,self.md,
                                               self._flower_zone(),FLOWER_POINT,WALK_SAFE_MARGIN)
            lead=holy_symbol.departure(travel,(3 if FLOWER_AUTO else FLOWER_LEAD))
            if getattr(self,"journal",None) and travel is not None:
                lead=max(lead,min(lead+6,self.journal.learn.value("接花/"+str(st.pid),lead)))
            history=getattr(self,'_travel60',{}).get(st.pid,())
            if history and travel is not None and FLOWER_AUTO:
                travel=max(travel,min(travel+6,float(np.median(history))))
                lead=max(lead,holy_symbol.departure(travel,3))
            if FLOWER_AUTO and travel:
                lead=max(lead,min(15.,travel+7.))
                if platform63.role(self.md,st.pid)=='辅助':lead=max(15.,lead)
            self._eta60=(time.time(),travel,lead)
            self._fl_cache=(cache_key,now,lead)
            return lead
        except StopBot:
            raise
        except Exception as exc:
            log_throttled("flower_eta",f"接花路程估算失败，保守提前出发：{exc}",every=30)
            return max(float((3 if FLOWER_AUTO else FLOWER_LEAD)),30.)

    def _flower_before_transfer(self,st,platform):
        from types import SimpleNamespace
        clock=getattr(self,'_clock60',None)
        if FLOWER_DIGITS60 and clock and clock.show_min:return False
        left=self.flower_left()
        if (left is None or time.time()<self.flower_retry or st.on_ladder or
                not holy_symbol.valid(self.md,FLOWER_POINT)):
            return False
        graph=self.motion.graph(self.md)
        trip=holy_symbol.trip_seconds(graph,st,platform.id)
        if trip is None:return False
        outbound,x=trip
        arrival=SimpleNamespace(ok=True,on_ladder=False,platform=platform,pid=platform.id,
                                x=x,y=platform.surface_y_at(x))
        back=holy_symbol.return_seconds(graph,arrival,self.md,self._flower_zone(),FLOWER_POINT,WALK_SAFE_MARGIN)
        limit=outbound*1.2+holy_symbol.departure(back,(3 if FLOWER_AUTO else FLOWER_LEAD))
        if FLOWER_AUTO:limit=max(15.,limit)
        if platform63.transit(self.md,st.pid):
            return left<=self._flower_lead()
        if limit>=FLOWER_DURATION:
            log_throttled("flower_long_route",f"P{platform.id} 往返预算 {limit:.1f} 秒超过花周期，无法保证不断花",every=60)
            return False
        if left>limit:return False
        # 还有较多时间，留在本站继续刷，不提前到祭司旁空等。
        slack=left-self._flower_lead()
        if slack>2:
            log_throttled("flower_defer_station",f"接花前留在 P{st.pid} 继续打怪，暂缓去 P{platform.id}",every=10)
            self._flower_keep_fighting=True
            self.fight_station(st.pid,st.platform.center_x,dwell=0,stay_max=min(4,slack),station_seconds=min(4,slack))
            return True
        eta=f"{back:.1f}秒" if back is not None else "未知"
        self.log(f"🌸 暂缓去 P{platform.id}，花剩 {left:.1f}秒，去程 {outbound:.1f}秒，接花返程 {eta}，需预留 {limit:.1f}秒")
        return True

    def flower_left(self):
        if self.flower_got is None or not self.flower_seen:
            return None
        return max(0, FLOWER_DURATION - (time.time() - self.flower_got))

    def _flower_zone(self):
        if not FLOWER_RANGE:
            return None
        return holy_symbol.zone(self.md,FLOWER_POINT,holy_symbol.level(FLOWER_LEVEL,FLOWER_DURATION))

    def _reach_flower(self, pt, zone=None):
        if not getattr(getattr(self,"md",None), "atlas85", None):
            return self._reach_flower85(pt, zone)
        self.md.flower85 = True
        try:
            return self._reach_flower85(pt, zone)
        finally:
            self.md.flower85 = False

    def _reach_flower85(self, pt, zone=None):
        locked = getattr(self,"_flower_lock62",False) is True
        for attempt in range(2):
            st = self.motion.read()
            goal=pt
            if locked and (not st.ok or st.on_ladder or st.platform is None or st.pid!=PLAT_PLATFORM):
                return False
            if zone and zone.settled(st,WALK_SAFE_MARGIN):
                return True
            if zone and st.ok and (st.on_ladder or st.platform is not None):
                goal=zone.nearest(self.md,st,None if locked else self.motion.graph(self.md),WALK_SAFE_MARGIN,
                                  only_pid=PLAT_PLATFORM if locked else None)
                if not goal and locked:
                    self._flower_skipped62=True
                    self.log(f"仅本层接花 · P{PLAT_PLATFORM} 无安全接花位置，继续巡逻")
                    return False
                goal=goal or pt
                if goal.get("rope"):
                    self.log("祭司绳位范围内没有可往返的安全平台，请调整祭司高度")
                    self.flower_retry=time.time()+20
                    return False
                self.log(f"接花范围选位 P{goal['p']} x={goal['x']}，中心 P{pt['p']} x={pt['x']}")
            if locked and goal.get("p")!=PLAT_PLATFORM:
                self._flower_skipped62=True
                self.log(f"仅本层接花 · 目标不在 P{PLAT_PLATFORM}，继续巡逻")
                return False
            if goal.get("rope"):
                self.flower_retry=time.time()+3
                return False
            if not st.ok or st.on_ladder or st.platform is None or st.pid != goal["p"]:
                self.log(f"接花寻路 {attempt+1}/2 · P{st.pid} → P{goal['p']}")
                if not self.motion.go_to_platform(self.md, goal["p"]):
                    continue
                if zone and zone.settled(self.motion.read(),WALK_SAFE_MARGIN):
                    return True
            self.motion.walk_to_x(goal["x"], tol=16, stay_on=goal["p"], timeout=5)
            self.kb.release_all()
            st=self.motion.read()
            if (zone.settled(st,WALK_SAFE_MARGIN) if zone else (st.ok and not st.on_ladder and st.platform is not None
                    and st.pid==pt["p"] and abs(st.x-pt["x"])<=32)):
                self.log(f"接花到位 P{st.pid} x={st.x}")
                return True
            self.log(f"接花位置偏差 P{st.pid} x={st.x}，目标 P{goal['p']} x={goal['x']}")
        self.log("接花未到位，结束本次寻路")
        return False

    def wait_target65(self,tracks,skills):
        best=None
        score=0
        for skill in skills:
            if not skill.get('key') or not patrol_can_hold(skill):continue
            for side in ('left','right'):
                n=len(self._patrol_hold_targets(skill,side,tracks))
                if n>score and n>=max(1,int(skill.get('min') or 1)):
                    best=(skill['key'],side)
                    score=n
        return best

    def go_flower(self):
        self._flower_pending = False
        """走到死花旁边等，吃到花再回去。回传有没有吃到。"""
        pt = FLOWER_POINT
        zone=self._flower_zone()
        if pt.get("rope") and not zone:
            self.log("祭司在绳梯上，请开启范围接花并选择神圣祈祷等级")
            self.flower_retry=time.time()+30
            return False
        left = self.flower_left()
        # 12/02：接花点就在定点旁边（P5 x=247 / 定点 260）：不用另外跑去『站着等』——
        # 以前等花的回圈只会按攻击键、被撞开就一直跳回 247，130 秒里几乎没在正常打怪，效率掉很多。
        # 现在：照常定点打怪，背景一直看图示，花一出现就算接到
        if not FLOWER_RANGE and fixed_like() and self.home_plat is not None and pt["p"] == self.home_plat.id \
                and abs(pt["x"] - self.home_x) <= max(HOME_TOLERANCE, 60):
            if not getattr(self, "_fl_near_said", False):
                self._fl_near_said = True
                self.log(f"🌸 接花点就在定点旁边（x={pt['x']}，定点 {self.home_x}）→ 不另外站着等，照常打怪，看到花就算接到")
            self.flower_retry = time.time() + FLOWER_WAIT_MAX
            self._flower_wait_start = getattr(self, "_flower_wait_start", None) or time.time()
            return False
        if getattr(self, "_flower_fail", 0) >= 2 and time.time() < getattr(self, "_flower_pause_until", 0):
            return False
        anchor=f"L{pt['rope']} y={pt['y']}" if pt.get("rope") else f"P{pt['p']} x={pt['x']}"
        self.log("🌸 去接花" + (f"（还剩约 {left:.0f} 秒）" if left is not None and left>=.5 else ("（花仍在，剩余秒数未知）" if self.flower_seen else "（未检测到花）"))
                 + f" → {anchor}")
        self.kb.release_all()
        self.motion.looting = True
        t_go = time.time()
        trip_started=time.monotonic()
        flower_confirmed=False
        journal=getattr(self,"journal",None)
        origin=journal.pid if journal else getattr(getattr(self.per,'last_state',None),'pid',None)
        self._flower_trip60=True
        self._flower_wait60=False
        self._flower_skipped62=False
        single=MODE=="platform" and PATROL_STYLE!="full"
        self._flower_lock62=single and not FLOWER_CROSS62
        target=PLAT_PLATFORM if single else (None if MODE=="platform" else self.base_pid())
        old_no_fight=getattr(self.motion,"no_fight",False)
        self.motion.flower_deadline62=time.monotonic()+12
        try:
            got0 = self.flower_got
            if not self._reach_flower(pt,zone):
                return False
            self.motion.flower_deadline62=None
            t0 = time.time()
            self._flower_wait60=True
            if origin is not None and 0<t0-t_go<90:
                if not hasattr(self,'_travel60'):self._travel60={}
                self._travel60[origin]=(self._travel60.get(origin,[])+[t0-t_go])[-5:]
            if journal and journal.valid and origin is not None:
                journal.learn.add("接花/"+str(origin),t0-t_go+3,10)
                journal.event("接花到位",seconds=round(t0-t_go,2))
            expected=got0+FLOWER_DURATION if got0 is not None and self.flower_seen else None
            budget=holy_symbol.wait_budget(t0,expected,FLOWER_WAIT_MAX,FLOWER_GRACE)
            if expected is None and getattr(self,"_flower_fail",0):
                budget=min(budget,4.)
            refreshed72=False
            corrections72=0
            if single:
                budget=min(budget,12.)
            self.motion.flower_deadline62=time.monotonic()+budget+1
            self.log(f"🌸 已到接花范围，预计最多等 {budget:.1f} 秒，确认刷新即离开")
            confirmed=0
            confirmed_stamp=first_stamp63=None
            while time.time() - t0 < budget:
                if STOP_EVENT.is_set():
                    raise StopBot("使用者按下停止")
                st = self.motion.read()
                self.potions(st)
                if self._flower_lock62 and (not st.ok or st.on_ladder or st.platform is None or st.pid!=PLAT_PLATFORM):
                    return False
                if not (zone.settled(st,WALK_SAFE_MARGIN) if zone else (st.ok and not st.on_ladder and st.platform is not None
                        and st.pid==pt["p"] and abs(st.x-pt["x"])<=40)):
                    confirmed=0
                    confirmed_stamp=first_stamp63=None
                    corrections72+=1
                    if corrections72>2:
                        self.log("接花连续偏离安全位置，结束等待，未确认刷新")
                        break
                    if not self._reach_flower(pt,zone):
                        return False
                    continue
                self._flower_observe()
                if (FLOWER_ATTACK_WAIT and not self._defer60 and st.ok and not st.on_ladder
                        and st.platform is not None and getattr(st,'scroll_trusted',True)
                        and time.time()-self.last_attack>=ATTACK_INTERVAL and not STOP_EVENT.is_set()):
                    if MODE=="platform" and SKILLS:
                        async65=getattr(self.motion,"_sthread",None) is not None
                        tracks65=self.motion.scan_tracks(st) or []
                        stamp65=getattr(self.motion,"mob_result_captured_at",None)
                        confirmed65=not async65 or stamp65==combat64.confirmed_frame(self.motion)
                        if confirmed65 and stamp65 is not None and 0<=time.monotonic()-stamp65<=.35:
                            action65=self.wait_target65(tracks65,SKILLS)
                            if action65 and not STOP_EVENT.is_set():
                                if self.motion.attack(*action65) is not False:
                                    self.last_attack=time.time()
                    elif KEY_ATTACK:
                        if control85.execute(self,KEY_ATTACK,STOP_EVENT):
                            self.last_attack=time.time()
                if getattr(self,'_defer60',False):
                    time.sleep(.15)
                    continue
                if self.flower_seen and self.flower_got is not None and self.flower_got != got0 \
                        and (self.flower_got >= t_go - 1 or (getattr(getattr(self,'_clock60',None),'cast62',None) or 0)>=t_go):
                    stamp=getattr(self,'_flower_observed_at',None)
                    if isinstance(stamp,(int,float)) and stamp==confirmed_stamp:
                        time.sleep(.05)
                        continue
                    if not confirmed:first_stamp63=stamp
                    confirmed_stamp=stamp
                    confirmed+=1
                    if holy_symbol.stable_refresh(first_stamp63,stamp,confirmed):
                        refreshed72=True
                        break
                else:
                    confirmed=0
                time.sleep(0.25)
            if not refreshed72:
                self._flower_fail = getattr(self, "_flower_fail", 0) + 1
                now=time.time()
                delay=holy_symbol.retry_delay(now,expected,FLOWER_DURATION,self._flower_fail)
                self.flower_retry=now+delay
                if self._flower_fail>=2:
                    self._flower_pause_until=self.flower_retry
                self.log(f"接花未确认，已等 {now-t0:.1f} 秒，立即恢复刷怪，{delay:.0f} 秒内不专程返回")
                record_event("接花失败", f"等了 {now-t0:.1f} 秒", map_id=str(self.md.id))
                return False
            self._flower_fail = 0
            self._fl_cache = None
            self.flower_seen = True
            flower_confirmed=True
            self.stats["flower"] += 1
            announce62("flower")
            self.log(f"  🌸 接到花了（寻路及等待 {time.time() - t_go:.0f} 秒），回去打怪")
            return True
        except FlowerTimeout62:
            self.log("接花超时，结束本次寻路或等待")
            return False
        finally:
            import sys
            aborted=sys.exc_info()[0] is not None or STOP_EVENT.is_set()
            self._flower_wait60=False
            self.motion.flower_deadline62=None
            returned=None
            try:
                self.kb.release_all()
                if not flower_confirmed and not aborted:
                    now63=time.time()
                    self.flower_retry=min(now63+24,max(getattr(self,"flower_retry",0),now63+7))
                    self._flower_pause_until=min(self.flower_retry,getattr(self,'_flower_pause_until',0))
                    self.log(f"接花冷却 {self.flower_retry-time.time():.0f} 秒，继续刷怪")
                if target is not None and not aborted:
                    st=self.motion.read()
                    if not (st.ok and not st.on_ladder and st.platform is not None and st.pid==target):
                        self._flower_return62=True
                        self.log(f"接花返程 → P{target}")
                        self.motion.no_fight=True
                        self.motion.flower_deadline62=time.monotonic()+12
                        returned=False
                        try:
                            if self.motion.go_to_platform(self.md,target):
                                st=self.motion.read()
                                returned=bool(st.ok and not st.on_ladder and st.platform is not None and st.pid==target)
                        except FlowerTimeout62:
                            self.log(f"接花返程超时，交回常规回正 P{target}")
            finally:
                self._flower_trip60=self._flower_return62=self._flower_lock62=False
                self.motion.flower_deadline62=None
                self.motion.no_fight=old_no_fight
                self.motion.looting=False
                if journal and hasattr(journal,"flower_trip") and not self._flower_skipped62:
                    journal.flower_trip(flower_confirmed,time.monotonic()-trip_started,returned)
                self.kb.release_all()

    def _save_drop_snapshot(self, wx, wy, name, sc):
        """把这个掉落物的小截图存到『掉落截图』资料夹（档名带信心分数），认错的可以拿去重新训练。"""
        if not DROP_SNAPSHOT:
            return ""
        item = getattr(self.motion, "_drop_crops", {}).get((round(wx / 40), round(wy / 40)))
        if item is None:
            return ""
        img, (bx, by, bw, bh) = item
        try:
            import os
            os.makedirs(_layout.locate("掉落截图"), exist_ok=True)
            img = img.copy()
            cv2.rectangle(img, (bx, by), (bx + bw, by + bh), (0, 255, 255), 1)
            safe = "".join(ch for ch in str(name) if ch not in '\\/:*?"<>|').strip()[:30] or "掉落物"
            fn = _layout.locate(os.path.join("掉落截图", time.strftime("%m%d_%H%M%S") + f"_{safe}_{sc:.2f}.png"))
            cvio.imwrite(fn, img)
            return fn
        except Exception:
            return ""

    # ---------------- 看到掉落物就去捡 ----------------
    def check_drops(self, only_pid=None, near_x=None, max_dx=None, go_back=True):
        """有值得捡的掉落物就过去：先等宠物捡，最多 LOOT_DROP_WAIT 秒，还在就按捡取键。回传有没有去捡。
        only_pid / near_x / max_dx：只捡这一层、离 near_x 不超过 max_dx 的（回程顺路捡用）；go_back=False 捡完不自己回去。"""
        if MODE == "platform" or not LOOT_ON_DROP:
            return False
        now = time.time()
        if now - getattr(self.motion, "_inventory_seen_at", 0) < 1.0:
            return False
        resumed = getattr(self.motion, "resumed_t", 0)
        drops = [d for d in self.motion.recent_drops(1.0) if d[4] > resumed]
        if not hasattr(self, "_drop_seen"):
            self._drop_seen = {}
        # 12/03：卷轴记忆——卷轴掉下来的那一刻通常看得很清楚，之后常被钱堆 / 骨头 / 别的掉落物盖住就认不到了。
        # 确认过的卷轴记住位置 SCROLL_MEMORY_SECS 秒，就算后来看不到也照样过去捡（去过 / 捡到就忘掉）
        mem = getattr(self, "_scroll_mem", {})
        for wx, wy, name, sc, _t in drops:
            if is_scroll(name):
                k = (round(wx / 40), round(wy / 40))
                old_ = mem.get(k)
                mem[k] = (wx, wy, name, max(sc, old_[3]) if old_ else sc, old_[4] if old_ else now, now)
        for k in list(mem):
            if now - mem[k][5] > SCROLL_MEMORY_SECS or k in self._drop_seen:
                del mem[k]
        self._scroll_mem = mem
        vis = {(round(d[0] / 40), round(d[1] / 40)) for d in drops}
        for k, (wx, wy, name, sc, t0, t1) in mem.items():
            if k not in vis and now - t1 > 1.0:
                log_throttled(f"smem_{k}", f"    📜 {name} 现在被盖住看不到了，但 {now - t1:.0f} 秒前在这里（x={int(wx)}）→ 照样去捡", every=60.0)
                drops.append((wx, wy, name, sc, t1))
        if not drops:
            return False
        for k in [k for k, t in self._drop_seen.items() if now - t > 60]:
            del self._drop_seen[k]
        # 卷轴优先，同类再照信心高低
        skip = {}

        def why(wx, wy, name, sc, reason):
            skip[(round(wx / 40), round(wy / 40))] = reason
            log_throttled(f"dskip_{round(wx / 60)}_{round(wy / 60)}_{reason[:4]}",
                          f"    👀 {name}（{sc:.2f}）没去捡：{reason}", every=300.0)

        go = None
        for wx, wy, name, sc, _ in sorted(drops, key=lambda d: (not is_scroll(d[2]), -d[3])):
            key = (round(wx / 40), round(wy / 40))
            if key in self._drop_seen:
                pk = getattr(self, "_drop_picked", {}).get(key)
                if pk is not None and 1.2 < now - pk < 15:
                    # 说捡到了，过一下又在同一个位置看到：多半其实没捡起来 → 再去一次（只补一次）
                    self._drop_picked.pop(key, None)
                    del self._drop_seen[key]
                    self.log(f"    🔁 {name}（{sc:.2f}）刚才算捡到了，但同位置又看到 → 再去捡一次")
                else:
                    why(wx, wy, name, sc, f"{int(now - self._drop_seen[key])} 秒前刚去过这里")
                    continue
            me = getattr(self.motion.per, "last_state", None)
            if DROP_NEAR_SELF and me is not None and getattr(me, "ok", False) and me.x is not None \
                    and abs(wx - me.x) <= DROP_NEAR_SELF and abs(wy - me.y) <= 45 and not is_scroll(name):
                # 12/01：身边一直被认成掉落物的多半是宠物（小白雪人的光环、金蘑菇）或自己头上的特效；
                # 真的掉在身边，宠物也会捡，不用特地走过去（卷轴例外，照样去）
                why(wx, wy, name, sc, "就在身边（宠物会捡；也常是宠物 / 自己身上的东西）")
                continue
            bad = getattr(self, "_drop_bad", {})
            left = max([until - now for (bx, by), until in bad.items()
                        if until > now and abs(bx - wx) <= 100 and abs(by - wy) <= 60] or [0])
            if left > 0:
                why(wx, wy, name, sc, f"之前去了没捡到，冷却中（还有 {int(left)} 秒）")
                continue
            pl = self.md.find_platform(wx, wy, max_above=80, max_below=80)
            if pl is None:                               # 位置换算差一点：挑 x 范围内、上下最近的平台
                cands = [p for p in self.md.platforms
                         if p.x_min - 20 <= wx <= p.x_max + 20 and abs(p.surface_y_at(wx) - wy) <= 140]
                pl = min(cands, key=lambda p: abs(p.surface_y_at(wx) - wy)) if cands else None
            if pl is None:
                why(wx, wy, name, sc, f"算出来的位置（{int(wx)},{int(wy)}）附近找不到平台")
                continue
            if only_pid is not None and (pl.id != only_pid or (near_x is not None and max_dx is not None
                                                                and abs(wx - near_x) > max_dx)):
                continue                                 # 回程顺路：别层或太远的不绕过去
            go = (wx, wy, name, sc, pl)
            break
        self.motion.drop_skip = (now, skip)
        if go is None:
            return False
        self._release_wall_walk()
        for wx, wy, name, sc, pl in [go]:
            key = (round(wx / 40), round(wy / 40))
            self._drop_seen[key] = now
            snap = self._save_drop_snapshot(wx, wy, name, sc)
            self.log(f"{'📜' if is_scroll(name) else '💎'} 发现 {name} 信心 {sc:.2f}（P{pl.id} x={int(wx)}）→ 过去捡" + (f"　截图：{snap}" if snap else ""))
            record_event("掉落", f"{name} 信心 {sc:.2f}，P{pl.id} x={int(wx)} y={int(wy)}"
                         + (f"，截图 {snap}" if snap else ""), map_id=str(self.md.id))
            self.motion.looting = True
            self.motion._pickup_started = time.time()
            self.motion.no_fight = True                  # 捡东西来回都不放技能，省时间
            try:
                if not self.motion.go_to_platform(self.md, pl.id):
                    self.log("  ⚠ 去不了，放弃")
                    return True
                tx = min(max(wx, pl.x_min + WALK_SAFE_MARGIN), pl.x_max - WALK_SAFE_MARGIN)
                if not self.motion.walk_to_x(tx, tol=14, stay_on=pl.id, timeout=6):
                    self.log("  ⚠ 未走到拾取位置，结束本次拾取")
                    return True
                t0 = time.time()
                picked = False
                must = is_scroll(name) and SCROLL_MUST
                wait = LOOT_DROP_WAIT * (1.6 if must else 1.0)
                nudged = 0
                gone = 0
                last_scan = time.time()
                while time.time() - t0 < wait:
                    time.sleep(0.4)
                    st_pickup = self.motion.read()
                    if not st_pickup.ok or st_pickup.pid != pl.id:
                        self.log("  ⚠ 已离开目标平台，结束本次拾取")
                        break
                    scan, seen = getattr(self.motion,'drops_seen',(0,None))
                    if seen is None or not 0 <= time.time()-scan <= .6:
                        gone=0
                        continue
                    if scan <= last_scan:continue
                    last_scan=scan
                    if not any(abs(d[0] - wx) < 40 and abs(d[1] - wy) < 40 for d in self.motion.recent_drops(0.6)):
                        gone += 1                         # 连续两次（约 0.8 秒）都没看到才算捡到（#61：一闪没认到会误判）
                        if gone >= 2:
                            journal=getattr(self,"journal",None)
                            if journal and journal.valid:
                                journal.learn.add("拾取",time.time()-t0,LOOT_DROP_WAIT/2)
                                journal.event("掉落消失",item=str(name))
                            self.log("  ✅ 捡到了")
                            picked = True
                            self._drop_picked = getattr(self, "_drop_picked", {})
                            self._drop_picked[key] = time.time()
                            break
                        continue
                    gone = 0
                    journal=getattr(self,"journal",None)
                    pickup=LOOT_DROP_WAIT/2
                    if journal:pickup=journal.learn.value("拾取",pickup)
                    if time.time() - t0 > pickup and KEY_PICKUP:
                        self.kb.tap(KEY_PICKUP, 0.05)    # 宠物没捡：自己按捡取键
                    if must and nudged < 2 and time.time() - t0 > LOOT_DROP_WAIT * (0.7 + 0.4 * nudged):
                        nudged += 1                       # 卷轴：左右挪一点再按，常常只是没站准
                        st_ = self.motion.read()
                        if st_.ok and st_.x is not None:
                            self.motion.walk_to_x(wx + (12 if nudged == 1 else -12), tol=6, stay_on=pl.id, timeout=1.5)
                if not picked:
                    bad = getattr(self, "_drop_bad", {})
                    bad = {k: u for k, u in bad.items() if u > time.time()}
                    cd = 60 if must else DROP_FAIL_COOLDOWN
                    bad[(wx, wy)] = time.time() + cd
                    self._drop_bad = bad
                    if getattr(self,"journal",None):self.journal.event("拾取未确认",item=str(name),x=int(wx),y=int(wy))
                    self.log(f"  ⚠ 走到了也按了捡取还在（多半是认错或别人的东西）→ 这附近 "
                             + (f"{cd} 秒后再试（卷轴）" if must else f"{cd // 60:.0f} 分钟内不再去"))
                    record_event("掉落没捡到", f"{name} 信心 {sc:.2f}，P{pl.id} x={int(wx)}" + (f"，截图 {snap}" if snap else ""),
                                 map_id=str(self.md.id))
                if go_back and self.base_pid() is not None and pl.id != self.base_pid():
                    self.motion.go_to_platform(self.md, self.base_pid())  # 回定点/巡逻平台的路上也不打
            except PickupInterrupted as exc:
                self._scroll_mem.pop(key, None)
                self.log(f"  ↺ {exc}，重新判断当前位置")
            finally:
                self.motion._pickup_started = None
                self.motion.looting = False
                self.motion.no_fight = False
            return True
        return False

    # ---------------- 换站位（原地太久会掉伤害） ----------------
    def _guard(self, st, tracks, now):
        """12/02 定点护身：定点平台上刷出来、贴近自己（同一层、GUARD_RANGE px 内）的怪，
        先用技能清单里的单体快招（枪连击）马上打掉，再放大招 —— 免得放龙咆哮锁 2 秒多的时候被它撞下去。
        这样定点就能放在靠边、打得到最多怪的位置。"""
        if not GUARD_ON or not fixed_like() or st.platform is None or st.pid != HOME_PLATFORM:
            return False
        choices = [(i, sk) for i, sk in enumerate(SKILLS or []) if sk.get("key")
                   and sk.get("type") == "single" and not self._is_fixed_game_combo(sk)]
        if not choices:
            if not getattr(self, "_guard_warned", False):
                self._guard_warned = True
                self.log("⚠ 定点护身没开：技能清单里没有『单体』技能（例如枪连击）。加一个就会自动用")
            return False
        near = [(dx, dy) for _, dx, dy in tracks if abs(dy) <= 45 and 10 <= abs(dx) <= GUARD_RANGE]
        if not near:
            return False
        for index, sk in choices:
            if now - self.skill_last.get(index, 0.0) < float(sk.get("cd") or 0):
                continue
            rx, _, up, down, face = skill_box(sk)
            targets = [(dx, dy) for dx, dy in near if abs(dx) <= rx and in_skill_y(dy, up, down)]
            if not targets:
                continue
            dx = min(targets, key=lambda t: abs(t[0]))[0]
            side = "right" if dx > 0 else "left"
            if self.motion.attack(sk["key"], side if face else None) is False:return False
            self.skill_last[index] = now
            self.last_attack = now
            wait = sk.get("wait")
            self._next_cast = now + max(0.3, float(wait if wait is not None else 0.8))
            break
        else:
            return False
        self._guard_n = getattr(self, "_guard_n", 0) + 1
        log_throttled("guard", f"🛡 定点护身：同一层 {abs(int(dx))}px 有怪（{'右' if dx > 0 else '左'}边）→ 先用{sk.get('name') or sk['key']}打掉"
                               f"（累计 {self._guard_n} 次）", every=30.0)
        return True

    def _fixed_combo_skills(self):
        if not FIXED_ROAR_COMBO or MODE != "fixed":
            return None
        guard = roar = None
        for i, skill in enumerate(SKILLS or []):
            if not skill.get("key"):
                continue
            if skill.get("name") == "枪连击" and skill.get("type") == "single" and not self._is_fixed_game_combo(skill):
                guard = (i, skill)
            if skill.get("name") == "龙咆哮" and skill.get("type") == "aoe":
                roar = (i, skill)
        if guard and roar and guard[1]["key"] != roar[1]["key"]:
            return guard, roar
        if not getattr(self, "_combo_warned", False):
            self._combo_warned = True
            self.log("定点循环未启用：请给枪连击和龙咆哮设置各自的按键")
        return None

    def _fixed_combo(self, skills, st, tracks, now):
        """护身后最多接两次大招，每次出手前重新查看贴身怪。"""
        remaining, expires, last_tid = getattr(self, "_roar_combo", (0, 0.0, None))
        if now >= expires:
            remaining, last_tid = 0, None
        guard_i, guard = skills[0]
        roar_i, roar = skills[1]
        rx, _, up, down, _ = skill_box(guard)
        near = [(tid, dx) for tid, dx, dy in tracks
                if tid != last_tid and abs(dx) <= min(rx, GUARD_RANGE)
                and abs(dy) <= 45 and in_skill_y(dy, up, down)]
        if near:
            if now - self.skill_last.get(guard_i, 0.0) < float(guard.get("cd") or 0):
                return bool(remaining)  # 新贴身怪优先，等枪连击可用
            tid, dx = min(near, key=lambda target: abs(target[1]))
            side = ("right" if dx > 0 else "left") if dx else getattr(self.motion, "last_dir", None)
            if self.motion.attack(guard["key"], side) is False:return False
            self.skill_last[guard_i] = self.last_attack = now
            self._next_cast = now + max(0.3, float(guard.get("wait") or 0.8))
            self._roar_combo = (2, self._next_cast + 8.0, tid)
            self.log(f"🛡 定点循环：枪连击（P{st.pid}，贴身 {abs(dx):.0f}px）")
            return True
        if remaining <= 0:
            self._roar_combo = (0, 0.0, None)
            return False
        if now - self.skill_last.get(roar_i, 0.0) < float(roar.get("cd") or 0):
            return True
        if self.motion.attack(roar["key"], None) is False:return False
        self.skill_last[roar_i] = self.last_attack = now
        self._next_cast = now + max(float(roar.get("wait") or 2.35), float(MEASURED_LOCK or 2.30) + 0.05)
        self._roar_combo = (remaining - 1, expires, last_tid)
        self.log(f"⚔ 定点循环：龙咆哮 {3 - remaining}/2")
        return True

    def shifted(self, base_x, pid, key="home"):
        """回传目前应该站的位置：每 SHIFT_EVERY 秒轮流 中→右→中→左，限制在平台安全线内。"""
        if base_x is None:
            return base_x
        if SHIFT_EVERY <= 0 or SHIFT_DIST <= 0:
            p = next((q for q in self.md.platforms if q.id == pid), None)
            return int(p.center_x) if is_short(p) else base_x
        if not hasattr(self, "_shift"):
            self._shift = {}
        t0, idx = self._shift.get(key, (time.time(), 0))
        if time.time() - t0 >= SHIFT_EVERY:
            t0, idx = time.time(), (idx + 1) % 4
        self._shift[key] = (t0, idx)
        off = (0, SHIFT_DIST, 0, -SHIFT_DIST)[idx]
        p = next((q for q in self.md.platforms if q.id == pid), None)
        x = base_x + off
        if p is not None and off:
            # 换站位不往边缘那边换：换过去离边缘不到安全线 2 倍，就改往平台中间那边换
            m2 = max(WALK_SAFE_MARGIN, CAST_EDGE_SAFE + 10, 10) * 2
            if (off < 0 and x - p.x_min < m2) or (off > 0 and p.x_max - x < m2):
                x = base_x - off
                if x - p.x_min < m2 or p.x_max - x < m2:
                    x = base_x                         # 两边都靠边（平台短）：不换
        if p is not None:
            if is_short(p):
                return int(p.center_x)                 # 短平台：一律站中间，不换站位
            m = min(platform_margin(), max(0, (p.x_max-p.x_min)//2))
            x = min(max(x, p.x_min + m), p.x_max - m)
        return int(x)

    # ---------------- 增益技能 ----------------
    def buffs(self, force=False):
        """时间到就放增益技能（站在平台上才放；巡图捡物途中先延后，回定点再放）。"""
        if not force and getattr(self.motion, "looting", False):
            return False
        cast85=False
        now = time.time()
        for b in BUFFS or []:
            key, every = b.get("key"), float(b.get("every") or 0)
            if not key or every <= 0:
                continue
            k = f"{key}"
            if force or now - self.buff_last.get(k, 0) >= every:
                count = b.get("count", 1)
                if type(count) is not int or not 1 <= count <= 10:
                    count = 1
                for i in range(count):
                    if STOP_EVENT.is_set() or self.motion.paused:
                        return cast85
                    st = self.motion.read()
                    if (st.platform is None or st.on_ladder or STOP_EVENT.is_set()
                            or self.motion.paused or getattr(self.motion, "_lie_hit", False)
                            or getattr(self.motion,"lie_active",False) or getattr(self.motion,"manual_takeover",False)
                            or not st.ok or not getattr(st,"scroll_trusted",True)):
                        return cast85
                    with control85.activity(self,"增益"):
                        if i == 0:
                            self._release_patrol_attack()
                            self.kb.release_all()
                        if self.kb.tap(key, 0.06) is False:
                            self.log(f"增益 [{key}] 按键未确认，本次未更新计时")
                            return cast85
                        cast85=True
                        self.buff_last[k] = time.time()
                        self.log(f"✨ 增益 {b.get('name') or key} [{key}] 第 {i+1}/{count} 次按键")
                        if STOP_EVENT.wait(float(b.get("delay") or 0.8)):
                            return cast85

        return cast85

    # ---------------- 打怪（巡逻用） ----------------
    def _mob_weight(self, m):
        """同一个平台上的怪算 1 只；隔壁平台（隔着梯子 / 空隙）的算半只——技能打得到，但不该为了它们转身。"""
        st = getattr(getattr(getattr(self, "motion", None), "per", None), "last_state", None)
        pl = getattr(st, "platform", None) if st is not None else None
        if pl is None or st.x is None:
            return 1.0
        wx = st.x + m[0]
        return 1.0 if pl.x_min - 8 <= wx <= pl.x_max + 8 else 0.5

    def _choose_side(self, L, R, need=1, label=""):
        """L/R：往左、往右放打得到的怪。回传 'left'/'right'/None。
        同平台的怪算 1、隔壁平台的算 0.5。SIDE_STICKY：上一招打哪边就继续打哪边，
        除非另一边多 SIDE_SWITCH_MORE（预设 0.5，约等于多一只隔壁的 / 半只）以上，或另一边有怪贴近。"""
        cand = {sd: g for sd, g in (("left", L), ("right", R)) if len(g) >= need}
        if not cand:
            return None
        W = {sd: sum(self._mob_weight(m) for m in g) for sd, g in cand.items()}
        now = time.time()
        last = getattr(self, "_atk_side", None) if now - getattr(self, "_atk_side_t", 0.0) < 2.0 else None
        if SIDE_STICKY and last in cand:
            other = "right" if last == "left" else "left"
            og, lg = cand.get(other) or [], cand[last]
            close = [m for m in og if m not in lg and abs(m[0]) <= SIDE_FACE_CLOSE and self._mob_weight(m) >= 1]
            # 两侧都贴身时维持当前方向，避免每次选招都反转。
            own_close = any(abs(m[0])<=SIDE_FACE_CLOSE and self._mob_weight(m)>=1 for m in lg)
            advantage = W.get(other,0)-W[last]
            switch = bool(og and ((close and not own_close) or
                           (advantage>0 and advantage>=float(SIDE_SWITCH_MORE))))
            if switch and advantage<1 and not (close and not own_close):
                pending = getattr(self,"_pending_side",None)
                token = (label,other)
                if not pending or pending[0]!=token or now-pending[1]>.6:
                    self._pending_side = (token,now)
                    switch = False
                else:
                    switch = now-pending[1]>=.10
            else:
                self._pending_side = None
            side = other if switch else last
        else:
            side = max(cand, key=lambda sd: (W[sd], -min(abs(m[0]) for m in cand[sd])))
        if SIDE_LOG and len(cand) > 1 or (SIDE_LOG and side != last and last is not None):
            log_throttled("side", f"    ↔ {label or '技能'} → {'左' if side == 'left' else '右'}"
                                  f"（左 {W.get('left', 0):.1f} 只、右 {W.get('right', 0):.1f} 只；隔壁平台算半只）",
                          every=6.0)
        self._atk_side, self._atk_side_t = side, now
        return side

    def _is_fixed_roar(self, skill):
        # 军3 P5 的旧配置将龙咆哮保存为「主技能」。
        return (MODE == "fixed" and skill.get("type") == "aoe"
                and (skill.get("name") in ("龙咆哮", "龍咆哮")
                     or (skill.get("name") == "主技能" and skill.get("key") == KEY_ATTACK
                         and str(MAP_JSON).replace(chr(92), "/").rsplit("/", 1)[-1] == "101030112.json"
                         and HOME_PLATFORM == 5)))

    def _pick_skill(self, mobs, travel=False, *, combo_mobs=(), combo_only=False):
        self._pending_skill85=None
        started=time.perf_counter()
        try:
            return self._pick_skill_impl(mobs,travel,combo_mobs=combo_mobs,combo_only=combo_only)
        finally:
            self.decision_sample=(time.monotonic(),(time.perf_counter()-started)*1000)

    def _pick_skill_impl(self, mobs, travel=False, *, combo_mobs=(), combo_only=False):
        """技能清单模式：照顺序找第一个『冷却好了、范围内怪数够』的技能。"""
        now = time.time()
        ordered=enumerate(SKILLS)
        if (DYNAMIC_SKILLS40 and MODE=="platform" and not travel and not combo_only and mobs
                and not any(s.get("type")=="control" or self._is_fixed_game_combo(s) for s in SKILLS)):
            from 战斗与巡逻.决策层 import order
            j=getattr(self,"journal",None)
            avoid=j.avoid_key() if j and hasattr(j,'avoid_key') else None
            ordered=order(SKILLS,mobs,skill_box,in_skill_y,getattr(self,"_patrol_hold",None),avoid)
        for i, sk in ordered:
            key = sk.get("key")
            if not key or sk.get("type") == "teleport":      # 瞬移只给寻路用，不拿来打（#34）
                continue
            if not big_attack_health_ok(getattr(getattr(self,'per',None),'last_state',None),key):
                continue
            if now - self.skill_last.get(i, 0.0) < float(sk.get("cd") or 0):
                continue
            is_combo = self._is_fixed_game_combo(sk)
            if combo_only and not is_combo:
                continue
            targets = combo_mobs if is_combo else mobs
            delay = sk.get("wait")
            from 战斗与巡逻.控制入口 import cast_delay85
            wait = cast_delay85(delay,is_combo)
            if not travel and self._is_fixed_roar(sk) and (mobs or not ATTACK_ONLY_IF_MOBS):
                self._pending_skill85=(i,key)
                return key, None, max(float(sk.get("wait") or 2.35),
                                      float(MEASURED_LOCK or 2.30) + 0.05)
            rx, back, up, down, face = skill_box(sk)
            if travel:
                rx = min(rx, FIGHT_RANGE)
            need = max(1, int(sk.get("min") or 1))
            if not face:                                            # 全方位：左右对称的框
                inr = [m for m in targets if abs(m[0]) <= rx and in_skill_y(m[1], up, down)]
                if len(inr) < need:
                    continue
                self._pending_skill85=(i,key)
                return key, None, wait
            # 有方向：框只往面朝的那一边延伸（身后贴身的一小段也算），两边各算一次，挑怪多的那边
            L = [m for m in targets if -back <= -m[0] <= rx and in_skill_y(m[1], up, down)]
            R = [m for m in targets if -back <= m[0] <= rx and in_skill_y(m[1], up, down)]
            held = getattr(self, "_patrol_hold", None)
            if MODE == "platform" and not travel and sk.get("type") == "aoe" and held and held[0] == key:
                current, other = (L, R) if held[1] == "left" else (R, L)
                if len(current) >= need and len(other) < len(current) + 2:
                    self._pending_skill85=(i,key)
                    return key, held[1], wait
            side = self._choose_side(L, R, need, sk.get("name", ""))
            if side is None:
                continue
            self._pending_skill85=(i,key)
            return key, side, wait
        return None

    def main_key(self):
        if KEY_ATTACK:
            return KEY_ATTACK
        return next((sk["key"] for sk in SKILLS if sk.get("key") and sk.get("type") not in ("single", "teleport")),
                    next((sk["key"] for sk in SKILLS if sk.get("key") and sk.get("type")!="teleport"), None))

    def pick_attack(self, mobs, travel=False, *, reserve=True):
        """Legacy callers reserve immediately. Main loops commit only after send."""
        act=self._select85(mobs,travel)
        if act and reserve:control85.commit_skill(self,act[0],time.time())
        return act

    def _select85(self, mobs, travel=False):
        """依怪的位置决定放哪个技能。回传 (按键, 面向, 间隔) 或 None。
        travel=True（走路途中）：只理会同一层、副技能范围内的怪，避免为了远处的怪一直停下来。"""
        if not mobs:
            return None
        if travel:
            mobs = [m for m in mobs if abs(m[0]) <= FIGHT_RANGE and abs(m[1]) <= max(FIGHT_Y_RANGE, 90)]
            # 走路途中只理前方的怪（身后贴身的才回头）：不然身后打不死的怪会让角色一直左右转、原地抽搐
            d = {"left": -1, "right": 1}.get(getattr(self.motion, "travel_dir", None))
            if d:
                mobs = [m for m in mobs if m[0] * d >= -SKILL_BACK]
            if not mobs:
                return None
        if SKILLS:
            return self._pick_skill(mobs, travel)
        in_main = [m for m in mobs if in_main_range(m[0], m[1])]
        if KEY_ATTACK and len(in_main) >= max(1, ATTACK_MIN_MOBS):
            side = self._choose_side([m for m in in_main if m[0] < 0], [m for m in in_main if m[0] >= 0]) \
                if ATTACK_DIRECTIONAL else None
            return KEY_ATTACK, side, ATTACK_INTERVAL + ATTACK_STUN
        near = sorted((abs(m[0]), m) for m in mobs if abs(m[0]) <= FIGHT_RANGE and abs(m[1]) <= FIGHT_Y_RANGE)
        if near:
            m = near[0][1]
            key = close_key()
            if key:
                return key, ("left" if m[0] < 0 else "right"), (SKILL2_INTERVAL if KEY_SKILL2 else ATTACK_INTERVAL)
        if KEY_ATTACK and in_main:
            side = "left" if in_main[0][0] < 0 else "right"
            return KEY_ATTACK, (side if ATTACK_DIRECTIONAL else None), ATTACK_INTERVAL + ATTACK_STUN
        return None

    def _set_patrol_action(self, action, reason):
        previous = getattr(self, "patrol_single_status", "")
        if previous == action:
            return
        self.patrol_single_status = action
        self.log(_station_records85.action_change(previous, action, reason))

    def _patrol_pause_log(self, reason, st, pid):
        """记录巡逻停手原因，持续状态只在首次出现时记录。"""
        if hasattr(self, "_gaps"):
            self._gaps.note(reason)
        if reason:control85.phase(self,"停手",reason)
        previous = getattr(self, "_patrol_pause_reason", None)
        if reason == previous:
            return
        self._patrol_pause_reason = reason
        if reason in ("群攻范围内未确认目标","原目标暂失") and getattr(self,"journal",None):
            self.journal.event("无目标停手",reason=reason)
        if reason is None:
            log_throttled("patrol_attack_resumed",
                          _station_records85.resume(pid, st, previous), every=0.8)
            return
        view = self.motion._fresh_player()
        message = _station_records85.pause(reason, pid, st, view)
        log_throttled(f"patrol_pause_{reason}", message, every=1.2)

    def _release_patrol_attack(self):
        held = getattr(self, "_patrol_hold", None)
        if held is not None:
            from 战斗与巡逻.控制入口 import end_hold
            end_hold(self.kb,held[0],STOP_EVENT,StopBot)
            self._patrol_hold = None
            if hasattr(self, "_gaps"):
                self._gaps.release()
            self.motion._patrol_attack_recovery_until = time.monotonic() + PATROL_HOLD_RECOVERY_SECS
        self._contact85 = None

    def _hold_patrol_attack(self, key, side, pid, target_id):
        """走路交还按键后，短等新帧确认转向，再长按技能。"""
        if getattr(self, "_patrol_hold", None) == (key, side) and key in self.kb.down:
            return True
        self._release_patrol_attack()
        for direction in ("left", "right"):
            if direction in self.kb.down:
                self.kb.release(direction)
                self.motion._patrol_walk_released = (direction, time.monotonic())
        now = time.monotonic()
        previous = getattr(self.motion, "_patrol_walk_released", None)
        walking = (f"{previous[0]} 已松 {round((now - previous[1]) * 1000)}ms"
                   if previous and now - previous[1] <= 0.5 else "方向键已松")
        resumed = getattr(self.motion, "resumed_t", 0.0)
        outcome = "无需转向"
        checked85=None
        if side:
            samples=getattr(self.motion,"_turn60",())
            command,pressed=self.motion._last_hkey() if samples else (None,None)
            recent=flow85.same_heading(samples,now,pid,side,command,pressed,time.time(),
                                      getattr(self.motion,"_cast_t",0),FACE_EAT_WIN)
            if recent and not self.motion._facing_wrong_after_cast():
                outcome="近期朝向确认"
            else:
                unchanged = self.motion.face(side)
                if unchanged is True and command==side and flow85.confirmed_turn85(
                        samples,time.monotonic(),pid,side,pressed,time.time(),
                        getattr(self.motion,"_cast_t",0),FACE_EAT_WIN):
                    outcome="近期朝向确认"
            after_turn = time.monotonic()
            if outcome!="近期朝向确认":
                outcome = "朝向未确认"
            if outcome=="朝向未确认" and getattr(self.motion, "_sthread", None) is not None:
                deadline = after_turn + 0.16
                while time.monotonic() < deadline:
                    st = self.motion.read()
                    if not st.ok or st.pid != pid or st.on_ladder or getattr(self.motion, "resumed_t", 0.0) != resumed:
                        return False
                    command, pressed = self.motion._last_hkey()
                    seen, evidence60 = patrol60.facing(getattr(self.motion,"_turn60",()),
                                                      after_turn,pid,command,time.time()-(pressed or 0))
                    if seen and (seen == side or evidence60 == "视觉确认"):
                        outcome = evidence60
                        if seen != side and evidence60 == "视觉确认":
                            self.kb.tap(side, float(FACE_TAP))
                            outcome = "连续反向，补转一次"
                        elif (seen==side and getattr(st,'scroll_trusted',True)
                              and 0<=time.monotonic()-(getattr(st,'position_time85',None) or 0)<=.15):
                            checked85=st
                        break
                    time.sleep(0.01)
        st = checked85 if checked85 is not None else self.motion.read()
        if not st.ok or st.pid != pid or st.on_ladder or getattr(self.motion, "resumed_t", 0.0) != resumed:
            return False
        if not control85.execute(self,key,STOP_EVENT,hold=True,generation=resumed):return False
        self._patrol_hold = (key, side)
        self._patrol_hold_started_at = time.monotonic()
        self.log(f"    巡逻交接 #{target_id if target_id is not None else '?'}：{walking}，"
                 f"转向 {side or '不限'}（{outcome}），按住 {key}")
        return True

    @staticmethod
    def _patrol_hold_targets(skill, side, tracks):
        rx, back, up, down, face = skill_box(skill)
        if not face or side is None:
            return [t for t in tracks if abs(t[1]) <= rx and in_skill_y(t[2], up, down)]
        sign = -1 if side == "left" else 1
        return [t for t in tracks if -back <= sign * t[1] <= rx and in_skill_y(t[2], up, down)]

    def _stabilize_patrol_hold_side(self, act, held, skill, tracks, pending, now):
        """Keep a valid zero-cooldown hold through small or brief facing-score changes."""
        if (act is None or act[0] != held[0] or act[1] == held[1]
                or held[1] not in ("left", "right") or act[1] not in ("left", "right")):
            return act, None
        minimum = max(1, int(skill.get("min") or 1))
        current = len(self._patrol_hold_targets(skill, held[1], tracks))
        if current < minimum:
            return act, None
        keep = (act[0], held[1], act[2])
        opposite = len(self._patrol_hold_targets(skill, act[1], tracks))
        if opposite < current + 2:
            return keep, None
        frame=getattr(getattr(self,'motion',None),'mob_result_captured_at',None)
        if isinstance(frame,(float,int)):
            if not 0<=now-frame<.35:return keep,None
            now=frame  # Same observation cannot advance a turn.
        token = (held, act[1], getattr(self, "_patrol_hold_started_at", None))
        if pending is None or pending[0] != token or not 0 <= now - pending[2] <= 0.25:
            return keep, (token, now, now)
        if now - pending[1] < (.18 if opposite>=current+3 else .35):
            return keep, (token, pending[1], now)
        return act, None

    def _patrol_attack_ready(self, skills, tracks=None):
        if tracks is None:
            tracks = self.motion.scan_tracks() or []
        if not tracks:
            return False
        for skill in skills:
            minimum=max(1,int(skill.get("min") or 1))
            if minimum==1 and MODE=="platform" and PATROL_STYLE=="full":
                rx,back,up,down,face=skill_box(skill)
                # 两个朝向的并集，单目标命中即可停止遍历。
                limit=max(rx,back) if face else rx
                for track in tracks:
                    dx,dy=track[1],track[2]
                    if abs(dx)<=limit and (not face or abs(dx)>=-back) and in_skill_y(dy,up,down):
                        return True
            elif any(len(self._patrol_hold_targets(skill,side,tracks))>=minimum for side in ("left","right")):
                return True
        return False

    def fight_station(self, pid, x, dwell=None, bounds=None, stay_max=None, *, travel_clear=False, station_seconds=None):
        try:
            return self._fight_station(pid, x, dwell, bounds, stay_max, travel_clear=travel_clear,
                                       station_seconds=station_seconds)
        finally:
            self._release_patrol_attack()
            self.patrol_attack_sample = None
            summary80=getattr(self,"_spear_stats80",None)
            self._spear_stats80=None
            if summary80 is not None and summary80.c["frames"]:
                self.log(summary80.summary())
            if getattr(self, "patrol_single_status", ""):
                self._set_patrol_action("", "本段巡逻结束，清理攻击键")

    def _same_platform_tracks(self, st, tracks):
        if st.platform is None:
            return []
        same = []
        for track in tracks:
            _, dx, dy = track
            x, y = st.x + dx, st.y + dy
            platform = self.md.find_platform(x, y, max_above=32, max_below=24)
            if platform is not None and platform.id == st.pid:
                same.append(track)
        return same

    def _platform_sweep_target(self, pid, x, ends, tracks, now):
        """同一张图、平台和巡逻范围续用方向，直到到边或确认只有身后有怪。"""
        lo, hi = ends
        if hi - lo <= 48:
            center = (lo + hi) / 2
            return center if abs(center - x) > 20 else None
        area = (self.md.id, pid, lo, hi)
        previous = getattr(self, "_platform_sweep", None)
        guide=getattr(self,'_guide85',None)
        if guide and guide[0]==pid and not tracks:
            from 地图与寻路.路线收益 import segment
            waypoint=segment(guide[1],x,lo,hi)
            if waypoint is not None:
                self._platform_sweep=(area,guide[1]['direction'],None)
                return waypoint
            self._guide85=None
        if previous is None or previous[0] != area:
            direction = 1 if hi - x >= x - lo else -1
            clear_since = None
        else:
            _, direction, clear_since = previous

        edge = hi if direction > 0 else lo
        offsets = [dx for _, dx, dy in tracks
                   if abs(dy) <= CHASE_Y and lo - 16 <= x + dx <= hi + 16]
        front = any(dx * direction >= 0 for dx in offsets)
        behind = any(dx * direction < -24 for dx in offsets)
        if (edge - x) * direction <= 24:
            direction, clear_since = -direction, None
        elif PATROL_APPROACH and behind and not front:
            if clear_since is None:
                clear_since = now
            elif now - clear_since >= 0.5:
                direction, clear_since = -direction, None
        else:
            clear_since = None

        self._platform_sweep = (area, direction, clear_since)
        return hi if direction > 0 else lo

    @staticmethod
    def _patrol_travel_blockers(x, takeoff_x, tracks, reach):
        """Do not interrupt a transfer for distant enemies or enemies safely behind us."""
        if takeoff_x is None or x is None or abs(takeoff_x - x) <= 24:
            return any(abs(dx) <= min(reach, 56) for _, dx, _ in tracks)
        sign = 1 if takeoff_x > x else -1
        ahead = min(reach, 96, abs(takeoff_x - x) + 24)
        return any(-24 <= dx * sign <= ahead for _, dx, _ in tracks)

    @staticmethod
    def _patrol_inset_sweep(bounds, platform_bounds, drop_sides, resume_margin):
        """Leave extra braking room on exposed sides, without shrinking narrow spans to nothing."""
        lo, hi = bounds
        left, right = platform_bounds
        pad = min(24, max(0.0, (hi - lo - 48) / 2))
        if "left" in drop_sides:
            lo = max(lo, left + resume_margin + pad)
        if "right" in drop_sides:
            hi = min(hi, right - resume_margin - pad)
        return (lo, hi) if hi - lo >= 48 else bounds

    def _fight_station(self, pid, x, dwell=None, bounds=None, stay_max=None, *, travel_clear=False, station_seconds=None):
        """在这一站打到没怪（或超时）。被撞离平台/站位会自己回来。
        bounds：只在这个范围（世界 x）内走动（平台巡逻用）；stay_max：最多打几秒。"""
        import 地图与寻路.平台分析 as platform63, 战斗与巡逻.站位补扫 as station80, 战斗与巡逻.无双矛 as spear80, 战斗与巡逻.控制入口 as control85
        visit=station80.Visit()
        spear=None
        if (MODE=="platform" and not travel_clear and not getattr(self,"_flower_keep_fighting",False)
                and spear80.enabled(getattr(self.md,"id",None),pid,SKILLS)):
            spear=spear80.Stats(SKILLS[0].get("cn_id"))
            self._spear_stats80=spear
        anchor80=spear is not None and PATROL_STYLE=="anchor" and PLAT_X is None and PATROL_APPROACH
        stay_max = PATROL_STAY_MAX if stay_max is None else stay_max
        full = MODE == "platform" and PATROL_STYLE == "full"
        timed = full and not travel_clear and station_seconds is not None
        sparse85=None
        import 战斗与巡逻.巡逻决策 as decisions85
        regions85=decisions85.Regions()
        contact85=decisions85.Contact()
        since85=time.monotonic()
        next85=getattr(self,"_ordered_next85",None) if full and not timed and not travel_clear else None
        adaptive25=timed and getattr(self,"_density_next",None) is not None
        if adaptive25:
            review_until=None
            from 地图与寻路.导航扩展 import Density,crowded
            density25=Density()
        rest_empty_sweep = sweep_can_rest() and not travel_clear
        deadline = time.monotonic() + station_seconds if timed else None
        if timed:
            stay_max = station_seconds
        empty_verified_at = empty_last_at = None
        window = evidence.EmptyWindow()
        if MODE == "platform":
            if not hasattr(self, "_gaps"):
                self._gaps = evidence.Gaps()
            if hasattr(self._gaps,"bind85"):
                self._gaps.bind85(getattr(self,"journal",None))
            if full and not travel_clear:
                from 数据与分析.证据复盘 import record as _record_review85
                _record_review85(getattr(self,"journal",None),"站点进入",station=pid)
            self._gaps.note("换站或重新进入战斗")
        import 战斗与巡逻.巡逻定位 as patrol_position, 战斗与巡逻.远程巡逻 as ranged_patrol, 战斗与巡逻.巡逻控制 as patrol60
        ranged = ranged_patrol.primary(SKILLS or []) if MODE=="platform" else None
        tele = teleport_skill() if ranged and ranged["ranged"]=="mage" and ranged.get("advanced") else None
        self._close_seen = None
        from 战斗与巡逻.站位补扫 import scout
        scans=scout(self)
        scouted = set()

        def available():
            clock = time.time()
            return [sk for i,sk in enumerate(SKILLS)
                    if sk.get("key") and sk.get("type") != "teleport"
                    and clock-self.skill_last.get(i,0) >= float(sk.get("cd") or 0)]

        import 战斗与巡逻.战斗逻辑 as combat64
        feedback64=combat64.Feedback()
        import 配置与维护.异常恢复 as recover66
        idle66=recover66.Idle()
        import 战斗与巡逻.战术决策 as tactics70
        last_step70 = -100
        def groups_at(state, seen, skills):
            shifts={}
            if DYNAMIC_SKILLS40 or MODE=="platform":
                captured=getattr(self.motion,"mob_result_captured_at",None)
                age=time.monotonic()-captured if isinstance(captured,(int,float)) else .4
                if 0<=age<=.35:
                    shifts=combat64.snapshot_shift(self.motion,captured,age)
            for sk in skills:
                rx, back, up, down, face = skill_box(sk)
                xs = [state.x+dx+shifts.get(tid,0) for tid,dx,dy in seen if in_skill_y(dy,up,down)]
                if ranged:
                    journal=getattr(self,"journal",None)
                    base=.90 if (full and not travel_clear and _claw240(ranged)
                            and sk.get("key")==ranged.get("key") and str(sk.get("cn_id"))=="2001005"
                            and sk.get("rx")==240) else .85
                    rx = float(sk.get("rx") or 150)*(journal.learn.value("站位/"+str(sk.get("key")),base) if journal else base)
                yield rx, back, face, max(1,int(sk.get("min") or 1)), xs

        empty_since = None
        t0 = time.monotonic()
        visit.last_seen = time.time()
        visit.last_seen_mono85 = time.monotonic()
        stay_min = PATROL_STAY_MIN if dwell is None else dwell
        hold_skills = {sk["key"]: sk for sk in SKILLS
                       if MODE == "platform" and patrol_can_hold(sk)}
        # 本轮只配置强力攻击时，单打持续跟同一个追踪编号。
        single_skill = patrol_single_skill() if MODE == "platform" else None
        pending_hold_side = None
        target_wait_since = None
        locked_approach_since = None
        resumed_at = getattr(self.motion, "resumed_t", 0.0)
        need_fresh_result = False
        if single_skill is not None:
            self._set_patrol_action("单打 · 寻找目标", "开始本段巡逻")
        mobs_probe = self.motion.mobs_rel()
        if mobs_probe is None:                         # 没有怪物模板：盲放几次
            return _station_without_detector(self, visit, pid, timed, deadline, stay_min, t0)
        p = next((q for q in self.md.platforms if q.id == pid), None)
        m = WALK_SAFE_MARGIN
        m = max(m, CAST_EDGE_SAFE)
        safe = (p.x_min + m, p.x_max - m) if p is not None and p.x_max - p.x_min > m * 3 else None
        if is_short(p):
            safe = (p.center_x - 4, p.center_x + 4)        # 短平台：站中间，不追怪
        if bounds is not None:
            safe = (max(bounds[0], safe[0]), min(bounds[1], safe[1])) if safe else tuple(bounds)
        drop_sides = wall_sides = ()
        wall_reacquire = evidence.WallReacquire()
        if MODE == "platform" and p is not None and not is_short(p):
            width = p.x_max - p.x_min
            edge_margin = min(max(64, CAST_EDGE_SAFE, WALK_SAFE_MARGIN), width / 4)
            resume_margin = min(edge_margin + 32, width * 0.4)
            drop_sides = tuple(side for side in ("left", "right") if not self.motion.edge_is_wall(p, side))
            wall_sides = tuple(side for side in ("left", "right") if side not in drop_sides)
            inner_lo = p.x_min + resume_margin if "left" in drop_sides else p.x_min
            inner_hi = p.x_max - resume_margin if "right" in drop_sides else p.x_max
            if safe is None:
                safe = (inner_lo, inner_hi)
            else:
                safe = tuple(min(inner_hi, max(inner_lo, endpoint)) for endpoint in safe)
            if x is not None:
                x = min(safe[1], max(safe[0], x))
        if full and p is not None:
            safe=platform63.inner(getattr(self,'md',None),p,safe)
            if safe and x is not None:x=min(safe[1],max(safe[0],x))
        reach = FIGHT_RANGE if KEY_SKILL2 else ATTACK_RANGE_X
        if SKILLS:
            rr = [float(sk.get("rx") or 150) for sk in SKILLS if sk.get("key")]
            reach = min(rr) if rr else reach
        if ranged:
            reach = float(ranged["rx"])

        def interrupt_walk(walking):
            if not walking.ok or walking.pid!=pid or walking.on_ladder:
                return True
            current = self._same_platform_tracks(walking,self.motion.scan_tracks(walking) or [])
            return self._patrol_attack_ready(available(),current) or self.flower_due()

        def try_blink(target):
            if not tele or travel_clear or not confirmed or self._patrol_attack_ready(available(),tracks):
                return False
            if not 0 <= time.monotonic()-stamp <= .35:
                return False
            return ranged_patrol.blink(self,st,target,safe,tracks,tele,reach,STOP_EVENT)
        last_pack60 = None
        danger60=getattr(self,"_active_threat60",None) if MODE=="platform" else None
        memory60 = patrol60.TargetMemory()
        edges = []
        sweep_ends = None
        if PATROL_STYLE in ("sweep", "full") and safe:
            st = self.motion.read()
            # 12/02：只扫到『这个平台的出生点 ± 半个攻击距离』就好，不用走到平台尽头（尽头没怪，白走）
            lo, hi = safe
            try:
                sx = []
                for m_ in (self.md.mobs or []):
                    q_ = self.md.find_platform(m_["x"], m_["y"]) if "x" in m_ and "y" in m_ else None
                    if q_ is not None and p is not None and q_.id == p.id:
                        sx.append(m_["x"])
            except Exception:
                sx = []
            if sx:
                lo = max(lo, min(min(sx) - reach * 0.5, hi))
                hi = min(hi, max(max(sx) + reach * 0.5, lo))
            if MODE == "platform":
                sweep_ends = self._patrol_inset_sweep(
                    (lo, hi), (p.x_min, p.x_max), drop_sides, resume_margin) if drop_sides else (lo, hi)
            else:
                # 其他巡图任务仍以单站为单位。
                edges = sorted((lo, hi), key=lambda ex: -abs(ex - (st.x or ex)))
        monitor_patrol_cast_wait = sweep_can_rest()
        review85=control85.ReviewTimeout()
        departure85=decisions85.Departure()
        replacement44=station80.Replacement85()
        from 配置与维护.专项规则 import matches
        p1_review85=bool(full and not timed and not travel_clear and next85 is not None and next85!=pid and len(SKILLS)==1
                         and matches("departure_review",getattr(getattr(self,"md",None),"id",""),pid)
                         and ranged and _claw240(ranged) and getattr(self,"_smart_active",None) is None)
        scout_count85=0
        last_target85=None
        fresh_after85=0.0
        visit.patrol_cast_ready_at = getattr(self,"_patrol_cast_ready_at",0.0) if monitor_patrol_cast_wait else 0.0
        while True:
            st = self.motion.read()
            now = time.time()
            tick85 = time.monotonic()
            waiting_for_skill = monitor_patrol_cast_wait and time.monotonic() < visit.patrol_cast_ready_at
            if not waiting_for_skill:
                exit_reason=station80.leave(st,pid,visit.locked_tid,safe,tick85-t0,stay_max,travel_clear,
                                            full,last_pack60,timed,adaptive25,deadline,time.monotonic())
                if exit_reason=="limit" and next85 is not None and decisions85.available(self.motion,st,pid,resumed_at):
                    from 战斗与巡逻.巡逻控制 import station_limit
                    bound85=station_limit(stay_max,last_pack60)
                    proof85=getattr(getattr(self,"journal",None),"progress85",None)
                    if contact85.extend(time.monotonic(),tick85-t0,bound85,proof85,pid,since85):
                        log_throttled("finish85",f"P{pid} 到时仍有可打目标，短时续打",every=2)
                        exit_reason=None
                if exit_reason=="timer" and getattr(self,"_smart_active",None) is not None and not travel_clear and not self.flower_due():
                    from 地图与寻路.移动边界 import finish_contact
                    if finish_contact(self,st,pid,deadline,time.monotonic()):
                        exit_reason=None
                # 到期的接花请求不能被普通驻留超时吞掉，跨台途中保留离站优先级。
                if (not exit_reason or (full and not travel_clear and st.ok and st.pid==pid and not st.on_ladder)) and self.flower_due():
                    if full and not travel_clear:
                        self._flower_interrupt = True
                        self._flower_remaining = max(0,deadline-time.monotonic()) if timed else None
                    break
                if exit_reason:
                    if exit_reason=="limit":
                        age85=time.monotonic()-contact85.fresh
                        from 数据与分析.证据复盘 import record as _record_review85
                        _record_review85(getattr(self,"journal",None),"保护离站",reason="未判清场",station=pid,
                                         dwell_s=round(tick85-t0,3),scouts85=scout_count85,
                                         last_target_s=None if last_target85 is None else round(tick85-last_target85,3),
                                         fresh_halves85=len(decisions85.fresh_halves85(regions85,sweep_ends or (),time.monotonic())),
                                         age_ms=round(age85*1000,1) if 0<=age85<=.35 else None)
                        evidence85=f"{age85*1000:.0f}ms" if 0<=age85<=.35 else "无新鲜可攻证据"
                        self.log(f"    全图巡逻 P{pid}：复核或续打达到保护上限，暂换站（未判清场） 驻留{tick85-t0:.2f}s 最近可攻={evidence85}")
                    break
            current_resume = getattr(self.motion, "resumed_t", 0.0)
            if MODE == "platform" and current_resume != resumed_at:
                resumed_at = current_resume
                last_target85=None
                contact85=decisions85.Contact()
                regions85=decisions85.Regions()
                since85=time.monotonic()
                sparse85=None
                fresh_after85=time.monotonic()
                pending_hold_side=None
                from 战斗与巡逻.控制入口 import resumed
                resumed(self)
                if spear is not None:spear.reset()
                visit.chase = visit.replace80 = visit.redirect80 = None
                visit.progress80.reset()
                self._release_patrol_attack()
                visit.locked_tid = None
                target_wait_since = None
                self._platform_sweep = None
                scouted.clear()
                visit.previous_goal = visit.braked_for = None
                need_fresh_result = True
                self._set_patrol_action("巡逻 · 重新确认", "暂停或手动接管结束，清理旧目标和方向")
            captured85=getattr(self.per,"frame_captured_at",None) if fresh_after85 else None
            if fresh_after85:
                if not isinstance(captured85,(float,int)) or not captured85 >= fresh_after85:
                    if time.monotonic()-fresh_after85 >= .8:
                        self._release_patrol_attack()
                        log_throttled("handoff_timeout85","交接后画面未更新，本轮结束，未判清场",every=5.)
                        return visit.casts
                    control85.phase(self,"复核","交接后等待新画面")
                    if STOP_EVENT.wait(.025):raise StopBot()
                    continue
                fresh_after85=0.0
            if need_fresh_result:
                control85.phase(self,"复核","等待恢复后新画面")
                cutoff = getattr(self.motion, "resume_capture_cutoff", 0.0)
                if not st.ok or (getattr(self.per, "frame_captured_at", None) or 0.0) < cutoff:
                    if STOP_EVENT.wait(.025):raise StopBot()
                    continue
                result = getattr(self.motion, "_mob_result", None)
                if (st.pid == pid and not st.on_ladder and getattr(self.motion, "_sthread", None) is not None
                        and (result is None or result[0] < cutoff)
                        and time.monotonic() - cutoff < 0.8):
                    if STOP_EVENT.wait(.025):raise StopBot()
                    continue
                need_fresh_result = False
                self.log(f"    巡逻恢复：新画面确认位置 {st}，重新选择动作")
            smart=getattr(self,"_smart_active",None)
            if smart is not None and timed and st.ok and getattr(st,"scroll_trusted",True):
                check66=time.monotonic()
                smart.observe(self.motion,check66,self._smart_reach)
                busy66=(waiting_for_skill or getattr(self,"_patrol_hold",None) or
                        check66-getattr(self.motion,"_cast_clock",0)<.5 or
                        getattr(self.motion,"paused",False) or getattr(self.motion,"manual_takeover",False))
                if idle66.due(st,check66,busy66):
                    visit.previous_goal=None
                    smart.next_check=0
                    smart.costs.clear()
                    self.motion._idle_review66=check66
                    self.log(f"停顿复核 P{st.pid} x={st.x:.0f}，连续3秒未出手且位置不变，角色={getattr(self.motion,'_role_state','未知')}，重新评估站位和路线")
            if (not waiting_for_skill and smart is not None and timed and getattr(st,"scroll_trusted",True)
                    and smart.switch(self,st,time.monotonic(),self._smart_reach)):
                break
            on_patrol_platform = st.ok and st.pid == pid and not st.on_ladder
            if not on_patrol_platform:
                visit.retreat_settled = None
                if MODE == "platform":
                    reason = ("小地图未定位" if not st.ok else "挂绳" if st.on_ladder else
                              "等待落地" if st.platform is None else f"已到 P{st.pid}")
                    self._patrol_pause_log(reason, st, pid)
                self._release_patrol_attack()
                if single_skill is not None:
                    self._set_patrol_action("单打 · 等待定位／回平台", "定位异常或离开目标平台，松开攻击键")
            if MODE == "platform" and st.ok and st.on_ladder:
                return visit.casts  # 下一轮从梯绳直接规划回巡逻平台
            if st.platform is not None and st.pid != pid:
                if MODE == "platform" and PATROL_STYLE == "full":
                    if (timed and st.ok and getattr(st,"scroll_trusted",True)
                            and st.pid in getattr(self,"_active_layer",())):
                        self._layer_handoff=st.platform
                        return visit.casts
                    self.log(f"    全图巡逻：离开 P{pid} 落到 P{st.pid}，从当前位置走下一站")
                    return visit.casts
                self.log(f"    被撞到 P{st.pid}，回 P{pid}")
                self.motion.no_fight = MODE == "platform" and bool(RETURN_NO_FIGHT)
                try:
                    ok = self._recover_platform(pid)
                finally:
                    self.motion.no_fight = False
                if not ok:
                    break
                continue
            if MODE == "platform" and not on_patrol_platform:
                if target_wait_since is None:
                    target_wait_since = time.monotonic()
                if time.monotonic() - target_wait_since >= 0.8:
                    visit.locked_tid = visit.locked_world = locked_approach_since = None
                time.sleep(0.03)
                continue  # 受击短暂离地：松攻击，保留短时锁定，等实际站稳再判断。
            if st.ok and not waiting_for_skill:
                from 战斗与巡逻.控制入口 import essentials
                if essentials(self,st,AMMO_ENABLED):
                    if full and not travel_clear:
                        self._ammo_interrupted=True
                        self._ammo_remaining=max(.1,deadline-time.monotonic()+getattr(self,"_supply_elapsed",0)) if timed else None
                    return visit.casts
            if drop_sides and on_patrol_platform:
                if _station_edge(self, visit, st, p, pid, drop_sides, edge_margin, resume_margin, waiting_for_skill):
                    if visit.retreat_side is None:fresh_after85=time.monotonic()
                    continue
            if waiting_for_skill:
                control85.phase(self,"技能等待")
                # A cast's configured wait still blocks another cast. Keep
                # checking foothold/edge first so a knockback cannot hide
                # behind an uninterruptible animation sleep.
                delay85 = control85.cast_poll85(visit.patrol_cast_ready_at - time.monotonic(), .035)
                if STOP_EVENT.wait(delay85):
                    break
                continue
            if self.buffs() is True:
                fresh_after85=time.monotonic()
                control85.clear_intent(visit)
                continue
            if MODE == "platform" and getattr(self.motion, "_sthread", None) is not None:
                self.motion.mob_result_captured_at = None
            tracks = self.motion.scan_tracks(st) or []
            if (MODE == "platform" or hold_skills) and patrol_target_pid() is None:
                tracks = self._same_platform_tracks(st, tracks)
            all_seen60=tracks
            priority60=[]
            clear = False
            stamp = None
            trusted = confirmed = False
            if MODE == "platform":
                frame85=control85.observe(self.motion,st,on_patrol_platform,tracks,time.monotonic())
                self._last_frame85=frame85
                if not frame85.status[-1]:
                    control85.phase(self,"复核","画面过期" if not frame85.status[1] else "平台或识别未确认")
                stamp,valid,confirmed,trusted=frame85.status
                if getattr(self,'__dict__',{}).get('_recovery85') is not None:
                    _watch85.note(self,'decision',stamp,valid and confirmed and trusted)
                if review85.expired(on_patrol_platform and not confirmed,time.monotonic()):
                    self._release_patrol_attack()
                    control85.clear_intent(visit)
                    if spear is not None:spear.reset()
                    target_wait_since=empty_verified_at=empty_last_at=None
                    log_throttled("review85_timeout","持续未确认，清除旧追击并等待新证据，未判清场",every=5.)
                    if smart is not None:
                        smart.next_check=0
                        smart.costs.clear()
                tracks=list(frame85.tracks)
                all_seen60=tracks
                if trusted:
                    self.mini_seen60=(stamp,pid,len(all_seen60))
                    self.ui_target85=(stamp,pid,min(abs(t[1]) for t in tracks)) if tracks else None
                if danger60 is not None and trusted:
                    danger60.reset_if_needed(self.motion)
                    priority60=danger60.observed(self.motion,st,tracks,time.monotonic()) or []
                    # 只读补采，不依赖本轮是否进入出手分支。
                    pending85=getattr(feedback64,"edge85",None)
                    if full and pending85 and stamp is not None and 0<stamp-pending85["last_cast"]<=.60:
                        from 战斗与巡逻.边缘证据 import observe as follow_edge85
                        token85=pending85["token"]
                        follow_edge85(feedback64,self,SKILLS,token85[4],pid,token85[5],all_seen60,
                                      token85[3],stamp,trusted,time.monotonic(),danger60,False,skill_box,in_skill_y)
                    if danger60.focus and travel_clear:
                        target60=[t for t in tracks if (pid,t[0])==danger60.focus]
                        if not target60:
                            self._release_patrol_attack()
                            if tracks or clear:break
                            time.sleep(.03)
                            continue
                        priority60=target60
                        tracks=target60
                if travel_clear and danger60 is not None and danger60.focus and not trusted:
                    self._release_patrol_attack()
                    time.sleep(.03)
                    continue
                if full and (tracks or not trusted):
                    empty_since = None
                if full and trusted and tracks:last_target85=stamp
                ordinary44 = (full and not timed and not travel_clear and next85 is not None and next85!=pid
                              and len(SKILLS)==1 and (ranged is not None or single_skill is not None) and not priority60 and not getattr(danger60,"focus",None)
                              and not getattr(self,"_flower_keep_fighting",False))
                if (full and trusted and len(tracks)>=2 and
                        (not (p1_review85 or ordinary44) or (stamp is not None and 0<=time.monotonic()-stamp<.35
                         and self._patrol_attack_ready(available() if p1_review85 else SKILLS,tracks)))):
                    last_pack60 = tick85-t0
                clear = window.update(stamp, trusted if full else confirmed and on_patrol_platform, bool(tracks))
                if next85 is not None:
                    contact85.observe(stamp,len(tracks),trusted and bool(tracks) and self._patrol_attack_ready(available(),tracks),
                                      bool(priority60 or visit.locked_tid is not None or getattr(self,"_patrol_hold",None)))
                verified_empty44 = (ordinary44 and clear and not tracks and trusted and on_patrol_platform
                                    and stamp is not None and 0<=time.monotonic()-stamp<.20
                                    and p is not None and sweep_ends and not p1_review85 and self.motion.route_station_empty(p,sweep_ends))
                if full and not verified_empty44 and not tracks and trusted and not STOP_EVENT.is_set() and patrol60.holds_gap(
                        memory60,pid,getattr(self,"_patrol_hold",None),
                        getattr(self,"_patrol_hold_started_at",None),time.monotonic()):
                    time.sleep(.025)
                    continue
                if next85 is not None and next85!=pid:
                    if trusted and sweep_ends and p is not None:
                        regions85.update(self.motion,p,sweep_ends,[st.x+t[1] for t in tracks],time.monotonic(),next85,self.md)
                    elif not trusted:
                        regions85=decisions85.Regions()
                    from 地图与寻路.平台转移 import sparse
                    clock85=time.monotonic()
                    eligible85=(trusted and on_patrol_platform and not priority60 and visit.locked_tid is None
                        and not getattr(self,"_patrol_hold",None) and not getattr(self,"_flower_keep_fighting",False)
                        and not getattr(danger60,"focus",None)
                        and ((clear and not tracks) or (len(tracks)==1 and abs(tracks[0][1])>max(180,reach+50)
                             and not visit.hits.get(tracks[0][0]) and not self._patrol_attack_ready(available(),tracks)))
                        and (regions85.better(clock85) or (clear and not tracks and regions85.complete(clock85))))
                    sparse85,leave85=sparse(sparse85,stamp,clock85,eligible85)
                    # Both halves were independently confirmed over three samples.
                    if eligible85 and not tracks and regions85.complete(clock85):
                        leave85=True
                    # Empty and sparse departures share one final fresh-frame guard.
                    complete85=bool(trusted and not tracks and clear and self.motion.route_station_empty(p,sweep_ends))
                    if not departure85.allow(stamp,trusted and (eligible85 or complete85)):
                        if leave85 or complete85:
                            self._release_patrol_attack()
                            time.sleep(.025)
                            continue
                    elif leave85:
                        self._release_patrol_attack()
                        reason85="下站近期密集" if regions85.better(clock85) else "两侧近期均已扫清"
                        self.log(f"动态换层 P{pid} → P{next85}：本层可见 {len(tracks)}，{reason85}")
                        if getattr(self,"journal",None):self.journal.event("动态离站",reason=reason85)
                        break
                if adaptive25:
                    if not trusted:clear=False
                    better=(trusted and len(tracks)==1 and crowded(self.md,getattr(self.motion,"_route_frames",()),self._density_next,time.monotonic()))
                    if not priority60 and density25.leave(stamp,len(tracks),trusted,better):
                        self.log(f"按怪量 P{pid} 剩一只，"+("下站密集" if better else "持续未增怪")+f"，转 P{self._density_next}")
                        break
                    if trusted and tracks:review_until=None
                    if time.monotonic()>=deadline:
                        if trusted and len(tracks)>=2:
                            deadline=time.monotonic()+3
                        elif trusted and tracks:
                            deadline=time.monotonic()+.7
                        elif review_until is None:
                            review_until=time.monotonic()+2.5
                            self.log(f"按怪量 P{pid} 暂无可靠目标，复核定位和可见区域")
                        elif time.monotonic()>=review_until:
                            reason="定位或快照失效" if not trusted else "未覆盖全站或有遮挡"
                            self.log(f"按怪量 P{pid} {reason}，暂跳过，未判清场")
                            break
                if tracks or not clear or not confirmed or not on_patrol_platform:
                    empty_verified_at = None
                if not tracks:
                    self._gaps.note("无同层目标" if confirmed else "定位或识别未确认")
                if confirmed:
                    wall_reacquire.reset()
                if on_patrol_platform and not tracks and not clear and (full or tick85-t0 < stay_max):
                    now_capture=time.monotonic()
                    inward=wall_reacquire.direction(st,p,wall_sides,getattr(self.per,'frame_captured_at',None),
                        now_capture,getattr(self.motion,'_role_state',None)=='lost')
                    if inward and not STOP_EVENT.is_set() and self.motion._game_focused():
                        self._release_patrol_attack()
                        target, band=evidence.wall_reacquire_band(p,inward)
                        self.log(f'    巡逻贴墙重新定位：P{pid} x={st.x}，向台内 x={target:.0f} 短走后重新识别')
                        self.motion.walk_to_x(target,stay_on=pid,timeout=.64,fixed_return=True,
                            stop_in=band,stop_raw=True,patrol_should_yield=lambda s: s.on_ladder)
                        continue
                    if not confirmed and tick85-t0 > 1.2:
                        role = getattr(self.motion,"_role_state","未知")
                        why = ("人物定位丢失" if role=="lost" else "无识别快照" if stamp is None else
                               f"快照超时 {(time.monotonic()-stamp)*1000:.0f}ms" if not valid else "人物位置未复核")
                        note85=getattr(self.motion,'_scan_note85',None)
                        if isinstance(note85,tuple) and 0<=time.monotonic()-note85[0]<1:
                            why+=f" · 最近扫描 {note85[1]} {note85[2]}ms"
                        log_throttled("patrol_no_frame", f"巡逻 P{pid} 等待有效识别帧 · {why}，未判清场", every=5.0)
                    if (not clear and not travel_clear and
                            flow85.bridge(self,st,pid,visit.locked_tid,trusted,time.monotonic())
                            and not STOP_EVENT.wait(0)):
                        time.sleep(.02)
                        continue
                    if not valid or not confirmed or time.monotonic()-visit.aoe_last_target_at > .12:
                        self._release_patrol_attack()
                    scanner85=vars(self.motion).get('_scanner85')
                    if not confirmed and isinstance(scanner85,_scanner85.ScanSession):
                        scanner85.wait_result85(self.motion,getattr(self.motion,'_decision70',None))
                    else:
                        time.sleep(.025)
                    continue
            if full and on_patrol_platform:
                if tracks:
                    scouted.clear()
                    scans.clear(pid)
                    empty_since = None
                elif empty_since is None:
                    empty_since = tick85
                if not tracks and clear and (complete85 if next85 is not None and next85!=pid else self.motion.route_station_empty(p, sweep_ends)):
                    if timed:
                        self._release_patrol_attack()
                        if adaptive25 or globals().get("PATROL_SKIP_EMPTY_TIMED", False):
                            if empty_verified_at is None or empty_last_at is None or stamp-empty_last_at > .5 or stamp < empty_last_at:
                                empty_verified_at = stamp
                            empty_last_at = stamp
                            if adaptive25 or stamp-empty_verified_at >= 2.0:
                                self.log(f"    全图巡逻 P{pid}：整站可见且持续无怪，提前换站")
                                break
                        time.sleep(0.05)
                        continue
                    self.log(f"    全图巡逻 P{pid}：连续确认站内巡查范围无怪，直接换站")
                    break
                empty_verified_at = None
                if not timed and not tracks and tick85 - t0 >= stay_max:
                    log_throttled("review60",f"P{pid} 复核尚未看清的区域",every=3)
            if priority60:
                focus60=priority60[0]
                if self._patrol_attack_ready(available(),[focus60]):
                    if single_skill is not None:visit.locked_tid=focus60[0]
                    tracks=combat64.prioritize(tracks,focus60,single_skill is not None or travel_clear)
                elif not self._patrol_attack_ready(available(),tracks):
                    tracks=priority60
            if single_skill is not None:
                self.patrol_attack_sample = (time.monotonic(), tuple(tracks))
            mobs = [(dx, dy) for _, dx, dy in tracks]
            if ranged and not travel_clear and confirmed and safe and self._patrol_attack_ready(available(),tracks):
                if ranged_patrol.close_move(self,st,safe,tracks,ranged,STOP_EVENT):
                    visit.last_seen = now
                    visit.last_seen_mono85 = time.monotonic()
                    continue
            before_pick = None
            locked_track = next((t for t in tracks if t[0] == visit.locked_tid), None)
            if visit.locked_tid is not None and on_patrol_platform and p is not None:
                if locked_track is None and visit.locked_world is not None:
                    lx, ly = visit.locked_world
                    near = [t for t in tracks
                            if abs(st.x + t[1] - lx) <= 40 and abs(st.y + t[2] - ly) <= 24
                            and p.x_min <= st.x + t[1] <= p.x_max
                            and abs(st.y + t[2] - p.surface_y_at(st.x + t[1])) <= 32]
                    if len(near) == 1:
                        locked_track = near[0]
                        old_tid, visit.locked_tid = visit.locked_tid, locked_track[0]
                        if old_tid in visit.hits:
                            visit.hits[visit.locked_tid] = visit.hits.pop(old_tid)
                        if old_tid in visit.hit_t:
                            visit.hit_t[visit.locked_tid] = visit.hit_t.pop(old_tid)
                        if old_tid in visit.held_seconds:
                            visit.held_seconds[visit.locked_tid] = visit.held_seconds.pop(old_tid)
                        self.log(f"    单打续锁 #{old_tid} → #{visit.locked_tid}：原位置附近只有一个同层目标")
                if locked_track is not None:
                    visit.locked_world = (st.x + locked_track[1], st.y + locked_track[2])
            act = control85.preview(self,[locked_track[1:]]) if locked_track is not None else None
            if clear:
                visit.locked_tid = locked_approach_since = target_wait_since = None
            missing80=act is None and visit.locked_tid is not None and locked_track is None and on_patrol_platform
            phase80=station80.combat_phase(visit,
                trusted=trusted and not travel_clear and not priority60 and stamp is not None and 0<=time.monotonic()-stamp<=.2,
                missing=missing80,stamp=stamp,ready=bool(missing80 and tracks and self._patrol_attack_ready(available(),tracks)))
            alternative44 = None
            if (act is None and locked_track is not None and single_skill is not None and len(tracks)>1
                    and trusted and on_patrol_platform and not travel_clear and not timed and not priority60
                    and not getattr(danger60,"focus",None) and not getattr(self,"_flower_keep_fighting",False)
                    and stamp is not None and 0 <= time.monotonic()-stamp < .20
                    and not self._patrol_attack_ready([single_skill],[locked_track]) and single_skill in available()):
                alternative44 = next((t[0] for t in tracks if t[0]!=visit.locked_tid
                                      and self._patrol_attack_ready([single_skill],[t])),None)
            if replacement44.confirm(pid,visit.locked_tid,alternative44,stamp):
                phase80="handoff"
                locked_track=None
            if phase80=="handoff":
                self._release_patrol_attack()
                visit.locked_tid=visit.locked_world=locked_approach_since=target_wait_since=None
            elif missing80:
                if target_wait_since is None:
                    target_wait_since = time.monotonic()
                    self.log(f"    单打等追踪恢复 #{visit.locked_tid}")
                if time.monotonic() - target_wait_since < max(0.55, PATROL_TRACK_GRACE_SECS):
                    self._patrol_pause_log("原目标暂失", st, pid)
                    if (tracks or travel_clear or not flow85.bridge(
                            self,st,pid,visit.locked_tid,trusted,time.monotonic()) or STOP_EVENT.wait(0)):
                        self._release_patrol_attack()
                    self._set_patrol_action(f"单打 #{visit.locked_tid} · 等追踪恢复", "暂未识别到原目标，松开攻击键")
                    time.sleep(0.03)
                    continue
            if act is None and locked_track is not None and on_patrol_platform:
                _, dx, dy = locked_track
                rx, _, up, down, _ = skill_box(single_skill)
                margin = PATROL_RANGE_GRACE_PX
                if abs(dx) <= rx + margin and in_skill_y(dy, up + margin, down + margin):
                    if target_wait_since is None:
                        target_wait_since = time.monotonic()
                        self.log(f"    单打等回射程 #{visit.locked_tid}（dx={dx:.0f}, dy={dy:.0f}）")
                    if time.monotonic() - target_wait_since < PATROL_RANGE_GRACE_SECS:
                        self._release_patrol_attack()
                        self._set_patrol_action(f"单打 #{visit.locked_tid} · 等回射程", "目标轻微出界，松开攻击键")
                        time.sleep(0.03)
                        continue
                if safe is not None and p is not None and abs(dx) > rx and PATROL_APPROACH:
                    mx, my = st.x + dx, st.y + dy
                    if p.x_min <= mx <= p.x_max and abs(my - p.surface_y_at(mx)) <= 32:
                        now_mono = time.monotonic()
                        if locked_approach_since is None:
                            locked_approach_since = now_mono
                        stand = min(max(mx - (rx * 0.65 if dx > 0 else -rx * 0.65), safe[0]), safe[1])
                        if (now_mono - locked_approach_since < min(2.0, PATROL_CHASE_TIMEOUT)
                                and (stand - st.x) * dx > 0 and abs(stand - st.x) > 16
                                and abs(mx - stand) < rx):
                            self._release_patrol_attack()
                            self._set_patrol_action(f"单打 #{visit.locked_tid} · 继续追击", "沿当前平台走回技能范围")
                            self.motion.walk_to_x(stand, tol=16, stay_on=pid, timeout=0.45,
                                                  patrol_should_yield=interrupt_walk if not timed and not travel_clear
                                                  and not priority60 and not getattr(danger60,"focus",None) else lambda walking: False)
                            continue
            if act is not None and single_skill is not None:
                locked_approach_since = None
                if target_wait_since is not None:
                    self.log(f"    单打恢复 #{visit.locked_tid}：目标重新进入攻击判定")
                held = getattr(self, "_patrol_hold", None)
                if held and self._patrol_hold_targets(single_skill, held[1], [locked_track]):
                    act = (act[0], held[1], act[2])
            else:
                if visit.locked_tid is not None:
                    reason = ("追踪列表已无此目标" if locked_track is None else
                              f"离开攻击范围（dx={locked_track[1]:.0f}, dy={locked_track[2]:.0f}）")
                    self.log(f"    单打解除 #{visit.locked_tid}：{reason}")
                visit.locked_tid = locked_approach_since = None
                before_pick = self.skill_last.copy() if getattr(self, "_patrol_hold", None) else None
                if (MODE == "platform" and trusted and sweep_ends and PATROL_APPROACH
                        and not travel_clear and not priority60 and not getattr(danger60,"focus",None)
                        and not getattr(self,"_patrol_hold",None) and not ranged and len(tracks)>=3
                        and len(SKILLS)==1 and SKILLS[0].get("type")=="aoe" and available()
                        and time.monotonic()-last_step70 > 2 and not self.flower_due()):
                    group70 = next(groups_at(st,tracks,SKILLS))
                    move70 = tactics70.step(st.x,sweep_ends,group70,physics()["walk"])
                    if move70:
                        goal70,count70 = move70
                        front70,rear70,face70,_,xs70=group70
                        before70=tactics70.coverage(st.x,xs70,front70,rear70 if face70 else front70,face70)
                        last_step70 = time.monotonic()
                        def stop70(pos):
                            if (not pos.ok or pos.on_ladder or pos.pid!=pid or not getattr(pos,"scroll_trusted",True)
                                    or self.flower_due() or time.monotonic()-last_step70 >= .24):
                                return True
                            seen = self._same_platform_tracks(pos,self.motion.scan_tracks(pos) or [])
                            fresh = getattr(self.motion,"mob_result_captured_at",None)
                            if not seen or fresh is None or not 0<=time.monotonic()-fresh<=.35:
                                return True
                            if getattr(self.motion,"_sthread",None) is not None and fresh!=combat64.confirmed_frame(self.motion):
                                return True
                            front,rear,face,_,xs = next(groups_at(pos,seen,SKILLS))
                            depth=rear if face else front
                            return (tactics70.coverage(pos.x,xs,front,depth,face)>=count70 or
                                    tactics70.coverage(goal70,xs,front,depth,face)<before70+2)
                        self.log(f"群攻微调 P{pid} {st.x:.0f}→{goal70:.0f} 预计{before70}→{count70}只")
                        self.motion.walk_to_x(goal70,tol=6,stay_on=pid,timeout=.24,patrol_should_yield=stop70)
                        continue
                act = control85.preview(self,mobs)
            target_wait_since = None
            held = getattr(self, "_patrol_hold", None)
            held_skill = hold_skills.get(held[0]) if held and held[0] in self.kb.down else None
            if on_patrol_platform and held_skill is not None:
                act, pending_hold_side = self._stabilize_patrol_hold_side(
                    act, held, held_skill, tracks, pending_hold_side, time.monotonic())
            else:
                pending_hold_side = None
            if on_patrol_platform and held_skill is not None and held_skill.get("type") == "aoe":
                previous_targets = self._patrol_hold_targets(held_skill, held[1], tracks)
                if previous_targets:
                    if len(previous_targets) >= max(1, int(held_skill.get("min") or 1)):
                        combat64.note_aoe_target(visit, MODE, stamp, trusted, time.monotonic())
                bridge60 = False
                if MODE=="platform" and confirmed and getattr(st,"scroll_trusted",True):
                    token60=(pid,held,getattr(self,"_patrol_hold_started_at",None))
                    minimum60=max(1,int(held_skill.get("min") or 1))
                    if act is None and tracks and len(previous_targets)<minimum60:
                        rx60=skill_box(held_skill)[0]-SKILL_MOB_MARGIN
                        nearby60=self._patrol_hold_targets(dict(held_skill,rx=rx60+12),held[1],tracks)
                        bridge60=motion60.boundary_hold(memory60,token60,time.monotonic(),tracks,nearby60,minimum60)
                    if not bridge60:
                        bridge60=memory60.bridge(token60,stamp,previous_targets,minimum60,time.monotonic(),not tracks)
                now_mono=time.monotonic()
                opposite85=(len(self._patrol_hold_targets(held_skill,act[1],tracks))
                            if act and act[1]!=held[1] else 0)
                decision85=control85.decide_hold(
                    act,held,held_skill,len(previous_targets),opposite85,
                    now_mono-getattr(self,"_patrol_hold_started_at",0.),
                    now_mono-visit.aoe_last_target_at,bridge60,
                    trusted and frame85.current(self.motion,now_mono) and 0<=now_mono-stamp<=.20)
                if decision85.kind=="hold":
                    if before_pick is not None:self.skill_last=before_pick
                    control85.phase(self,"攻击衔接",decision85.reason)
                    if STOP_EVENT.wait(.03):break
                    continue
                act=decision85.action
                if act is None:
                    self._patrol_pause_log("群攻范围内未确认目标", st, pid)
                    log_throttled("patrol_aoe_release", "    群攻松键：攻击范围内未持续确认目标", every=1.0)
            if act and act[0] in hold_skills and not on_patrol_platform:
                act = None
            ids80=set()
            if (spear is not None and act and trusted and act[0]==SKILLS[0]["key"]
                    and stamp is not None and 0<=time.monotonic()-stamp<=.2):
                ids80={tr[0] for tr in self._patrol_hold_targets(SKILLS[0],act[1],tracks)}
            if spear is not None and not ids80:spear.reset()
            if act and not ranged and PATROL_STYLE not in ("sweep", "full") and x is not None and st.platform is not None:
                ax = self.shifted(x, pid, key=f"st{pid}")          # 打很久也要定时换站位
                outside80=self._off_anchor(st.x,ax)
                if spear is not None and not outside80:spear.reset()
                keep80=(outside80 and spear is not None and spear.decide(
                        stamp,time.monotonic(),st.x,safe,ax,ids80,
                        held_skill is not None and held==act[:2],anchor80,
                        bool(anchor80 and ids80 and self.flower_due())))
                if outside80 and not keep80:
                    if spear is not None:spear.reset()
                    self._release_patrol_attack()
                    control85.phase(self,"回位")
                    self.motion.walk_to_x(ax, tol=16, stay_on=pid, timeout=3)
                    self._anchor_t = time.monotonic()
                    continue
            if act:
                if spear is not None and ids80:
                    spear.add(stamp,act[1],len(ids80))
                    spear.targets=ids80
                control85.phase(self,"攻击尝试")
                if _station_cast(self, visit, act, now, pid, st, tracks, locked_track, single_skill, hold_skills,
                                 ranged, stamp, trusted, danger60, all_seen60, feedback64, monitor_patrol_cast_wait):
                    break
                continue
            if visit.locked_tid is not None:
                self.log(f"    单打解除 #{visit.locked_tid}：角色定位或站台状态暂不允许攻击")
                visit.locked_tid = None
            self._release_patrol_attack()
            if single_skill is not None and on_patrol_platform and sweep_ends is None:
                self._set_patrol_action("单打 · 寻找目标", "附近无可攻击目标")
            if MODE == "platform" and tracks:
                from 地图与寻路.移动边界 import block85
                self._gaps.note(block85(SKILLS,available(),tracks,self._patrol_hold_targets)
                                if SKILLS else "未配置攻击键")
            if travel_clear and not tracks and clear:
                break
            if full and sweep_ends is not None and on_patrol_platform and not tracks:
                # 刚到站或刚清完时，先给三次识别留出时间，省掉马上踩方向键的折返。
                ordered_empty=(next85 is not None and next85!=pid and clear and trusted
                               and not getattr(danger60,"focus",None) and not self.flower_due() and stamp is not None and 0<=time.monotonic()-stamp<=.35)
                settle85=.24 if ((smart is not None or ordered_empty) and clear and trusted and not priority60
                                   and not getattr(self,'_patrol_hold',None)) else .42
                if p1_review85 and clear and trusted and stamp is not None:
                    clock85=time.monotonic()
                    scouted=decisions85.fresh_halves85(regions85,sweep_ends,clock85)
                    settle85=decisions85.scout_delay85(settle85,clock85-stamp,scouted,
                        priority60 or visit.locked_tid is not None or getattr(self,"_patrol_hold",None)
                        or getattr(danger60,"focus",None) or getattr(self,"_flower_keep_fighting",False))
                elif (ordered_empty and not timed and not travel_clear and sweep_ends and on_patrol_platform
                      and not priority60 and visit.locked_tid is None and not getattr(self,'_patrol_hold',None)
                      and not getattr(self,"_flower_keep_fighting",False)):
                    clock44=time.monotonic()
                    halves44=decisions85.fresh_halves85(regions85,sweep_ends,clock44)
                    settle85=decisions85.review_delay44(settle85,clock44-stamp,halves44,False)
                if empty_since is not None and tick85 - empty_since < settle85:
                    time.sleep(0.03)
                    continue
                if not clear:
                    time.sleep(.03)
                    continue
                from 战斗与巡逻.站位补扫 import review_ends
                require_view=adaptive25 or smart is not None or (not timed and not travel_clear)
                if p1_review85:
                    if not trusted or stamp is None or not 0<=time.monotonic()-stamp<.35:
                        time.sleep(.03)
                        continue
                    scout_count85+=1
                    if len(scouted)==2:
                        # 由上游双帧离站守卫处理，不绕过确认。
                        time.sleep(.025)
                        continue
                    if not any(scans.ready(pid,end,time.monotonic()) for end in sweep_ends if end not in scouted):
                        from 数据与分析.证据复盘 import record as _record_cool85
                        self._release_patrol_attack()
                        _record_cool85(getattr(self,'journal',None),'补扫冷却交回',station=pid,reason='未确认清场')
                        break
                if review_ends(self,st,p,pid,sweep_ends,scouted,scans,require_view,
                               trusted,timed,try_blink,time,log_throttled):
                    break
                continue
            if sweep_ends is not None and st.ok and st.pid == pid:
                if (rest_empty_sweep and p is not None and on_patrol_platform
                        and getattr(st, "scroll_trusted", True) and confirmed and clear and not tracks
                        and self.motion.route_station_empty(p)):
                    control85.phase(self,"等待刷新")
                    self._gaps.note("本台完整可见且无怪")
                    log_throttled("patrol_sweep_rest", f"    P{pid} 连续确认台面可见且无怪，停步看下一帧", every=3.0)
                    if STOP_EVENT.wait(.05):
                        break
                    continue
                control85.phase(self,"巡查")
                if _station_sweep(self, visit, pid, st, now, tracks, sweep_ends, available, groups_at,
                                  priority60, travel_clear, safe, single_skill, try_blink, tele, full, timed):
                    break
                continue
            # 范围外、但在同一层的怪：走过去补（不超出安全线），哪边近/多先打哪边
            # 单平台近战已按怪脚底和平台表面筛选；其他模式仍沿用相对高度。
            near=station80.nearest_group(tracks,hold_skills,CHASE_Y,visit.no_chase,now,
                    PATROL_APPROACH and safe and st.platform is not None,
                    getattr(self.motion,"travel_dir",None),reach,PATROL_STYLE)
            if (anchor80 and near is not None and trusted and not priority60 and not ranged
                    and not getattr(danger60,"focus",None) and stamp is not None and 0<=time.monotonic()-stamp<=.2):
                candidates80=[tr for tr in tracks if visit.no_chase.get(tr[0],0)<=now
                              and in_skill_y(tr[2],SKILLS[0].get("up",45),SKILLS[0].get("down",25))]
                if len(candidates80)>1 and all(abs(tr[1])>120 for tr in candidates80):
                    side80=spear80.near_side([tr[1] for tr in candidates80],1 if near[1]>0 else -1)
                    near=min((tr for tr in candidates80 if tr[1]*side80>0),key=lambda tr:abs(tr[1]),default=near)
            if near is not None:
                control85.phase(self,"追击")
                if _station_chase(self, visit, pid, st, now, near, reach, safe, adaptive25, ranged, try_blink, interrupt_walk):
                    continue
            else:
                visit.chase = None
                visit.progress80.reset()
            # 折返扫荡（近战/短手）：没怪时走到安全线的另一头看看
            if edges and st.platform is not None:
                # 12/02：一小段一小段走（每段约 0.6 秒），每走一段就重新看怪：
                # 另一边刷新了怪会马上回头去打，不会『怪明明在左边还一路走到右边』
                ex = edges[0]
                if abs(st.x - ex) <= 24:
                    edges.pop(0)
                else:
                    self.motion.walk_to_x(ex, tol=20, stay_on=pid, timeout=0.6)
                visit.last_seen = time.time()
                visit.last_seen_mono85 = time.monotonic()
                continue
            # 没事做：回站位（中心锚点）
            if PATROL_STYLE not in ("sweep", "full") and st.platform is not None and x is not None:
                ax = self.shifted(x, pid, key=f"st{pid}")
                if self._off_anchor(st.x, ax):
                    if try_blink(ax):
                        continue
                    self.motion.walk_to_x(ax, tol=16, stay_on=pid, timeout=3,
                                          patrol_should_yield=interrupt_walk if ranged else None)
                    self._anchor_t = time.monotonic()
            if not timed and tick85 - visit.last_seen_mono85 >= PATROL_IDLE_LEAVE and tick85 - t0 >= stay_min:
                break
            time.sleep(0.12)
        return visit.casts

    def _off_anchor(self, x, ax):
        """离站位太远要走回去吗？刚走到的 ANCHOR_LOCK 秒内，差不到 2 倍容差就不动（小地图一格 16px 会跳）。"""
        tol = max(24, HOME_TOLERANCE)
        if time.monotonic() - getattr(self, "_anchor_t", -math.inf) < ANCHOR_LOCK:
            tol *= 2
        return abs(x - ax) > tol

    def base_pid(self):
        """定点挂机＝定点平台；平台巡逻＝巡逻平台。"""
        if fixed_like():
            return HOME_PLATFORM if self.home_plat is not None else None
        if MODE == "platform":
            return PLAT_PLATFORM if self.plat_plat is not None else None
        return None

    def plat_bounds(self):
        """平台巡逻的范围（世界 x）：设定的左右界，限制在平台安全线内。"""
        p = self.plat_plat
        m = WALK_SAFE_MARGIN if p.x_max - p.x_min > WALK_SAFE_MARGIN * 3 else 0
        lo, hi = p.x_min + m, p.x_max - m
        a = lo if PLAT_X_MIN is None else max(lo, min(hi, int(PLAT_X_MIN)))
        b = hi if PLAT_X_MAX is None else max(lo, min(hi, int(PLAT_X_MAX)))
        if b - a < 20:                                   # 设反了或太窄：用整个平台
            a, b = lo, hi
        return a, b

    def _full_patrol_clear_travel(self, st, takeoff_x):
        """跨平台途中，只清当前平台上靠近角色或起跳点的怪。"""
        if platform63.transit(getattr(self,'md',None),getattr(st,'pid',None)):return 0
        if not st.ok or st.on_ladder or st.platform is None:
            return 0
        tracks = self._same_platform_tracks(st, self.motion.scan_tracks(st) or [])
        reach = max(64, FIGHT_RANGE)
        if not self._patrol_travel_blockers(st.x, takeoff_x, tracks, reach):
            return 0
        self.motion.kb.release_all()
        self.motion._chained = None
        self.log(f"    全图巡逻：经过 P{st.pid} 遇到挡路怪，先打再走")
        self.fight_station(st.pid, st.x, dwell=0, stay_max=4.0, travel_clear=True)
        return True  # 即使未出招，走位也可能改变起跳点

    def _full_patrol_join_index(self, route, st):
        """循环从当前站接入，否则选一站可安全到达且耗时短的站。"""
        if st.pid in route and not st.on_ladder:
            return route.index(st.pid)
        if st.on_ladder and st.ladder is not None:
            start = ("L", st.ladder.id)
        elif st.platform is not None:
            start = ("P", st.pid)
        else:
            return 0
        graph = self.motion.graph(self.md)
        walk_speed = max(1.0, physics()["walk"])
        best = None
        # 只在同一次接入中去重。第一次出现的索引在同价时优先。
        checked=set()
        for index, pid in enumerate(route):
            if pid in checked:
                continue
            checked.add(pid)
            path = graph.path(start, pid, st.x, prefer_safe_transfers=True)
            if path is None:
                continue
            cost = sum(edge.cost + graph.risk.get(str(edge), 0.0) for edge in path)
            if path and start[0] == "P" and path[0].x is not None:
                cost += abs(path[0].x - st.x) / walk_speed
            candidate = (cost, index)
            if best is None or candidate < best:
                best = candidate
        return best[1] if best is not None else 0

    def full_patrol_cycle(self):
        """按地图出生点跨平台巡视，每层使用平台巡逻的安全扫怪范围。"""
        import 地图与寻路.平台分析 as platform63
        st = self.motion.read()
        if not st.ok or (st.platform is None and not st.on_ladder):
            reason = "小地图未定位" if not st.ok else "等待确认落台"
            log_throttled("full_patrol_wait_position", f"全图巡逻：{reason}，暂不走位", every=8.0)
            time.sleep(0.08)
            return
        from 战斗与巡逻.控制入口 import essentials
        if essentials(self,st,AMMO_ENABLED):return
        from 战斗与巡逻.控制入口 import flower_task
        if flower_task(self):return
        import 战斗与巡逻.巡逻决策 as decisions85
        route = getattr(self, "_full_patrol_route", None)
        if not route:
            configured = FULL_PATROL_ROUTES.get(str(self.md.id), [])
            if configured:
                valid = {p.id for p in self.md.platforms}
                route = [pid for pid in configured if pid in valid]
                if len(route) != len(configured):
                    self.log("全图巡逻：手动路线含无效平台，请检查路线")
                    time.sleep(0.5)
                    return
            else:
                stations = self.motion.graph(self.md).auto_patrol(start_pid=st.pid)
                route = list(dict.fromkeys(it["p"] for it in stations if it["p"] not in getattr(self.md,"avoid50",())))
            times = (full_stop_times(FULL_PATROL_DWELLS, str(self.md.id), route)
                     if configured else [None] * len(route))
            route,times=platform63.stops(self.md,route,times)
            if not route:
                log_throttled("full_patrol_empty", "全图巡逻：地图没有可用的巡逻平台", every=10.0)
                time.sleep(0.2)
                return
            # 原首尾同站仅表示闭环；手动设置末站时间时保留这个独立站点。
            if len(route) > 1 and route[0] == route[-1] and times[-1] is None:
                route = route[:-1]
                times = times[:-1]
            join = self._full_patrol_join_index(route, st)
            self._layer_members={}
            if configured and self.md.mobs and all(times) and len(set(route))==len(route):
                from 战斗与巡逻.巡逻分层 import patrol_groups
                blocks,self._layer_members=patrol_groups(self.md,route,times)
                # 从本层当前站接入，先走完同层，再换层。
                for block in blocks:
                    if join in block:
                        k=block.index(join)
                        order=block[k:]+block[:k]
                        route[block[0]:block[-1]+1]=[route[i] for i in order]
                        times[block[0]:block[-1]+1]=[times[i] for i in order]
                        join=block[0]
                        break
            route = route[join:] + route[:join]
            self._full_patrol_times = times[join:] + times[:join]
            self._full_patrol_route = route
            self._retry_station85=None
            self._full_patrol_index = 0
            self.log(f"全图巡逻从 P{route[0]} 接入：" + " → ".join(f"P{pid}" for pid in route))
        index = self._full_patrol_index
        pid = route[index]
        platform = next(p for p in self.md.platforms if p.id == pid)
        self.log(f"全图巡逻 {index + 1}/{len(route)}：P{pid}")
        reached = st.pid == pid and not st.on_ladder
        if not reached:
            if getattr(self,"flower",None) is not None:
                self._flower_keep_fighting=False
                if self._flower_before_transfer(st,platform):
                    if not self._flower_keep_fighting:
                        self.go_flower()
                    return
            epoch85=getattr(self.motion,"_capture_epoch85",0)
            self.motion.no_fight = True
            self.motion._patrolling60=True
            self.motion.full_patrol_clear_travel = (None if globals().get("DENSITY_ORDER",False) else self._full_patrol_clear_travel)
            try:
                reached = self._recover_platform(pid) if st.pid not in route else self.motion.go_to_platform(self.md, pid)
            finally:
                self.motion._patrolling60=False
                self.motion.full_patrol_clear_travel = None
                self.motion.no_fight = False
            if not reached:
                if STOP_EVENT.is_set():return
                latest85=self.motion.read()
                from 战斗与巡逻.控制入口 import interrupted85
                if interrupted85(self.motion):return
                status85,new85,self._retry_station85=decisions85.reconcile(
                    route,index,latest85,vars(self).get("_retry_station85"),time.monotonic(),
                    interrupted=getattr(self.motion,"_capture_epoch85",0)!=epoch85)
                if status85=="arrived":
                    self.log(f"到站复核 P{pid} 已落地，保留本站")
                    if getattr(self,"journal",None):self.journal.event("恢复到站",target85=pid)
                    # Re-enter via the regular preflight (including supplies and focus).
                    return
                if status85=="sync":
                    self._full_patrol_index=new85
                    if getattr(self,"journal",None):self.journal.event("落点同步",target85=route[new85])
                    self.log(f"到站复核 实际位于 P{route[new85]}，按实测平台接入")
                    return
                if status85=="wait":
                    if getattr(self.motion,"_capture_epoch85",0)!=epoch85:
                        self.log(f"到站复核 P{pid} 采集中断，不计失败，保留目标")
                    else:
                        self.log(f"到站复核 P{pid} 尚未落稳或首次未到达，保留目标")
                    time.sleep(.12)
                    return
        self._retry_station85=None
        if reached:
            self._platform_sweep = None
            width = platform.x_max - platform.x_min
            budget = min(float(PATROL_STAY_MAX), max(6.0, 5.0 + width / max(1.0, physics()["walk"])))
            seconds = self._full_patrol_times[index]
            if getattr(self,"_flower_resume",None) is not None:
                seconds=self._flower_resume
                self._flower_resume=None
            self._flower_interrupt=False
            if globals().get("DENSITY_ORDER",False):
                self._density_next=route[(index+1)%len(route)]
                self.log(f"按怪量顺序刷 P{pid} → P{self._density_next}，忽略站点时间")
                try:
                    inspect25=max(7.,4.+2*width/max(1.,physics()["walk"]))
                    casts=self.fight_station(pid,platform.center_x,dwell=0,stay_max=inspect25,station_seconds=inspect25)
                finally:
                    self._density_next=None
            elif seconds is None:
                from 地图与寻路.路线收益 import valid_plan
                key85=str(self.md.id)
                entry85=FULL_PATROL_DWELLS.get(key85) if isinstance(FULL_PATROL_DWELLS,dict) else None
                original85=FULL_PATROL_ROUTES.get(key85,[])
                hints85=valid_plan(entry85,original85)
                self._guide85=None
                if hints85 and pid in original85 and len(route)==len(original85):
                    j85=original85.index(pid)
                    if list(route[index:])+list(route[:index])==original85[j85:]+original85[:j85]:
                        self._guide85=(pid,dict(hints85[str(pid)]))
                self._ordered_next85=route[(index+1)%len(route)] if len(route)>1 else None
                try:
                    casts = self.fight_station(pid, platform.center_x, dwell=0, stay_max=budget)
                finally:
                    self._ordered_next85=None
                    self._guide85=None
            else:
                self.log(f"全图巡逻：P{pid} 到站计时 {seconds:g} 秒")
                self._active_layer=getattr(self,"_layer_members",{}).get(pid,())
                try:
                    remaining=seconds
                    current=platform
                    casts=0
                    while remaining>0:
                        self._layer_handoff=None
                        begin=time.monotonic()
                        casts+=self.fight_station(current.id,current.center_x,dwell=0,
                                                  stay_max=remaining,station_seconds=remaining)
                        if self._layer_handoff is None or self._flower_interrupt or getattr(self,"_ammo_interrupted",False):
                            break
                        remaining-=max(.01,time.monotonic()-begin)
                        if remaining<=0: break
                        current=self._layer_handoff
                        log_throttled("layer_continue",f"同层 P{current.id} 续打，本站剩余 {remaining:.1f} 秒",every=1)
                        time.sleep(.03)
                        remaining-=.03
                finally:
                    self._active_layer=()
                    self._layer_handoff=None
            if getattr(self,"_ammo_interrupted",False):
                self._ammo_interrupted=False
                self._flower_resume=self._ammo_remaining
                self.log(f"会员补给后保留 P{pid} 站点")
                return
            if self._flower_interrupt:
                self._flower_resume = self._flower_remaining
                self.log(f"接花后续打 P{pid}")
                self.go_flower()
                return
            self.log(f"全图巡逻：P{pid} 本站攻击计数 {casts}（长按按时间估算，非命中次数）")
        else:
            self.log(f"全图巡逻：P{pid} 暂未到达，本轮跳过")
        self._full_patrol_index = (index + 1) % len(route)
        if self._full_patrol_index == 0:
            self.stats["rounds"] += 1

    def platform_cycle(self):
        """平台巡逻：站定打或沿平台扫怪，掉落由宠物拾取。"""
        return control85.dispatch(self,_task_api85,"platform")

    def _single85(self):
        pid = PLAT_PLATFORM
        st = self.motion.read()
        if not st.ok:
            self._patrol_pause_log("小地图未定位", st, pid)
            time.sleep(0.05)
            return
        from 战斗与巡逻.控制入口 import essentials
        if essentials(self,st,AMMO_ENABLED):return
        if st.on_ladder or (st.platform is not None and st.pid != pid):
            source = f"L{st.ladder.id} 梯绳" if st.on_ladder and st.ladder is not None else f"P{st.pid}"
            self._patrol_pause_log(f"挂绳 {source}" if st.on_ladder else f"已到 P{st.pid}", st, pid)
            self.log(f"↩ 在 {source}，寻路回巡逻平台 P{pid}")
            self.stats["recover"] += 1
            self.motion.no_fight = bool(RETURN_NO_FIGHT)
            try:
                self._recover_platform(pid)
            finally:
                self.motion.no_fight = False
            return
        if st.platform is None:
            self._patrol_pause_log("等待落地", st, pid)
            log_throttled("platform_wait_land", f"平台巡逻：等待落地（x={st.x}, y={st.y}）", every=5.0)
            time.sleep(0.1)
            return
        from 战斗与巡逻.控制入口 import flower_task
        if flower_task(self):return
        a, b = self.plat_bounds()
        ax = (a + b) // 2 if PLAT_X is None else max(a, min(b, int(PLAT_X)))
        stay_max = float("inf") if PATROL_STYLE in ("sweep", "full") else PLAT_ROUND
        self.fight_station(pid, ax, dwell=0, bounds=(a, b), stay_max=stay_max)
        self.stats["rounds"] += 1

    def _log_drift(self, dx, target):
        """『偏离 → 走回』很常发生：30 秒内第一次照常印，之后只计数，时间到再合并印一行。"""
        now = time.time()
        t0, n = getattr(self, "_drift", (0.0, 0))
        if now - t0 > 120:                    # B 日志瘦身：30→120 秒合并一次
            if n > 1:
                self.log(f"↔ 前 2 分钟又微调站位 {n - 1} 次（被怪撞开/放技能位移，都已走回）")
            self.log(f"↔ 偏离 {dx:+d}px，走回 x={target}")
            self._drift = (now, 1)
        else:
            self._drift = (t0, n + 1)

    def _recover_platform(self,target):
        from 配置与维护.诊断与恢复 import recovery_steps
        st=getattr(self.per,"last_state",None)
        rules = getattr(self.md, "atlas85", None)
        if rules and st and st.ok:
            import 地图与寻路.地图导航规则 as atlas85
            start = atlas85.capture(st)
            if any(k.startswith("回正") and v and v[0][0]==start and v[-1][1]==f"P{target}"
                   for k,v in rules["routes"].items()):
                self.md.recover85 = True
                try:
                    return self.motion.go_to_platform(self.md,target)
                finally:
                    self.md.recover85 = False
        if RECOVERY_PATH and st and st.ok and not st.on_ladder and st.platform is not None:
            steps=recovery_steps(RECOVERY_PATH,self.md,st.pid,target)
            if steps:
                self.log("独立回正 "+" → ".join(f"P{x}" for x in [st.pid,*steps]))
                for pid in steps[:-1]:
                    if not self.motion.go_to_platform(self.md,pid):
                        self.log(f"回正 P{pid} 未到达，改用原导航")
                        break
        return self.motion.go_to_platform(self.md,target)

    def _go_home(self, *, count_landing=False):
        """回定点平台；RETURN_NO_FIGHT 时一路不放技能（被撞下去时最要紧的是赶快回去）。
        RETURN_PICKUP：回程顺路捡同一层、离得不远的掉落物（不检查附近有没有怪；整趟最多 RETURN_PICKUP_SECS 秒）。"""
        self.motion.no_fight = bool(RETURN_NO_FIGHT)
        budget = [float(RETURN_PICKUP_SECS)]
        home = next((p for p in self.md.platforms if p.id == HOME_PLATFORM), None) if count_landing else None

        def hook(st):
            nonlocal home
            if home is not None and not st.on_ladder and st.platform.y > home.y:
                self.stats["recover"] += 1
                self.log(f"↩ 回程确认掉到 P{st.pid}，计入回平台次数")
                home = None
            if not RETURN_PICKUP or budget[0] <= 0 or not LOOT_ON_DROP:
                return False
            t0 = time.time()
            nf = self.motion.no_fight
            try:
                did = self.check_drops(only_pid=st.pid, near_x=st.x, max_dx=RETURN_PICKUP_DX, go_back=False)
            finally:
                self.motion.no_fight = nf
            if did:
                budget[0] -= time.time() - t0
                self.log(f"    ↪ 回程顺路捡完，继续回 P{HOME_PLATFORM}")
            return did

        if RETURN_PICKUP or home is not None:
            self.motion.route_hook = hook
            self.motion.relax_mob = bool(RETURN_PICKUP)
        try:
            return self._recover_platform(HOME_PLATFORM)
        finally:
            self.motion.no_fight = False
            self.motion.route_hook = None
            self.motion.relax_mob = False

    def _grab_tick(self, st):
        """抢怪模式一轮：观察刷新、到时间就放。回传 True＝这一轮已经处理（不要再放平常技能）。"""
        from 战斗与巡逻.抢怪模式 import GrabTimer
        now = time.time()
        md = self.md
        g = getattr(self, "_grab", None)
        cfg = {"rx": float(GRAB_RX), "up": float(GRAB_UP), "down": float(GRAB_DOWN), "lead": float(GRAB_LEAD),
               "min": int(GRAB_MIN), "cd": float(GRAB_CD), "anim": float(GRAB_ANIM), "cap": int(GRAB_CAP or 99)}
        if g is None or getattr(self, "_grab_map", None) != md.id:
            spawns = [(m["x"], m["y"]) for m in (md.mobs or []) if "x" in m and "y" in m]
            g = self._grab = GrabTimer(spawns, cfg)
            self._grab_map = md.id
            self._grab_seen = set()
            self._grab_last = 0.0
            pl = st.platform
            fy = pl.surface_y_at(st.x) if pl is not None else st.y
            n = sum(1 for sx, sy in spawns if abs(sx - st.x) <= cfg["rx"] and -cfg["up"] <= sy - fy <= cfg["down"])
            self.log(f"⚔ 抢怪模式：开（站在 P{st.pid} x={st.x}，龙咆哮范围内有 {n} 个出生点；先数几波对时，对上前照平常打）")
            if n < int(GRAB_MIN):
                self.log(f"⚔ 范围内出生点只有 {n} 个（少于『最少几只』{int(GRAB_MIN)}），这个站位抢不到；可以换到出生点多的位置")
        g.cfg = cfg
        self.motion.scan_tracks()
        now = time.time()  # 同步扫描在本轮产生的轨迹不能被负年龄过滤
        tr = self.motion.tracker.fresh(now) if getattr(self.motion, "tracker", None) else []
        seen = self._grab_seen
        new = [t.feet for t in tr if t.tid not in seen]
        seen.update(t.tid for t in tr)
        if len(seen) > 5000:
            seen.intersection_update(t.tid for t in tr)
        pl = st.platform
        fy = pl.surface_y_at(st.x) if pl is not None else st.y
        wave=g.next_wave(now)
        if wave is not None and -.3 <= wave-now <= cfg["lead"]+.65:
            self.per.fast_until=time.monotonic()+max(.35,wave-now+.35)
        for m in g.observe(now, new, [t.feet for t in tr], (st.x, fy)):
            self.log(m)
        if g.last_msg:
            log_throttled("grab_skip", g.last_msg, every=20.0)
            g.last_msg = ""
        GRAB_STATUS.clear()
        GRAB_STATUS.update(g.status(now))
        key = grab_key()
        if (not key or not st.ok or st.on_ladder or st.platform is None or st.pid != HOME_PLATFORM
                or not getattr(st, "scroll_trusted", True) or not big_attack_health_ok(st,key)
                or (USE_HP_CHECK and st.hp < ATTACK_HP_MIN)):
            return False
        same_keys = [(i, sk) for i, sk in enumerate(SKILLS or []) if sk.get("key") == key]
        last_cast = max([self._grab_last] + [self.skill_last.get(i, 0.0) for i, _ in same_keys])
        if now >= getattr(self, "_next_cast", 0.0) and g.want_cast(now, last_cast):
            nw = g.next_wave(now)
            self.kb.release("left")
            self.kb.release("right")
            if not control85.execute(self,key,STOP_EVENT):return False
            self._grab_last = self.last_attack = now
            for i, _ in same_keys:
                self.skill_last[i] = now
            self._next_cast = now + float(GRAB_ANIM)
            self.log(f"⚔ 抢放：预计 {nw - now:.1f} 秒后刷新（范围内预计 {g.expected} 只）")
            time.sleep(0.03)
            return True
        ct = g.cast_time(now)
        if ct is not None and ct - last_cast >= cfg["cd"] and g.hold_normal(now):
            time.sleep(0.03)
            return True
        return False

    def _wall_side_for(self, st):
        if not WALL_WALK_ON or MODE != "fixed" or not st.ok or st.pid != HOME_PLATFORM or st.on_ladder:
            return None
        side = "left" if WALL_WALK_SIDE == "左" else "right"
        pl = st.platform
        if pl.x_max - pl.x_min >= 56 and self.motion.edge_is_wall(pl, side):
            return side
        if not getattr(self, "_wall_warned", False):
            self.log(f"靠墙走打未启用：P{pl.id} 所选侧没有已确认的墙，或平台太窄。继续普通定点。")
            self._wall_warned = True
        return None

    def _release_wall_walk(self):
        side = getattr(self.motion, "_wall_direction", None)
        if side:
            self.motion._wall_direction = None
            self.kb.release(side)

    def _wall_walk_step(self, st, side):
        """只在已确认有墙的定点平台长按；到时短走向内，再交回正常循环回墙。"""
        now = time.monotonic()
        pl = st.platform
        edge = pl.x_min if side == "left" else pl.x_max
        inward = 1 if side == "left" else -1
        at_wall = abs(st.x - edge) <= 18
        due = getattr(self, "_wall_due", None)
        if at_wall and due is None:
            self._wall_due = now + WALL_WALK_EVERY
            self.log(f"靠墙走打：P{pl.id} 靠{'左' if side == 'left' else '右'}墙，每 {WALL_WALK_EVERY} 秒位移一次")
        if at_wall and getattr(self, "_wall_returning", False):
            self._wall_returning = False
            self.log(f"靠墙走打：已回到 P{pl.id} 墙边 x={st.x}")
        cast_ready = time.time() >= getattr(self, "_next_cast", 0.0)
        cast_time = getattr(self.motion, "_cast_t", 0.0)
        if due is not None and now >= due and at_wall and cast_ready and time.time() - cast_time >= 0.15:
            self._release_wall_walk()
            start_x = st.x
            target = start_x + inward * min(WALL_WALK_DIST, (pl.x_max - pl.x_min) // 2)
            target = min(max(target, pl.x_min + 20), pl.x_max - 20)
            self.motion._pulse_walk(target, tol=8, pl=pl, timeout=2.5)
            after = self.motion.read()
            moved = after.ok and after.pid == pl.id and (after.x - start_x) * inward >= 12
            self._wall_due = time.monotonic() + (WALL_WALK_EVERY if moved else 5)
            self._wall_returning = moved
            if moved:
                self.log(f"靠墙走打：向内位移 {abs(after.x - start_x):.0f}px，准备回墙")
            else:
                self.log("靠墙走打：未确认完成位移，回墙后重试")
            return True
        self.motion._wall_direction = side
        if side not in self.kb.down:
            self.kb.press(side)
            self.motion.last_dir = side
        return False

    def fixed_position_limits(self, platform, target):
        limits = [max(HOME_TOLERANCE, HOME_TOL_WALL) if self.motion.edge_is_wall(platform, side)
                  else min(HOME_TOLERANCE, HOME_TOL_DROP) for side in ("left", "right")]
        return max(platform.x_min, target-limits[0]), min(platform.x_max, target+limits[1])

    def _fixed_zero_hold_skill(self, action, state):
        """Only configured zero-delay skills with a fresh same-platform target can hold."""
        if MODE != "fixed" or self.motion.no_fight or getattr(self.motion, "_sthread", None) is None:
            return None
        options = [sk for sk in SKILLS if sk.get("key") == action[0]
                   and sk.get("type") in ("aoe", "single") and patrol_can_hold(sk)
                   and not self._is_fixed_game_combo(sk)]
        if len(options) != 1 or not self._fixed_hold_safe(state):
            return None
        track = self.motion._async_mobs(state, detected_only=True)[1]
        same = self._same_platform_tracks(state, track)
        return options[0] if len(self._patrol_hold_targets(options[0], action[1], same)) >= max(1, int(options[0].get("min") or 1)) else None

    def _fixed_hold_safe(self, st):
        if (not st.ok or st.pid != HOME_PLATFORM or st.platform is None or st.on_ladder
                or not getattr(st, "scroll_trusted", True) or getattr(self.motion, "paused", False)
                or (USE_HP_CHECK and st.hp < ATTACK_HP_MIN) or not self.motion._game_focused()):
            return False
        bounds = getattr(self, "_combo_safe_bounds", None)
        return bool(bounds and bounds[0] <= st.x <= bounds[1])

    def _cast_fixed_skill(self, action, now, *, holding=False):
        key, side, wait = action
        if holding:
            generation=getattr(self.motion,'resumed_t',0.)
            if side:
                self.motion.face(side)
            if STOP_EVENT.is_set() or not self._fixed_hold_safe(self.motion.read()):
                return False
            last_input = time.monotonic()
            if not control85.execute(self,key,STOP_EVENT,hold=True,generation=generation):return False
            try:
                while key in self.kb.down and time.monotonic() - last_input < 0.78:
                    if STOP_EVENT.wait(0.04) or not self._fixed_hold_safe(self.motion.read()):
                        break
            finally:
                control85.end_hold(self.kb,key,STOP_EVENT,StopBot)
            # The chunk already elapsed. Returning early must not create extra cooldown.
            wait = .78
        else:
            if self.motion.attack(key, side) is False:return False
        control85.commit_skill(self,key,now)
        self.last_attack = now
        if MEASURED_LOCK and wait >= 1.2:
            wait = max(wait, float(MEASURED_LOCK) + 0.05)
        self._next_cast = now + wait
        return True

    def _is_fixed_game_combo(self, skill):
        if MODE != "fixed":
            return False
        if skill.get("name", "").strip() in ("组合技能", "游戏组合键"):
            return True
        # 兼容军3 P5 已保存的单项 C 组合配置。
        return (HOME_PLATFORM == 5 and str(MAP_JSON).replace(chr(92), "/").rsplit("/", 1)[-1] == "101030112.json"
                and len(SKILLS or []) == 1 and skill.get("name") == "枪连击"
                and skill.get("key", "").lower() == "c" and float(skill.get("cd") or 0) == 5.0)

    def _fixed_counter_blocker(self, st, target, inner_lo, inner_hi, *, before_walk=False):
        now = time.time()
        if (not st.ok or st.pid != HOME_PLATFORM or st.platform is None or st.on_ladder
                or not getattr(st, "scroll_trusted", True) or not inner_lo <= st.x <= inner_hi
                or self.motion.no_fight
                or (USE_HP_CHECK and st.hp < ATTACK_HP_MIN)
                or now < getattr(self, "_next_cast", 0.0)):
            return
        sign = 1 if target > st.x else -1
        tracks = self._same_platform_tracks(st, self.motion.scan_tracks(st) or [])
        reach = min(FIGHT_RANGE, 64) if before_walk else FIGHT_RANGE
        blockers = [(dx, dy) for _, dx, dy in tracks if -12 <= sign * dx <= reach
                    and abs(dy) <= FIGHT_Y_RANGE]
        action = control85.preview(self,blockers)
        if action is None:
            return
        reason = "回程前方有近怪" if before_walk else "定点归位受阻"
        log_throttled("fixed_return_blocker",
                      f"↔ {reason} x={st.x:.0f}，先反打再确认是否需要归位", every=1.0)
        if not self._cast_fixed_skill(action, now):return False
        self._fixed_counter_until = self._next_cast
        return True

    def _fixed_safe_position(self, st):
        platform = st.platform
        # 墙边也留出施法空间，短平台按宽度缩小缓冲。
        margin = min(max(16, CAST_EDGE_SAFE), (platform.x_max - platform.x_min) / 4)
        inner_lo = platform.x_min + margin
        inner_hi = platform.x_max - margin
        # 给归位的停车容差留空间，避免刚停就再次判出界。
        inset = min(16, (inner_hi - inner_lo) / 2)
        target = self.shifted(self.home_x, HOME_PLATFORM)
        target = max(inner_lo + inset, min(target, inner_hi - inset))
        lo, hi = self.fixed_position_limits(platform, target)
        lo, hi = max(lo, inner_lo), min(hi, inner_hi)
        # A small displacement inside the user's tolerance is not a reason
        # to cancel an ordinary sustained attack. Keep the platform-edge
        # margin, and use the original tighter band when walking home.
        relaxed = MODE == "fixed" and any(
            s.get("key") and s.get("type") in ("aoe", "single")
            and patrol_can_hold(s) and not self._is_fixed_game_combo(s)
            for s in SKILLS or [])
        hold_lo, hold_hi = lo, hi
        if relaxed:
            hold_lo = max(inner_lo, min(lo, max(target - HOME_TOLERANCE, lo - 12)))
            hold_hi = min(inner_hi, max(hi, min(target + HOME_TOLERANCE, hi + 12)))
        self._combo_safe_bounds = (hold_lo, hold_hi)
        # 入区后又从同侧被推出时，多退一格，避免在边界反复停步。
        return_lo, return_hi = getattr(self, "_fixed_reentry_bounds", None) or (lo, hi)
        pending = getattr(self, "_fixed_return_pending", False)
        now = time.monotonic()
        check_lo, check_hi = (return_lo, return_hi) if pending else (hold_lo, hold_hi)
        if check_lo <= st.x <= check_hi:
            self._fixed_out_frame = None
            self._fixed_counter_until = 0.0
            if not pending:
                return True
            if getattr(self, "_fixed_in_since", None) is None:
                self._fixed_in_since = now
                self._fixed_in_frame = getattr(self.per, "frame_captured_at", now)
            # 连续被撞时，两张新画面确认已在区内就给技能一次出手机会。
            combo_ready_check = any(s.get("key") and self._is_fixed_game_combo(s) for s in SKILLS or [])
            settle = 0.0 if combo_ready_check or getattr(self, "_fixed_reentry_bounds", None) else 0.2
            if (now - self._fixed_in_since < settle
                    or getattr(self.per, "frame_captured_at", now) == self._fixed_in_frame):
                if combo_ready_check:
                    log_throttled("fixed_combo_reentry", "定点组合：已进入安全区，等待下一张新画面确认归位", every=2.0)
                time.sleep(0.02)
                return False
            self._fixed_return_pending = False
            self._fixed_reentry_bounds = None
            log_throttled("fixed_safe_resumed", f"↔ 已在安全区站稳 x={st.x:.0f}，恢复施法", every=1.0)
            return True

        self._fixed_in_since = None
        frame = getattr(self.per, "frame_captured_at", now)
        side = "left" if st.x < return_lo else "right"
        previous = getattr(self, "_fixed_out_frame", None)
        if not pending and inner_lo <= st.x <= inner_hi:
            if previous is None or side != previous[0] or frame == previous[1]:
                self._fixed_out_frame = (side, frame)
                time.sleep(0.02)
                return False

        if inner_lo <= st.x <= inner_hi and time.time() < getattr(self, "_fixed_counter_until", 0.0):
            time.sleep(0.02)
            return False

        if not pending:
            last_side, last_time = getattr(self, "_fixed_last_exit", None) or (None, 0.0)
            self._fixed_last_exit = (side, now)
            if side == last_side and now - last_time <= 5.0:
                return_lo = min(target, lo + 16) if side == "left" else lo
                return_hi = max(target, hi - 16) if side == "right" else hi
                self._fixed_reentry_bounds = (return_lo, return_hi)
                log_throttled("fixed_repeated_exit",
                              f"↔ 定点同侧反复出界，本次回到 [{return_lo:.0f}, {return_hi:.0f}] 再施法",
                              every=1.0)

        self._fixed_return_pending = True
        self._release_wall_walk()
        self.kb.release_all()
        # 每次确认出界后只在起步前拦截一次，避免有怪刷新就一直不归位。
        if not pending and self._fixed_counter_blocker(st, target, inner_lo, inner_hi, before_walk=True):
            return False
        self.stats["home"] += 1
        log_throttled("fixed_safe_return",
                      f"↔ 定点超出安全区 [{lo:.0f}, {hi:.0f}]，x={st.x:.0f}，向安全区移动", every=1.0)
        arrived = self.motion.walk_to_x(target, stay_on=HOME_PLATFORM, fixed_return=True,
                                        stop_in=(return_lo, return_hi))
        if not arrived:
            current = self.motion.read()
            if current.ok and not lo <= current.x <= hi:
                self._fixed_counter_blocker(current, target, inner_lo, inner_hi)
        return False

    def _fixed_position(self, st):
        # 2) 被撞开 → 走回家（家的位置会定时左右换一点，原地太久会掉伤害）
        target = self.shifted(self.home_x, HOME_PLATFORM)
        off = abs(st.x - target)
        # 12/03：容许偏离分左右——被撞向『墙』那边（掉不下去，龙咆哮照样打得到）可以偏远一点再回去；
        # 被撞向『会掉下去的边缘』那边要早点回去（4.5 小时 42 次掉落几乎都是被撞到左边缘）
        tol = HOME_TOLERANCE
        try:
            side_ = "right" if st.x > target else "left"
            if self.home_plat is not None and st.platform is not None and st.platform.id == self.home_plat.id:
                if self.motion.edge_is_wall(st.platform, side_):
                    tol = max(HOME_TOLERANCE, HOME_TOL_WALL)
                else:
                    tol = min(HOME_TOLERANCE, HOME_TOL_DROP)
        except Exception:
            tol = HOME_TOLERANCE
        if MODE == "grab" and st.platform is not None and st.pid == HOME_PLATFORM:
            p = st.platform
            edge_room = min(st.x - p.x_min, p.x_max - st.x)
            if edge_room >= max(90, 2 * CAST_EDGE_SAFE):
                if tol > 0 and not getattr(self, "_fixed_return_pending", False):
                    tol = min(edge_room - CAST_EDGE_SAFE, tol + min(12, tol // 2))
        lt = getattr(self, "_last_target", self.home_x)
        # 归位冷却：刚站定的几秒内被撞开一点点（不到容许的 2 倍），先继续打，不急着走回去
        if (tol < off <= tol * 2 and target == lt
                and not getattr(self, "_fixed_return_pending", False)
                and time.time() - getattr(self, "_settled_t", 0.0) < HOME_SETTLE):
            off = 0
        # 2.05) 回去的路上有怪挡着（#59 #60）：不硬挤（挤不过去会一直『走不动』，靠边时还会被撞下去）
        returning = getattr(self, "_fixed_return_pending", False)
        if off > tol and not self.motion.no_fight:
            want = "right" if target > st.x else "left"
            try:
                block = [d for d, side in self.motion.nearby_mobs() if side == want and d <= max(80, min(off, 220))]
            except Exception:
                block = []
            pl0 = st.platform
            gaps0 = [self.motion.edge_gap(st, sd, pl0) for sd in ("left", "right")
                     if pl0 is not None and not self.motion.edge_is_wall(pl0, sd)]
            gap0 = min(gaps0) if gaps0 else 999
            near_edge = gap0 < max(2 * CAST_EDGE_SAFE, 90)
            if returning and near_edge:
                block = []  # 悬崖边继续往内归位。
            g = getattr(self, "_grab", None) if grab_active() else None
            if g is not None and g.hold_normal(time.time()):
                block = []                                    # 抢怪要留着这一下：交给抢怪处理
            if block and not returning and HOME_JUMP_OFF and off > HOME_JUMP_OFF and not near_edge:
                # 12/02：被推到墙边 / 离定点很远（>HOME_JUMP_OFF），在那里放技能打到的怪少很多 →
                # 往定点方向跳过挡路的怪，回定点再放（靠近掉落边缘时还是照旧原地打，免得跳下去）
                log_throttled("home_jump", f"↔ 偏离 {st.x - target:+d}px，回去的路上有怪（最近 {block[0]}px）"
                                           f" → 往定点方向跳过去，回定点再放技能", every=60.0)
                self.motion.kb.press(want)
                time.sleep(0.03)
                self.kb.tap(KEY_JUMP, 0.10)
                try:
                    self.motion.wait_watch(0.5, None)
                finally:
                    self.motion.kb.release(want)
                return False
            if block and near_edge and is_big_key(close_key()) and HOME_JUMP_OFF:
                log_throttled("home_edge_jump", f"↔ 偏离 {st.x - target:+d}px，靠近边缘又有怪挡路 → 不在边缘放大招，往定点方向跳过去", every=30.0)
                self.motion.kb.press(want)
                time.sleep(0.03)
                self.kb.tap(KEY_JUMP, 0.10)
                try:
                    self.motion.wait_watch(0.5, None)
                finally:
                    self.motion.kb.release(want)
                return False
            if block and (returning or near_edge or off <= tol * 4):
                key = close_key()
                if key:
                    log_throttled("home_block", f"↔ 偏离 {st.x - target:+d}px，回去的路上有怪（{len(block)} 只，最近 {block[0]}px）"
                                                + ("，又靠近边缘" if near_edge else "") + " → 面向它原地打，不硬挤", every=120.0)
                    self.motion.face(want)
                    if not control85.execute(self,key,STOP_EVENT):return False
                    self.last_attack = time.time()
                    # #65 等技能间隔时也盯着位置：被撞下去马上回 tick 处理（以前要等完才发现）
                    self.motion.wait_watch(SKILL2_INTERVAL if key == KEY_SKILL2 else ATTACK_INTERVAL, HOME_PLATFORM)
                    return False
        if off > tol:
            if target != lt and abs(st.x - lt) <= tol:
                self.log(f"↔ 换站位 x={target}（定点 {self.home_x}{target - self.home_x:+d}）")
            else:
                self.stats["home"] += 1
                self._log_drift(st.x - target, target)
            self._last_target = target
            # 一次走到位：容许误差约一格小地图（太小会在目标附近左右点来点去）
            arrived = self.motion.walk_to_x(target, tol=max(12, min(tol, 24)), stay_on=HOME_PLATFORM)
            if arrived:
                self._settled_t = time.time()
            if MODE != "fixed":
                self.motion.face(ATTACK_FACING)
            return False
        self._last_target = target

        # 2.2) 太靠平台边缘：先往里走再放技能（放技能有硬直，背后刷怪一撞就掉下去）
        pl = st.platform
        if is_short(pl) and abs(st.x - pl.center_x) > 20:
            log_throttled("short", f"⚠ P{pl.id} 是短平台（{int(pl.x_max - pl.x_min)}px），先回中间 x={int(pl.center_x)}", every=10.0)
            self.motion.walk_to_x(pl.center_x, tol=10, stay_on=pl.id, timeout=3)
            return False
        if CAST_EDGE_SAFE > 0 and pl is not None and pl.x_max - pl.x_min > CAST_EDGE_SAFE * 3:
            # 12/02：墙那一边不会掉下去（P5 右边是墙），不用为了它往里走（以前 22 分钟走了 79 次）
            gaps = [self.motion.edge_gap(st, sd, pl) for sd in ("left", "right") if not self.motion.edge_is_wall(pl, sd)]
            gap = min(gaps) if gaps else 9999
            if gap < CAST_EDGE_SAFE and pl.id == HOME_PLATFORM and abs(st.x - target) <= max(tol, 24):
                # 12/02 罚站：定点本身就在安全线里面（F9 设在 x=174，离左边缘只有 90px）→ 以前一直『往里走到定点』
                # 又走不动、也不放技能。人已经在定点：照样放，只提醒一次
                if getattr(self, "_home_edge_warned", None) != (HOME_PLATFORM, target):
                    self._home_edge_warned = (HOME_PLATFORM, target)
                    self.log(f"⚠ 定点 x={target} 离会掉下去的边缘只有 {int(gap)}px（比『放技能离边缘』{CAST_EDGE_SAFE}px 近），"
                             f"照样在定点放；容易被撞下去的话，把定点往平台中间挪")
                gap = 9999
            if gap < CAST_EDGE_SAFE:
                inner = pl.x_min + CAST_EDGE_SAFE + 10 if st.x - pl.x_min < pl.x_max - st.x else pl.x_max - CAST_EDGE_SAFE - 10
                # 只走到安全线上，一撞又出去 → 定点平台就直接走回定点（站位），其他平台至少走到安全线 2 倍远
                if pl.id == HOME_PLATFORM and self.home_x is not None:
                    inner = target
                else:
                    deep = pl.x_min + 2 * (CAST_EDGE_SAFE + 10) if st.x - pl.x_min < pl.x_max - st.x \
                        else pl.x_max - 2 * (CAST_EDGE_SAFE + 10)
                    inner = min(max(deep, pl.x_min + CAST_EDGE_SAFE + 10), pl.x_max - CAST_EDGE_SAFE - 10)
                log_throttled("edge", f"⚠ 离平台边缘只有 {int(gap)}px，先往里走到 x={int(inner)} 再放技能", every=10.0)
                self.motion.walk_to_x(inner, tol=12, stay_on=pl.id, timeout=3)
                return False

        return True

    def _save_combo_frame(self, view, targets, now, *, status="出招", interval=0):
        if view is None or getattr(self, "_combo_image_busy", False):
            return
        if interval:
            if now < getattr(self, "_combo_wait_image_due", 0.0):
                return
            self._combo_wait_image_due = now + interval
        self._combo_image_busy = True
        filename = time.strftime("%Y%m%d_%H%M%S", time.localtime(now)) + f"_{int(now * 1000) % 1000:03d}.jpg"

        def save():
            from pathlib import Path
            try:
                frame, ox, oy, boxes = view
                img = frame.copy()
                for tid, cx, cy, w, h, kind, score in boxes:
                    if tid not in targets:
                        continue
                    x, y = round(cx - w / 2 - ox), round(cy - h / 2 - oy)
                    cv2.rectangle(img, (x, y), (x + round(w), y + round(h)), (0, 0, 255), 2)
                    cv2.putText(img, f"#{tid} {score:.2f}", (x, max(14, y - 4)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
                folder = _layout.locate(Path("日志")) / "组合技能截图"
                folder.mkdir(parents=True, exist_ok=True)
                ok, data = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    raise OSError("JPEG 编码失败")
                data.tofile(str(folder / filename))
                details = ", ".join(f"#{tid} {kind} {score:.2f}" for tid, _, _, _, _, kind, score in boxes if tid in targets)
                self.log(f"定点组合截图〔{status}〕：{folder / filename} · {details or '无同层目标框'}")
            except Exception as e:
                self.log(f"定点组合截图失败：{e}")
            finally:
                self._combo_image_busy = False

        threading.Thread(target=save, daemon=True).start()

    @staticmethod
    def _combo_clock(t):
        return time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"

    def _combo_observe(self, combos, tracks, adjusted, now, cast_wait):
        # 每只怪、每个技能单独记录，短暂遮挡保留 400ms。只读，不调用会更新冷却的选招函数。
        records = self._combo_records = {k: v for k, v in getattr(self, "_combo_records", {}).items()
                                         if 0 <= now - v["last"] <= 0.4}
        for i, sk in combos:
            rx, back, up, down, face = skill_box(sk)
            cd = max(0, float(sk.get("cd") or 0) - (now - self.skill_last.get(i, 0)))
            for (tid, raw, _), (dx, dy) in zip(tracks, adjusted):
                inside = abs(dx) <= rx and in_skill_y(dy, up, down)
                k = (i, tid)
                if k not in records:
                    records[k] = dict(first=now, entered=None,
                        info=f"首见={self._combo_clock(now)} 冷却={cd:.2f}s 施法等待={max(0,cast_wait):.2f}s "
                             f"原始dx={raw:.0f} 修正dx={dx:.0f} dy={dy:.0f} 射程={rx:.0f} 首见在范围={'是' if inside else '否'}")
                row = records[k]
                row.update(last=now, dx=dx, dy=dy)
                if inside and row["entered"] is None:
                    row["entered"] = now

    def _combo_report(self, combos, action, now):
        key, side, _ = action
        sent = self._combo_sent_at
        for i, sk in combos:
            if sk["key"] != key or self.skill_last.get(i, 0) < now:
                continue
            rx, back, up, down, face = skill_box(sk)
            matches = [(tid, r) for (idx, tid), r in self._combo_records.items()
                       if idx == i and r["last"] == now and in_skill_y(r["dy"], up, down)
                       and (-back <= r["dx"] * (-1 if side == "left" else 1) <= rx
                            if face else abs(r["dx"]) <= rx)]
            if not matches:
                continue
            tid, r = min(matches, key=lambda pair: pair[1]["first"])
            timing = (f"发送={self._combo_clock(sent)} 首见至发送={(sent-r['first'])*1000:.0f}ms "
                      f"决策至发送={(sent-now)*1000:.0f}ms" if sent else "未记录双机发送时间")
            entry = self._combo_clock(r["entered"]) if r["entered"] is not None else "身后范围"
            self.log(f"组合诊断 #{tid} {r['info']} 首次入围={entry} 出招dx={r['dx']:.0f} 键={key} {timing}")
            break
        self._combo_records = {}

    def _combo_prepare(self, st, now, skill, tracks, adjusted):
        rx, _, up, down, directional = skill_box(skill)
        if not directional or int(skill.get("min") or 1) != 1:
            return False
        candidates = [(abs(x), tid, x, y) for (tid, _, _), (x, y) in zip(tracks, adjusted)
                      if in_skill_y(y, up, down)]
        if not candidates:
            self._combo_align = None
            return False
        dist, tid, dx, dy = min(candidates)
        if dist <= rx:
            return False
        side = "right" if dx > 0 else "left"
        lo, hi = self._combo_safe_bounds
        room = hi - st.x if dx > 0 else st.x - lo
        state = getattr(self, "_combo_align", None)
        if not state or state[:2] != (tid, side) or now - state[3] > 0.4:
            state = (tid, side, now, now, False)
        _, _, start, _, faced = state
        self._combo_align = (tid, side, start, now, faced)
        log_throttled("combo_distance", f"定点组合 #{tid} {side} 修正距离={dist:.0f} 射程={rx} 可移动={room:.0f}", every=1.0)
        speed = max(1, physics()["walk"])
        if now < getattr(self, "_combo_adjust_due", 0) or not lo <= st.x <= hi:
            return False
        if not faced:
            if room < speed * float(FACE_TAP) + 8:
                return False
            self.motion.face(side)
            self._combo_align = (tid, side, start, now, True)
            self._combo_adjust_due = now + 0.6
            return True
        if now - start >= 0.8 and room >= speed * 0.05 + 8:
            self.motion.kb.tap(side, 0.05)
            self._combo_adjust_due = now + 1.2
            self.log(f"定点组合 #{tid} 安全区内补步 {side} 50ms，等待新画面")
            return True
        return False

    def _try_station_skill(self, st, now, *, log_cast=False):
        if not SKILLS or (USE_HP_CHECK and st.hp < ATTACK_HP_MIN):
            return False
        combos = [(i, skill) for i, skill in enumerate(SKILLS) if skill.get("key") and self._is_fixed_game_combo(skill)]
        combo_keys = {skill["key"] for _, skill in combos}
        cast_wait = getattr(self, "_next_cast", 0.0) - now
        if combos and st.pid == HOME_PLATFORM and not st.on_ladder and getattr(st, "scroll_trusted", True):
            if getattr(self.motion, "_sthread", None) is not None:
                snapshot = getattr(self.motion, "_mob_result", None)
                tracks = self.motion._async_mobs(st, detected_only=True, snapshot=snapshot)[1] if snapshot else []
                view = snapshot[2] if snapshot else None
            else:
                tracks = self.motion.scan_tracks(st) or []
                detected = {t.tid for t in self.motion.tracker.fresh() if not t.misses}
                tracks = [track for track in tracks if track[0] in detected]
                view = getattr(self.motion, "_combo_view", None)
            same_tracks = self._same_platform_tracks(st, tracks)
            # 只取检测框靠中心的一小段，避免把武器末端当作可命中的身体。
            widths = {b[0]: b[3] for b in view[3]} if view else {}
            combo_mobs = []
            for tid, dx, dy in same_tracks:
                pad = min(8, widths.get(tid, 0) * 0.12, abs(dx) * 0.25)
                combo_mobs.append((dx - pad if dx > 0 else dx + pad, dy))
            if not combo_mobs or cast_wait > 0:
                self._combo_align = None
            self._combo_observe(combos, same_tracks, combo_mobs, now, cast_wait)
            target_ids = {tid for tid, _, _ in same_tracks}
            if combo_mobs:
                cooldown = min(float(skill.get("cd") or 0) - (now - self.skill_last.get(i, 0.0))
                               for i, skill in combos)
                if cast_wait > 0 or cooldown > 0:
                    log_throttled("fixed_combo_wait", f"定点组合：P{st.pid} 已见同层怪，施法等待 {max(0, cast_wait):.2f}s，冷却 {max(0, cooldown):.2f}s", every=1.0)
                    self._save_combo_frame(view, target_ids, now, interval=5.0,
                                           status=f"未出招：施法等待 {max(0, cast_wait):.2f}s，冷却 {max(0, cooldown):.2f}s")
                else:
                    action = self._pick_skill([], combo_mobs=combo_mobs, combo_only=True)
                    if action is not None:
                        self._combo_sent_at = None
                        self._combo_trace_key = action[0]
                        try:
                            if not self._cast_fixed_skill(action, now):return False
                        finally:
                            self._combo_trace_key = None
                        self._combo_report(combos, action, now)
                        self._combo_align = None
                        self._combo_lock_until = self._next_cast
                        self.log(f"定点组合出招：P{st.pid} x={st.x:.0f}，同层怪已进射程，技能键={action[0]}")
                        self._save_combo_frame(view, target_ids, now)
                        return True
                    log_throttled("fixed_combo_range", f"定点组合：P{st.pid} 有同层怪，尚未满足枪连击范围或数量", every=2.0)
                    self._save_combo_frame(view, target_ids, now, interval=5.0, status="未出招：同层目标未满足射程或数量")
                    if log_cast and len(combos) == len(SKILLS) == 1 and self._combo_prepare(
                            st, now, combos[0][1], same_tracks, combo_mobs):
                        return True
            elif cast_wait <= 0 and any(now - self.skill_last.get(i, 0.0) >= float(skill.get("cd") or 0)
                                        for i, skill in combos):
                self._save_combo_frame(view, target_ids, now, interval=5.0, status="未出招：未确认同层目标")
        if cast_wait > 0:
            return False
        if combo_keys and all(not skill.get("key") or self._is_fixed_game_combo(skill) for skill in SKILLS):
            return False
        tracks = self.motion.scan_tracks() or []
        combo = self._fixed_combo_skills() if not combo_keys else None
        has_roar = any(skill.get("key") and self._is_fixed_roar(skill) for skill in SKILLS)
        guarded = (self._fixed_combo(combo, st, tracks, now) if combo
                   else not has_roar and self._guard(st, tracks, now))
        if guarded:
            return True
        action = self._pick_skill([(dx, dy) for _, dx, dy in tracks])
        if action is None and not has_roar and not tracks and now - self.last_attack >= ATTACK_IDLE_EVERY:
            key = self.main_key()
            if key and key not in combo_keys:
                matches = [(i, sk) for i, sk in enumerate(SKILLS) if sk.get("key") == key
                           and sk.get("type") != "teleport" and not self._is_fixed_game_combo(sk)]
                if len(matches) == 1:
                    i, sk = matches[0]
                    if now - self.skill_last.get(i, 0.0) >= float(sk.get("cd") or 0):
                        self._pending_skill85=(i,key)
                        wait = sk.get("wait")
                        wait = max(0.1, float(ATTACK_INTERVAL if wait is None else wait))
                        action = (key, ATTACK_FACING if ATTACK_DIRECTIONAL else None, wait)
        if action is None:
            return False
        holding = bool(log_cast and self._fixed_zero_hold_skill(action, st))
        if holding:
            if not self._cast_fixed_skill(action, now, holding=True):
                return False
        else:
            if not self._cast_fixed_skill(action, now):return False
        if log_cast:
            log_throttled("fixed_safe_cast",
                          f"定点安全区{'长按' if holding else '出招'} x={st.x:.0f}，技能键={action[0]}", every=1.0)
        return True

    def _ammo_due(self, st):
        if not hasattr(self,"_supply"):
            from 战斗与巡逻.弹药补给 import Supply
            self._supply = Supply(sys.modules[__name__])
        started=time.monotonic()
        journal=getattr(self,'journal',None)
        if journal:
            with journal.doing("补给"):handled=self._supply.tick(self,sys.modules[__name__],st)
        else:handled=self._supply.tick(self,sys.modules[__name__],st)
        self._supply_elapsed=time.monotonic()-started
        return handled

    def tick(self):
        st = self.motion.read()
        rt = getattr(self.motion, "resumed_t", 0.0)
        if rt and rt != getattr(self, "_resume_seen", 0.0):     # #56：暂停 / 测谎回来，抢怪重新对时、站位重新算
            self._resume_seen = rt
            control85.resumed(self)
            self._grab = None
            self._settled_t = 0.0
            self._next_cast = 0.0
            self._roar_combo = (0, 0.0, None)
        if not st.ok or st.pid != HOME_PLATFORM or st.on_ladder:
            self._fixed_out_frame = self._fixed_in_since = None
            self._fixed_reentry_bounds = self._fixed_last_exit = None
            self._fixed_counter_until = 0.0
            self._fixed_return_pending = MODE == "fixed"
            self._roar_combo = (0, 0.0, None)
        wall_side = self._wall_side_for(st)
        if wall_side is None:
            self._release_wall_walk()
            self._wall_due = None
            self._wall_returning = False
        if not st.ok:
            if MODE == "fixed":
                self.kb.release_all()
            time.sleep(0.05)
            return
        from 战斗与巡逻.控制入口 import essentials
        if essentials(self,st,AMMO_ENABLED):return

        if MODE != "fixed" and st.platform is not None and self.check_drops():
            return

        # 1) 掉出定点平台 → 寻路回去（路上不打怪，越快回去越好）
        if st.platform is not None and st.pid != HOME_PLATFORM:
            if time.time() - getattr(self, "_away_until", 0.0) < 3.0:
                self.log(f"↩ 在 P{st.pid}（刚去捡东西 / 巡图回来），寻路回 P{HOME_PLATFORM}")
            else:
                self.log(f"↩ 掉到 P{st.pid}，寻路回 P{HOME_PLATFORM}")
                self.stats["recover"] += 1
            self._go_home()
            return
        if st.on_ladder and (MODE == "fixed" or st.platform is None):
            self._go_home(count_landing=MODE == "fixed" and time.time() - getattr(self, "_away_until", 0.0) >= 3.0)
            return
        if st.platform is None:
            return                                  # 空中：等落地

        safe_fixed = MODE == "fixed" and wall_side is None
        if safe_fixed:
            if not self._fixed_safe_position(st):
                return
            if getattr(st, "scroll_trusted", True) and control85.home_tasks(self,time.time(),LOOT_ENABLED):
                return
            if getattr(st, "scroll_trusted", True) and self._try_station_skill(st, time.time(), log_cast=True):
                return
        elif wall_side is None and not self._fixed_position(st):
            return
        # 已完成安全检查，组合期间不插入捡物、补状态或巡图。
        if safe_fixed and time.time() < getattr(self, "_combo_lock_until", 0):
            time.sleep(0.03)
            return
        if MODE == "fixed" and self.check_drops():
            return

        if not safe_fixed and control85.home_tasks(self,time.time(),LOOT_ENABLED):
            return

        # 3.5) 抢怪模式：到时间就抢放；抢放前那一小段先别放平常技能（留冷却）
        if grab_active() and self._grab_tick(st):
            return

        if wall_side is not None and self._wall_walk_step(st, wall_side):
            return

        # 4) 放技能
        hp_ok = (not USE_HP_CHECK) or st.hp >= ATTACK_HP_MIN
        if SKILLS:
            now = time.time()
            remaining85 = getattr(self, "_next_cast", 0.0) - now
            if remaining85 > 0 or not hp_ok:
                time.sleep(control85.cast_poll85(remaining85, .03) if hp_ok else .03)
                return
            if not safe_fixed:
                self._try_station_skill(st, now)
            time.sleep(0.03)
            return
        if ATTACK_ONLY_IF_MOBS and time.time() - self.last_attack >= ATTACK_INTERVAL:
            # 看画面上有没有怪（每 0.5 秒看一次）；没怪就改成每 ATTACK_IDLE_EVERY 秒才放一次
            if time.time() - getattr(self, "_last_mob_check", 0) > 0.5:
                self._mob_count = len(self.motion.mobs_world())
                self._last_mob_check = time.time()
            if self._mob_count == 0 and time.time() - self.last_attack < ATTACK_IDLE_EVERY:
                time.sleep(0.05)
                return
        if time.time() - self.last_attack >= ATTACK_INTERVAL and hp_ok:
            if ATTACK_DIRECTIONAL:
                self.motion.face(ATTACK_FACING)
            if control85.execute(self,KEY_ATTACK,STOP_EVENT):
                self.last_attack = time.time()
        time.sleep(0.03)

    def run(self):
        import 配置与维护.运行状态 as runtime80
        report = self._shutdown85 = {'task': 'starting'}
        results = None
        try:
            results = control85.Results()
            self._results85 = self.motion._results85 = results
            outcome = self._run_session80()
            report['task'] = 'returned'
            return outcome
        except BaseException as primary:
            report['task'] = 'raised'
            report['primary'] = type(primary).__name__
            raise
        finally:
            self.motion._lie_stop = True
            finish85 = self.kb.finish_inputs85 if isinstance(self.kb, PortalGuardKb) else self.kb.release_all

            def phase_totals():
                if vars(self).get("_phase85") is None:
                    return None
                control85.phase(self, "结束")
                return dict(self._phase85.totals)

            try:
                _session_end85.finish_session(
                    finish85, self.motion.stop_scanner, self.per.stop_async,
                    retire=lambda: runtime80.retire(getattr(self.motion, "_lie_thread80", None)),
                    log=lambda message: self.log(message),
                    summary=(lambda: results.summary()) if results is not None else None,
                    get_journal=lambda: getattr(self, "journal", None),
                    phase_totals=phase_totals, report=report,
                )
            except Exception:
                # 主任务异常正在传播时，保留原对象及 traceback。
                if report['task'] != 'raised':
                    raise
            finally:
                watch = vars(self).pop('_recovery85',None)
                if watch is not None:
                    watch.close()

    def _run_session80(self):
        # 构造成功后才拥有后台线程，启动失败也经过 run 的 finally。
        if vars(self.motion).get('lie') is not None:
            self.motion._lie_thread80 = threading.Thread(target=self.motion._lie_loop, daemon=True)
            self.motion._lie_thread80.start()
        self._starting_until=time.monotonic()+12
        if MODE == "platform" and PATROL_STYLE == "full":
            self.log(f"全图巡逻：地图 {self.md.id}")
        elif MODE == "platform":
            a, b = self.plat_bounds()
            self.log(f"平台巡逻：P{PLAT_PLATFORM}  x {a}~{b}（{'来回扫' if PATROL_STYLE == 'sweep' else '站定打'}）")
        else:
            self.log(f"{'抢怪' if MODE == 'grab' else '定点'} P{HOME_PLATFORM} x={self.home_x}")
        if self.motion.use_graph(self.md):
            self.log(f"寻路：导航图（{len(self.md.ladders)} 条梯子/绳子）")
        set_cur_map(self.md)
        self.log("物理来源 · "+("国服资料库" if cn_data.motion() else "资料库异常，使用兼容常量")+f" · 基础走速 {BASE_WALK:g} 起跳 {JUMP_V0:g} 重力 {GRAVITY:g} 下落上限 {FALL_MAX:g}")
        self.log(f"角色物理：移速 {SPEED_PCT}% 跳跃 {JUMP_PCT}%（移速加成 +{SPEED_BONUS}）"
                 + ("〔跳跳地图：一律当 100%/100%〕" if _CUR_JQ else "") + f" → {physics_text()}")
        if teleport_skill():
            self.log(f"瞬移：按键 {teleport_skill()['key']}，距离约 {teleport_skill()['dist']:.0f}px（寻路会用来过空隙、上下平台）")
        if not self.kb.dry:
            link = remote_link(self.log)
            if link is not None:
                if AMMO_ENABLED:
                    try:
                        link.call("ping")
                        self.log("补给体检 · 代理支持" if int(link.info.get("ammo_shop",0))>=6 else "补给体检 · 请更新游戏机代理，当前不能充值")
                    except Exception:self.log("补给体检 · 未连接，稍后重新检查")
                try:
                    me, game = link.elevation(WINDOW_KEYWORD)
                except Exception:
                    me = game = None
                if game and not me:
                    self.log("⚠⚠ 游戏机上的游戏是系统管理员权限，代理不是 → 按键会被挡！请用系统管理员执行代理")
                    game = False
            else:
                me, game = elevation_status(self.per.grabber.resolve())
            if game and not me:
                self.log("⚠⚠ 游戏是用『系统管理员』执行的，本程式不是 → Windows 会挡掉按键，角色不会动！")
                self.log("   请关掉本程式，对它按右键 →『以系统管理员身分执行』再开。")
            if FOCUS_GAME_ON_START:
                ok = self.motion.focus_game()
                self.log("已切换到游戏视窗" if ok else "⚠ 无法自动切换，请手动点一下游戏视窗")
            for i in (3, 2, 1):
                if STOP_EVENT.is_set():
                    return
                self.log(f"{i} 秒后开始，请点一下游戏视窗…")
                time.sleep(1)
        from 配置与维护.运行会话 import Session
        self.journal=self.motion.journal=Session(self,sys.modules[__name__])
        self.per._journal46e=self.journal
        if not self.kb.dry:
            try:
                watch = _watch85.Watch(self.journal.root,self.journal.sid)
                watch.worker.start()
                self._recovery85 = self.kb._recovery85 = self.motion._recovery85 = self.per._recovery85 = watch
                if getattr(self,'_recovery85',None) is not None:
                    _watch85.note(self,'route')
            except Exception:
                pass
        self._phase85=control85.Phase(self.journal)
        if ASYNC_PERCEPTION:
            self.per.start_async()
            if ASYNC_SCAN:
                self.motion.start_scanner()
            self.log(f"背景感知：{FPS_POLICY} 档，起始目标 {self.per.target_fps()} FPS" + ("＋背景怪物辨识" if getattr(self.motion, "_sthread", None) else ""))
        try:
            self._starting_until=time.monotonic()+2
            if getattr(self,"bench25",False):
                if MODE!="platform" or PATROL_STYLE!="full" or self.kb.dry:
                    self.log("压测仅支持全图巡逻实机模式，本次未执行")
                    return
                import 战斗与巡逻.巡逻基准 as patrol_bench
                return patrol_bench.run(self,sys.modules[__name__])
            self.buffs(force=True)
            while True:
                if STOP_EVENT.is_set():raise StopBot()
                control85.dispatch(self,_task_api85,MODE)
        except (StopBot, KeyboardInterrupt) as e:
            self.log(f"停止：{e}")


# Wrap once at module initialization, keeping pure methods independently testable.
for _cls85,_methods85 in (
    (Bot, ("fight_station","go_flower","loot_tour","full_patrol_cycle","_single85","tick")),
    (Motion, ("walk_to_x","go_to_platform","jump_to_ladder")),
):
    for _method85 in _methods85:
        setattr(_cls85,_method85,control85.measured(getattr(_cls85,_method85)))

def dry_run():
    """不送按键：每秒印一次感知结果和『如果要回家，下一步会做什么』。"""
    md = MapData(MAP_JSON)
    per = Perception(md, WINDOW_KEYWORD)
    while True:
        st = per.read()
        print(time.strftime("%H:%M:%S"), st, f"→ 定位预览 · 回 P{HOME_PLATFORM} 下一步:", plan_step(md, st, HOME_PLATFORM) if st.ok else "-")
        time.sleep(1)


if __name__ == "__main__":
    if _CONFIG_ERROR:
        raise SystemExit("配置读取失败，请打开图形界面恢复备份。")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只看不按")
    args = ap.parse_args()
    if args.dry_run:
        dry_run()
    else:
        Bot().run()
