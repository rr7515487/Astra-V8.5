"""Astra 桌面界面共用视觉规范。"""
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk

# UI-7C: preserve the existing semantic keys for all V8.5 consumers.
PALETTE = {
    "bg":"#18191C", "side":"#202125", "page":"#222328", "card":"#26272C",
    "field":"#191A1E", "border":"#383940", "fg":"#F6F6FA", "muted":"#B1B1BB",
    "link":"#80BBFF", "btn":"#323339", "btn_hi":"#41444D",
    "blue":"#0969D7", "red":"#903C46", "orange":"#584530", "teal":"#264C44",
    "purple":"#363344", "cyan":"#80BBFF", "violet":"#D0C9FF",
    "teal_t":"#6BDDB1", "orange_t":"#FFCA85", "red_t":"#FFA19C",
    "selected":"#2E3C50", "plot":"#14161A", "trace":"#9CA3AF"
}

# Compact desktop spacing in Tk pixels. Font metrics still govern row height.
BUTTON_PAD = (10, 5)
NAV_PAD = (10, 6)
FIELD_PAD = (6, 4)


def _fonts(root):
    from tkinter import font
    # Named fonts belong to one Tcl interpreter. Keep Python references on that root.
    if hasattr(root, "_astra_fonts"):
        return
    root._astra_fonts = {}
    for name, size, weight in (("Body", 10, "normal"), ("Small", 9, "normal"),
                               ("Strong", 10, "bold"), ("Title", 13, "bold"),
                               ("Brand", 15, "bold"), ("Timer", 16, "bold")):
        family = "Segoe UI" if name in ("Timer", "Brand") else "Microsoft YaHei UI"
        root._astra_fonts[name] = font.Font(root=root, name="Astra"+name,
                                            family=family, size=size, weight=weight)
    root.option_add("*Font", "AstraSmall")
    for cls in ("Entry", "Spinbox", "Combobox"):
        root.option_add("*T"+cls+".font", "AstraBody")


def _buttons(st):
    c = PALETTE
    for kind, bg, fg, hover in (
        ("Blue", c["blue"], "#FFFFFF", "#1072DF"),
        ("Big", c["blue"], "#FFFFFF", "#1072DF"),
        ("Orange", c["btn"], c["orange_t"], c["btn_hi"]),
        ("Red", "#3C2A30", c["red_t"], "#55343B"),
        ("Teal", c["selected"], c["cyan"], "#384B63"),
        ("Purple", c["btn"], c["violet"], c["btn_hi"]),
    ):
        name = kind + ".TButton"
        pressed = "#0752AA" if kind in ("Blue", "Big") else c["bg"]
        st.configure(name, background=bg, foreground=fg, padding=(10, 6),
                     font="AstraTitle" if kind=="Big" else "AstraStrong")
        st.map(name, background=[("disabled",c["btn"]),("pressed",pressed),("active",hover)],
               foreground=[("disabled",c["muted"]),("!disabled",fg)])
        st.configure(name, focuscolor=fg)


class ActionButton(ttk.Button):
    """Present cached pictograms while preserving the existing logical text API."""
    def _display(self, options, parent):
        text = options.get("text")
        if not isinstance(text, str):
            return
        self._caption = text
        mark, _, label = text.partition(" ")
        options["image"] = ""
        if mark in ("▶","⏸","■") and label:
            options["text"] = label
            options["image"] = symbol(parent, mark + str(options.get("style", self._style_key)))
            options["compound"] = "left"

    def __init__(self, master, **kw):
        kw.setdefault("width", 0)
        self._style_key = kw.get("style","")
        self._display(kw, master)
        super().__init__(master, **kw)

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        self._display(kw, self.master)
        return super().configure(cnf, **kw)

    config = configure

    def cget(self, key):
        if key == "text" and hasattr(self, "_caption"):
            return self._caption
        return super().cget(key)



