"""短时交互反馈，全部在 Tk 主线程执行。"""
import tkinter as tk
from 界面组件.界面公共组件 import C

def _layer_image(name, width, height, bg, fg, focus):
    from PIL import Image, ImageDraw
    im = Image.new("RGB",(width*4,height*4),C["bg"])
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((1,1,width*4-2,height*4-2),radius=24,fill=bg,
                        outline=C["cyan"] if focus else bg,width=5)
    def coords(*v):
        return tuple(round(4*(x+(7 if i%2==0 else height/2-8))) for i,x in enumerate(v))
    def line(*v):
        d.line(coords(*v),fill=fg,width=5,joint="curve")
    if name == "怪物":
        line(2,2,5,5,11,5,14,2,14,9,11,13,5,13,2,9,2,2)
        line(5,8,6,9)
        line(11,8,10,9)
    elif name == "梯子":
        for x in (4,12):
            line(x,1,x,15)
        for y in (3,8,13):
            line(4,y,12,y)
    elif name == "平台边界":
        line(1,4,1,12)
        line(15,4,15,12)
        line(1,8,15,8)
        line(4,11,12,11)
    elif name == "攻击范围":
        d.ellipse(coords(2,2,14,14),outline=fg,width=5)
        line(8,0,8,5)
        line(8,11,8,16)
        line(0,8,5,8)
        line(11,8,16,8)
    elif name == "掉落物":
        line(8,1,14,4,14,12,8,15,2,12,2,4,8,1)
        line(2,4,8,7,14,4)
        line(8,7,8,15)
    else:
        d.rounded_rectangle(coords(1,2,15,14),radius=7,outline=fg,width=5)
        line(10,2,10,14)
    return im.resize((width,height),Image.Resampling.LANCZOS)


def switch(parent, text, var):
    from PIL import ImageTk
    bar = tk.Frame(parent,bg=C["bg"],cursor="hand2")
    cv = tk.Canvas(bar,width=1,height=28,bg=C["bg"],highlightthickness=0,takefocus=1)
    cv.pack()
    label = tk.Label(bar,text=text,bd=0,padx=0,pady=0,font=("Microsoft YaHei UI",9))
    label.place(x=27,rely=.5,anchor="w")
    cache = {}
    bar.hover = bar.pressed = bar.focused = False
    def paint(*_):
        if not bar.winfo_exists():
            return
        on = bool(var.get())
        bg = ((C["blue"] if bar.pressed else C["btn_hi"] if bar.hover else C["selected"]) if on
              else C["btn"] if bar.pressed else C["card"] if bar.hover else C["bg"])
        fg = (C["fg"] if bar.pressed else C["link"]) if on else C["fg"] if bar.hover else C["muted"]
        w,h = 36+label.winfo_reqwidth(),max(28,label.winfo_reqheight()+8)
        key = (w,h,bg,fg,bar.focused)
        if key not in cache:
            cache[key] = ImageTk.PhotoImage(_layer_image(text,*key),master=bar)
        cv.configure(width=w,height=h)
        cv.delete("all")
        cv.create_image(0,0,image=cache[key],anchor="nw")
        label.config(bg=bg,fg=fg)
    def toggle(event):
        var.set(not var.get())
        return "break"
    def flag(attr,state):
        def update(event):
            setattr(bar,attr,state)
            paint()
        return update
    def release(event):
        pressed = bar.pressed
        bar.pressed = False
        if pressed and 0<=event.x_root-bar.winfo_rootx()<bar.winfo_width() and 0<=event.y_root-bar.winfo_rooty()<bar.winfo_height():
            toggle(event)
        else:
            paint()
    for widget in (label,cv):
        widget.bind("<Enter>",flag("hover",True))
        widget.bind("<Leave>",flag("hover",False))
        widget.bind("<ButtonPress-1>",flag("pressed",True))
        widget.bind("<ButtonRelease-1>",release)
    cv.bind("<space>",toggle)
    cv.bind("<Return>",toggle)
    cv.bind("<FocusIn>",flag("focused",True))
    cv.bind("<FocusOut>",flag("focused",False))
    token = var.trace_add("write",paint)
    bar.bind("<Destroy>",lambda e:var.trace_remove("write",token))
    bar.repaint = paint
    paint()
    return bar


def toast(root,msg):
    old = getattr(root,"toast",None)
    if old:
        old.destroy()
    tag = root.toast = tk.Label(root,text=msg,bg=C["blue"],fg="white",padx=20,pady=9)
    def slide(i):
        tag.place(relx=.5,y=64-int(15*(1-i/8)**3),anchor="n")
        if i<8:
            tag.after(16,slide,i+1)
        else:
            tag.after(1500,tag.destroy)
    slide(0)
