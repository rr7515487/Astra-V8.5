"""Astra V8.5 offline contextual help."""
from 配置与维护 import 目录布局 as _layout
from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from PIL import Image, ImageTk
from 界面组件.界面公共组件 import APP_DIR

ART = _layout.locate(Path(APP_DIR) / "教程") / "V55"
ROWS = [line.split("|") for line in """首页与显示模式|实时画面|0|在顶部核对方案、地图和连接状态。首次检查时勾选「只看不按」。|左下角切换完整模式、监控模式或迷你模式。调整设置前先返回完整模式。|双击实时画面可打开浮窗。平均经验满 30 秒后显示，35 万/小时为颜色参考线。也可从「更多」打开实时画面浮窗。|画面有变化但没有动作时，先确认是否处于预览、暂停或只看不按状态。
首次启动与快速配置|快速配置 → 快速开始|1|保留完整程序目录，双击 5_開啟介面.bat。先选方案，再点「展开详细设置」。|依次核对设备、地图和模式，点击「全部检查」。按未通过项的提示修正后重查。|勾选「只看不按」确认预览与定位，点击顶部「保存设置」。|找不到窗口和找不到小地图黄点是两项检查。先恢复画面，再检查定位。
本机窗口|系统设置 → 基础设置 → 窗口|2|在快速配置中选择本机。打开游戏窗口，刷新窗口列表，选择对应标题。|返回实时画面，确认预览来自正确窗口，再检查小地图和角色位置。|切换分辨率后重新核对名牌框和技能范围。|窗口重开后若画面不更新，重新刷新列表并选择新窗口。
双机连接|系统设置 → 基础设置 → 双机|13|在游戏机运行同版本的 8_啟動代理_遊戲機用.bat，保留代理窗口。|主控机切到双机，填写代理显示的 IP、端口、连线码，点「连线 / 测试」。|检查实时画面是否更新。断线时先确认代理仍在运行，再核对当前连线码。|只在可信局域网使用。UU 远程用于人工查看，不能替代 Astra 代理。
角色与方案|方案与详细状态 → 管理|0|先选择源方案，再复制并给副本取一个能区分角色和地图的名字。|切换到副本，检查职业、按键、技能等级和地图。保存后切回核对。|需要跨地图共用角色设置时，从「更多」进入角色与地图方案，确认共享范围。|修改共享技能前，先导出原方案，避免其他地图也跟着变化。
人物定位与脚底|角色管理 → 人物定位|3|让人物站在平地，等名字清晰后框选自己的名牌，排除宠物、称号和公会文字。|对照实时画面看脚底标记是否落在平台上。若总是偏高或偏低，再调整定位偏移。|左右走动并经过绳梯，确认人物框没有跟随宠物。|换角色、改名或调整缩放后要重新核对模板。
怪物识别与截怪|地图管理 → 怪物检测|16|先核对当前地图的怪物清单，再检查辨识方式、YOLO 模型与 OpenCV 模板。|缺少种类时用「补充本图怪物」核对名称或 ID。实机截怪尽量选无遮挡、无伤害数字的画面。|保存后重新启动识别，打开怪物标记，分别检查静止和移动画面。|CV 数字表示素材覆盖情况，不能直接当作屏幕上的怪物数量。
地图库与平台拓扑|地图管理 → 地图库与收藏|13|输入中文名或地图 ID，核对预览与怪物，点「使用这张」。常用地图可加入收藏。|打开小地图，核对黄点与右侧拓扑中所在的平台。地图不符时先检查地图设置中的 ID。|缺图时在地图设置检查本地地图包。更新后可在「更多」核对国服资源更新。|切换地图后，旧平台编号可能指向不同位置，请重新检查巡逻站点。
职业技能与等级|角色管理 → 对应模式技能表|14|批量添加时进入巡逻设置的对应模式，打开「技能」并选择职业。预设只新增，按键需要补填。|在技能管理选择相应技能表，双击技能核对等级、按键和优先级。平台与全图共用技能表。|需要重新套用范围时，先记下自定义值，再使用「恢复本级国服参数」。保存并重新打开核对。|技能未释放时先查启用状态、按键、至少几只、方向和冷却，再调整攻击范围。
定点挂机|巡逻设置 → 定点挂机|6|选择定点模式，在目标位置用 F9 设置定点。|核对左右范围和定点技能，预览人物离开中心时的相对位置。|换地图后重新设点并保存。|定点技能与平台巡逻技能分开设置，切换模式后要核对技能表。
抢怪模式|巡逻设置 → 抢怪模式|7|先检查定点位置，再打开抢怪设置，核对抢怪技能与范围。|检查 F8 的当前绑定，切换后观察状态文字，再决定是否保留。|结束后确认模式状态，避免下一轮误用。|F8 没有响应时，到热键设置确认是否与其他程序冲突。
平台巡逻|巡逻设置 → 平台巡逻|8|选定当前平台，核对水平 X 的最小值和最大值。边界尽量避开传送口和断崖。|打开「技能」检查攻击范围，再决定是否启用动态选技能。|预览左右端点，若提前折返，先检查边界与平台定位。|需要在多个平台间换层时，使用全图巡逻。
全图巡逻与回正路线|巡逻设置 → 全图巡逻|9|在地图点选平台，拖动站点调整顺序。「平台用途」可设主平台、辅助、通行、禁入和战斗留边。天空楼梯Ⅱ建议选 P1、P6、P7，开启怪多优先。P2 至 P5 仅通行，P8 以上默认禁入。用路线体检检查相邻站和末站返回首站的通路。|在换层策略页选择怪多优先后，选中站点可设置留守怪量（1 至 8，默认 2）。达到该数量优先留守，低于时比较其他站点收益。按怪量顺序刷会忽略停留秒数。怪多优先允许跳站。要按秒停留，关闭这两项并设置各站时间。|滚轮缩放。按住 Shift 在同一平台横拖至少 30 像素可限定范围。回正路线用于偏离后的返回。|提前离开时，先看怪物点归属和换层记录，再核对路线与停留设置。
接花与神圣祈祷|快速配置 → 展开详细设置 → 接花|11|填实际神圣祈祷等级，记录祭司真实站位。单平台默认只在本层接花。|优先原地接花。需要离开本层时勾选允许跨层接花，完成后返回巡逻平台。|迷你面板显示剩余时间。刚启动只有分钟图标时等待秒数，约代表估算。|出发和返程寻路各限约 12 秒。到位未确认时等待约 7 至 24 秒再重试。接花确认与返回结果分开统计。
生命与魔法补给|自动补给 → 生命与魔法补给|4|分别核对 HP 和 MP 对应的药品键，避免与攻击或增益重复。|按界面单位填写阈值。比例栏的 0.6 表示 60%。|先在实时画面核对血蓝条，再确认药品数量与快捷键。|血蓝条未正确识别时，先恢复界面显示并检查分辨率。
会员补给与子弹|自动补给 → 会员便捷杂货店|4|确认会员入口可用，选择火枪或标飞对应项目，勾选启用自动补给。|根据需要开启启动时检查、识别缺弹提示和失败留图。检查间隔按分钟，操作间隔按毫秒。|若提示未识别会员入口，手动检查遮挡、商店界面和双机代理版本，再决定是否继续。|购买会花费游戏币。先核对物品与余额，不要反复缩短操作间隔。
定时增益|增益管理 → 定时增益技能|12|对照游戏快捷栏设置技能按键和施放间隔。|核对每轮按键次数，避免与补给键重复。|查看运行日志中的增益名称和次数，确认实际生效时间。|动作尚未结束就触发下一项时，检查等待时间。
掉落拾取与模板|拾取设置|5|先选要拾取的物品类别，检查对应模型或模板是否可用。|核对拾取键，打开实时画面的掉落物标记检查结果。|漏识别时用清晰、完整的图标核对模板，避开文字和特效。|有标记却未拾取时，先检查物品筛选和实际可达范围。
异常提醒与接管|系统设置 → 进阶设置|10|从「更多 → 中文人声提醒」试听并保存。测谎和艾利杰默认开启人声，地图定位丢失和接花成功可选，须启用对应检测。|双机使用前检查远程窗口。收到测谎提醒后先确认程序暂停，再手动处理。|处理完毕后核对地图、位置和界面状态，确认安全再继续。|远程窗口没有前置时，手动切换并检查会话是否断开。
快捷键与暂停|系统设置 → 进阶设置 → 热键|15|默认 F7 录影，F8 切换抢怪。F9 在定点、单平台或抢怪模式记录对应位置，全图模式只提示当前位置。|F11 暂停或继续，F10 停止或取消倒计时。手动操作前先看运行状态是否已改变。|设置页按 F1 打开本页教程。在教程内按 Ctrl+F 搜索，Esc 关闭。|自定义后点「套用热键」，核对实际生效的绑定。F1 和 F6 保留给窗口操作。
智能学习与对比|智能学习 → 近期对比|0|先在运行诊断核对样本来源。仅记录期间不会主动套用新参数。|对比同一角色、同一地图的多次运行，结合样本数、经验和路线成功率判断变化。|从体检与归档检查历史记录，调整前保留原方案。|换职业、换地图或长时间暂停都会影响对比结果。
经验与运行效率|数据分析 → 效率对比|0|等等级和经验条识别稳定后，再查看本次增量与每小时折算。|预览中点「开始手动采样」，自己操作 10 分钟。提前结束可点「提前结束」。随后用同一角色、地图和方案正常挂机，停止后查看效率对比。只看不按不计入自动记录。效率对比里点「录像学习」可导入 MP4。天空楼梯Ⅱ路线估算适配本次 1080p 串流布局，请保留小地图与经验栏。只保存分析摘要，不改方案。|比较不同方案时使用相近的运行时长，并检查是否有断线或暂停。|短时经验曲线波动较大，不能只看最近一分钟。
录屏与事件回放|数据分析 → 事件回放|0|在实时画面点击开始录屏，结束后停止录制，再打开相应时段的回放。|按事件时间查看识别结果。换层时对照决定、出发和到达，判断时间花在等待还是赶路。|需要保留问题现场时，一并备份录像和时间线。|启用 30 天清理前先备份。过期录像、时间线和运行总结可能被永久删除。
配置迁移与恢复|更多 → 配置历史与对比|0|升级前备份原目录并导出方案，在新版本中导入副本。不要直接覆盖正在运行的目录。|误改已保存设置时，先比较历史版本，恢复后核对连接信息，再点保存设置。|技能或路线尚未保存时，从「更多」查看可恢复草稿。|回滚前先退出当前程序，再打开保留的旧版本。草稿不能代替完整备份。
常见问题与诊断|更多 → 运行诊断与导出|0|黑屏或无画面时先检查本机窗口或双机连接。画面正常却定位失败时检查地图、黄点与名牌。|卡顿时分别查看采集 FPS、识别 FPS、抓图耗时与双机 RTT，记录异常发生时间。|打开诊断事件，结合运行日志定位同一时刻的异常。需要反馈时导出诊断并附上复现步骤。|教程可离线查看。找不到章节时清空搜索词，或使用单个关键词，例如「子弹」。
侧栏、搜索与收藏|左侧导航 → Ctrl+K|0|点击分组展开子项。点击空心星标加入常用收藏，点击金色星标取消收藏。|按 Ctrl+K 输入「子弹」或「名牌」，按回车打开首项。Esc 清空搜索。橙点表示存在未保存的改动。|点搜索框旁的双箭头可收起或展开菜单。方案与详细状态、录屏和显示模式在下方。|旧版技能管理的三张技能表都在角色管理中。切换到监控模式后，可从顶部切回完整模式。""".splitlines()]
PAGES = dict(zip("快速开始 共用·基本设定 共用·人物定位 共用·按键喝水 共用·捡掉落物 定点挂机 抢怪模式 平台巡逻 全图巡逻 共用·进阶".split(), range(1,11)))
# Image indices are not unique. Context links use the chapter itself.
CHAPTERS=("首页与显示模式","首次启动与快速配置","本机窗口","人物定位与脚底","生命与魔法补给",
          "掉落拾取与模板","定点挂机","抢怪模式","平台巡逻","全图巡逻与回正路线","异常提醒与接管")