def apply(root, st):
    _fonts(root)
    st.configure(".", font="AstraSmall")
    st.configure("TLabel", font="AstraBody")
    st.configure("Step.TLabel", font="AstraTitle")
    for kind in ("TCheckbutton","Side.TCheckbutton","View.TCheckbutton","Card.TCheckbutton",
                 "TRadiobutton","Card.TRadiobutton","Mode.TRadiobutton"):
        st.configure(kind, focuscolor=PALETTE["cyan"])
        st.map(kind, indicatorbackground=[("disabled", PALETTE["btn"]),
            ("selected", PALETTE["cyan"]),("active", PALETTE["btn_hi"])],
            indicatorforeground=[("selected","#11223C")],
            foreground=[("disabled", PALETTE["muted"]),("selected", PALETTE["fg"])])
    st.configure("Horizontal.TProgressbar", background=PALETTE["cyan"],
                 troughcolor=PALETTE["field"], borderwidth=0)
    st.configure("TNotebook.Tab", focuscolor=PALETTE["cyan"])
    st.configure("TButton", font="AstraSmall", focuscolor=PALETTE["cyan"])
    st.configure("TMenubutton", focuscolor=PALETTE["cyan"])
    _buttons(st)
    c = PALETTE
    for key,value in (("background","field"),("foreground","fg"),("selectBackground","blue"),
                      ("selectForeground","fg"),("insertBackground","fg"),("highlightBackground","border")):
        for cls in ("Listbox","Text","Entry"):
            root.option_add(f"*{cls}.{key}",c[value])
    root.option_add("*Toplevel.background", c["page"])
    for sty in ("TButton","TMenubutton"):
        st.configure(sty,relief="flat",borderwidth=0,padding=BUTTON_PAD,background=c["btn"],foreground=c["fg"])
        st.map(sty,background=[("disabled",c["card"]),("pressed",c["selected"]),("active",c["btn_hi"])],
               foreground=[("disabled",c["trace"])])
    for sty in ("Nav.TButton","NavOn.TButton"):
        active = sty.startswith("NavOn")
        st.configure(sty,font="AstraStrong" if active else "AstraBody",anchor="w",padding=NAV_PAD,width=0,
                     background=c["selected" if active else "side"],
                     foreground=c["cyan" if active else "fg"])
        st.map(sty,background=[("pressed",c["btn_hi"]),("active",c["selected" if active else "btn"])])
    st.configure("TLabelframe",relief="flat",borderwidth=0,padding=(10,8))
    st.configure("TLabelframe.Label",foreground=c["fg"],font="AstraStrong")
    st.configure("Fold.TButton",anchor="w",padding=(4,5),background=c["page"],
                 foreground=c["link"],font="AstraStrong",width=0)
    st.map("Fold.TButton",background=[("active",c["btn"])])
    st.configure("Jump.TButton",padding=(7,4),background=c["page"],foreground=c["link"])
    st.configure("TNotebook.Tab",padding=(12,6))
    st.map("TNotebook.Tab",background=[("selected",c["selected"]),("active",c["btn"])],
           foreground=[("selected",c["cyan"]),("active",c["fg"])])
    st.configure("Treeview.Heading",font="AstraStrong",relief="flat",background=c["card"],padding=(8,6))
    st.configure("Treeview",font="AstraBody",rowheight=max(root._astra_fonts["Body"].metrics("linespace")+10,round(root.winfo_fpixels("1i")*.265)),
                 background=c["field"],fieldbackground=c["field"],foreground=c["fg"])
    st.map("Treeview",background=[("selected",c["selected"])],foreground=[("selected",c["cyan"])])
    st.map("Treeview.Heading", background=[("active", c["btn_hi"])])
    st.configure("TNotebook.Tab", font="AstraSmall")
    st.configure("TSeparator", background=c["border"])
    for direction in ("Vertical","Horizontal"):
        st.configure(direction+".TScrollbar",arrowsize=12,background=c["border"],
                     troughcolor=c["side"],borderwidth=0,arrowcolor=c["muted"])
    for sty in ("TEntry","TCombobox","TSpinbox"):
        st.configure(sty,padding=FIELD_PAD,lightcolor=c["border"],darkcolor=c["border"])
        st.map(sty,bordercolor=[("invalid",c["red_t"]),("focus",c["cyan"]),("active",c["muted"])])