SECTIONS={(4,"会员补给"):"会员补给与子弹",(4,"增益"):"定时增益",(1,"接花"):"接花与神圣祈祷",
          (2,"双机"):"双机连接",(10,"热键"):"快捷键与暂停",(3,"怪物检测"):"怪物识别与截怪",
          (2,"地图"):"地图库与平台拓扑",**{(i,"技能"):"职业技能与等级" for i in (6,7,8,9)}}
from 界面组件.主题设计 import PALETTE as C
BG,PANEL,FG,GREEN=C['page'],C['card'],C['fg'],C['cyan']


def show(app):
    page = PAGES.get(getattr(app,"_cur_page",None),0)
    part = getattr(app,"section55",None)
    title=SECTIONS.get((page,part),CHAPTERS[page])
    idx=next((i for i,row in enumerate(ROWS) if row[0]==title),0)
    guide = getattr(app,"guide55",None)
    if not guide or not guide.win.winfo_exists():
        guide = app.guide55 = Center(app.root)
    guide.search.delete(0,"end")
    guide.filter(idx)
    guide.win.deiconify()
    guide.win.lift()
    guide.search.focus_set()
    return "break"


class Center:
    def __init__(self,root):
        w = self.win = tk.Toplevel(root,bg=BG)
        w.title(f"Astra {ASTRA_VERSION}  ·  教程中心")
        from 界面组件.通用控件 import tool_window
        tool_window(w,(1110, 800),(690, 440),escape=False)
        w.bind("<Escape>",lambda e:w.destroy())
        w.bind("<Control-f>",self.focus)
        w.bind("<Control-F>",self.focus)
        w.bind("<Destroy>",self.release,add="+")
        side = tk.Frame(w,bg=BG)
        side.pack(side="left",fill="y",padx=14,pady=14)
        tk.Label(side,text=f"教程中心   /   {ASTRA_VERSION}",font="AstraBrand",fg=GREEN,bg=BG).pack(anchor="w")
        tk.Label(side,text="搜索标题、入口或正文   Ctrl+F",bg=BG,fg=FG).pack(anchor="w",pady=7)
        bar = tk.Frame(side,bg=BG)
        bar.pack(fill="x")
        self.query = tk.StringVar(master=w)
        self.search = ttk.Entry(bar,width=19,textvariable=self.query)
        self.search.pack(side="left",fill="x",expand=True)
        ttk.Button(bar,text="清空",width=5,command=self.clear).pack(side="right")
        self.query.trace_add("write",lambda *_:self.filter())
        self.search.bind("<Return>",lambda e:self.select())
        self.lst = tk.Listbox(side,width=27,bg=BG,fg=FG,selectbackground=C["selected"],
                              selectforeground=GREEN,exportselection=False,font="AstraBody",bd=0)
        scroll = ttk.Scrollbar(side,command=self.lst.yview)
        self.lst.config(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y",pady=10)
        self.lst.pack(fill="both",expand=True,pady=10)
        self.lst.bind("<<ListboxSelect>>",lambda e:self.select())
        self.body = tk.Text(w,wrap="char",bg=PANEL,fg=FG,padx=20,pady=12,bd=0,
                            font=("微软雅黑",11),spacing2=4,spacing3=9)
        scroll = ttk.Scrollbar(w,command=self.body.yview)
        scroll.pack(side="right",fill="y",pady=14)
        self.body.configure(yscrollcommand=scroll.set)
        self.body.pack(fill="both",expand=True,pady=14)
        self.body.tag_configure("title",font=("微软雅黑",17,"bold"))
        self.body.tag_configure("path",foreground=GREEN)
        self.body.tag_configure("tip",foreground=C["orange_t"])
        self.body.bind("<Configure>",self.resize)
        self.width = max(240,int(w.geometry().split("x")[0])-335)
        self.current = None
        self.photo = None

    def release(self,event):
        if event.widget is self.win:
            self.photo = None
            for _,callback in self.query.trace_info():
                self.query.trace_remove("write",callback)

    def resize(self,event):
        width = max(240,event.width-54)
        if abs(width-self.width)>5:
            self.width = width
            self.render(self.current)

    def focus(self,event):
        self.search.focus_set()
        self.search.selection_range(0,"end")
        return "break"

    def clear(self):
        self.search.delete(0,"end")
        self.filter()

    def filter(self,idx=None):
        terms = self.search.get().casefold().split()
        self.ids = [i for i,row in enumerate(ROWS) if all(t in " ".join(row).casefold() for t in terms)]
        self.lst.delete(0,"end")
        for i in self.ids:
            self.lst.insert("end",f" {i+1:02}   {ROWS[i][0]}")
        if not self.ids:
            self.render(None)
            return
        pos = self.ids.index(idx) if idx in self.ids else 0
        self.lst.selection_set(pos)
        self.lst.activate(pos)
        self.lst.see(pos)
        self.select()

    def select(self):
        pos = self.lst.curselection()
        if pos:
            self.render(self.ids[pos[0]])

    def render(self,i):
        self.current = i
        b = self.body
        b.config(state="normal")
        b.delete("1.0","end")
        self.photo = None
        if i is None:
            b.insert("end","没有匹配的教程，请换个关键词或清空搜索。","tip")
        else:
            title,path,shot,*steps,tip = ROWS[i]
            b.insert("end",title+"\n","title")
            b.insert("end",path+"\n","path")
            for n,step in enumerate(steps,1):
                b.insert("end",f"{n}.  {step}\n")
            b.insert("end","提示  ·  "+tip+"\n","tip")
            try:
                with Image.open(ART/(shot+".png")) as img:
                    original = img.copy()
                    img.thumbnail((self.width,700),Image.Resampling.LANCZOS)
                    self.photo = ImageTk.PhotoImage(img,master=b)
                b.insert("end","入口示例   ·   点击放大，拖动查看原图\n","path")
                label = tk.Label(b,image=self.photo,cursor="hand2",bd=0)
                label.bind("<Button-1>",lambda e:self.zoom(original))
                b.window_create("end",window=label)
            except (OSError,tk.TclError):
                b.insert("end","示例图无法加载，仍可按上方步骤操作。","tip")
        b.config(state="disabled")
        b.yview_moveto(0)

    def zoom(self,img):
        win = tk.Toplevel(self.win)
        win.title("示例原图  ·  拖动查看  /  Esc 返回")
        win.bind("<Escape>",lambda e:win.destroy())
        c = tk.Canvas(win,width=min(img.width,win.winfo_screenwidth()-100),
                      height=min(img.height,win.winfo_screenheight()-140),
                      cursor="fleur",scrollregion=(0,0,*img.size))
        c.pack(fill="both",expand=True)
        c.photo = ImageTk.PhotoImage(img,master=c)
        c.create_image(0,0,anchor="nw",image=c.photo)
        c.bind("<Button-1>",lambda e:c.scan_mark(e.x,e.y))
        c.bind("<B1-Motion>",lambda e:c.scan_dragto(e.x,e.y,gain=1))