def symbol(parent, key):
    # 同一网格绘制导航图标，避免依赖系统表情字体。
    root = parent._root()
    size = max(18, min(36, round(root.winfo_fpixels("1i")*18/96)))
    cache = root.__dict__.setdefault("_astra_symbols", {})
    if (key, size) in cache:
        return cache[key, size]
    im = Image.new("RGBA",(80,64))
    d = ImageDraw.Draw(im)
    color = PALETTE["muted"]
    def line(*coords):
        d.line(tuple(4*x for x in coords), fill=color,width=6,joint="curve")
    def ring(x,y,r):
        d.ellipse(((x-r)*4,(y-r)*4,(x+r)*4,(y+r)*4),outline=color,width=6)
    if key.startswith("▶"):
        color = "#FFFFFF" if key.endswith(("Blue.TButton", "Big.TButton")) else PALETTE["orange_t"]
        d.polygon([(15,8),(56,32),(15,56)],fill=color)
    elif key.startswith("⏸"):
        for x in (14,36):
            d.rounded_rectangle((x,10,x+12,54),radius=3,fill=PALETTE["orange_t"])
    elif key.startswith("■"):
        d.rounded_rectangle((10,10,54,54),radius=6,fill=PALETTE["red_t"])
    elif key=='地图管理':
        line(1,3,6,1,11,3,16,1,16,13,11,15,6,13,1,15,1,3);line(6,1,6,13);line(11,3,11,15)
    elif key=='技能管理':
        line(8,1,10,6,15,8,10,10,8,15,6,10,1,8,6,6,8,1)
    elif key=='自动补给':
        line(8,15,1,8,1,4,3,2,6,2,8,4,10,2,13,2,15,4,15,8,8,15)
    elif key=='增益管理':
        line(1,5,8,1,15,5,8,9,1,5);line(1,9,8,13,15,9);line(1,12,8,16,15,12)
    elif key=='数据分析':
        for x,y in [(2,10),(7,6),(12,2)]:line(x,15,x,y,x+2,y,x+2,15,x,15)
    elif key=='功能中心':
        for x in (1,9):
            for y in (1,9):
                line(x,y,x+5,y,x+5,y+5,x,y+5,x,y)
    elif key=='智能学习':
        line(1,6,8,2,15,6,8,10,1,6);line(4,8,4,12,8,14,12,12,12,8)
    elif key=='系统设置':
        line(1,4,5,4);ring(7,4,2);line(9,4,15,4)
        line(1,12,9,12);ring(11,12,2);line(13,12,15,12)
    elif key=="实时画面":
        line(1,2,15,2,15,11,1,11,1,2); line(8,11,8,14); line(4,14,12,14)
    elif key=="快速开始":
        line(9,1,2,9,7,9,6,15,14,6,9,6,9,1)
    elif key=="定点挂机":
        ring(8,8,6); ring(8,8,2)
    elif key=="平台巡逻":
        line(1,13,15,13); line(2,6,14,6); line(10,2,14,6,10,10)
    elif key=="全图巡逻":
        ring(3,12,2); ring(13,4,2); line(5,12,13,12,13,9,3,9,3,4,11,4)
    elif key=="抢怪模式":
        line(2,3,8,8,2,13);line(9,3,15,8,9,13)
    elif "定位" in key:
        ring(8,8,5); line(8,1,8,5); line(8,11,8,15); line(1,8,5,8); line(11,8,15,8)
    elif "按键" in key:
        line(1,3,15,3,15,13,1,13,1,3); line(5,10,11,10)
        for x in (4,8,12): line(x,6,x,7)
    elif "掉落" in key:
        line(2,6,14,6,13,14,3,14,2,6); line(5,6,5,2,11,2,11,6)
    else:
        for y,x in ((4,5),(11,10)) if "进阶" in key else ((4,10),(11,5)):
            line(1,y,x-2,y); ring(x,y,2); line(x+2,y,15,y)
    image = ImageTk.PhotoImage(im.resize((size+round(size/4),size),Image.Resampling.LANCZOS),master=root)
    cache[key, size] = image
    return image


def log_tag(line):
    if any(k in line for k in ("异常退出","崩溃","❌","🚨","失败","Traceback","错误")):
        return "error"
    if any(k in line for k in ("⚠","暂停","超时","长间隔","掉台","警告")):
        return "warning"
    if any(k in line for k in ("开始挂机","连接成功","已保存","已恢复","恢复挂机")):
        return "event"
    return "detail" if "[操作 " in line else "regular"
