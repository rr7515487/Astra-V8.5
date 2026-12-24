"""Native layout/focus contract. Only used by --offline-smoke with a sample editor."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import ctypes,sys
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from tkinter import ttk
import 战斗与巡逻.核心运行 as bot
from 界面组件.界面布局 import inside

SIZES=((1180,620),(1366,768),(1480,870))

def noactivate(win):
    win.withdraw()
    win.attributes("-alpha",0)
    win.update_idletasks()
    if sys.platform=="win32":
        u=ctypes.windll.user32
        u.GetParent.restype=ctypes.c_void_p
        h=ctypes.c_void_p(u.GetParent(ctypes.c_void_p(win.winfo_id())))
        if not h:raise AssertionError("cannot keep smoke window non-activating")
        style=u.GetWindowLongW(h,-20)
        u.SetWindowLongW(h,-20,style|0x08000000)  # WS_EX_NOACTIVATE
    win.deiconify()
    win.update()

def tab_order(button,back=False):
    w=button
    values=[]
    seen=set()
    for _ in range(900):
        w=w.tk_focusPrev() if back else w.tk_focusNext()
        if w is button:return values
        if str(w) in seen:raise AssertionError("focus skipped returning to start")
        seen.add(str(w))
        values.append(w)
    raise AssertionError("focus did not return to start")

def box(widget,relative):
    return (widget.winfo_rootx()-relative.winfo_rootx(),widget.winfo_rooty()-relative.winfo_rooty(),
            widget.winfo_width(),widget.winfo_height())

def fits(widget,relative):
    x,y,w,h=box(widget,relative)
    return widget.winfo_viewable() and 0<=x and 0<=y and x+w<=relative.winfo_width() and y+h<=relative.winfo_height()

def check(app):
    root=app.root
    noactivate(root)
    scope=0
    for width,height in SIZES:
        root.geometry(f"{width}x{height}+30+50")
        root.update()
        # Old pages must be visited first to exercise the reported ghost focus bug.
        for n in app.pages:
            app.show_page(n)
            root.update()
        for n,page in app.pages.items():
            app.show_page(n)
            root.update()
            forward=tab_order(app.btn_start)
            backward=tab_order(app.btn_start,back=True)
            assert forward==list(reversed(backward)),(width,n)
            for other in app.pages.values():
                if other is not page:
                    assert not other.winfo_ismapped() and not other.winfo_manager(),(width,n,other)
                    assert not any(inside(w,other) for w in forward),(width,n)
            assert any(inside(w,page) for w in forward),(width,n)
            assert app.btn_rec in forward and app.more_tools in forward and fits(app.btn_rec,root),(width,n)
            for b in (*app._toolbar_primary.winfo_children()[1:],*app._toolbar_tools.winfo_children()):
                assert fits(b,root) and b.winfo_width()>=b.winfo_reqwidth(),(width,n,b.cget("text"),box(b,root))
            scope+=1
        # First view of Quick Start has the three actions, with old detailed
        # controls still reachable but not in the focus order when closed.
        app.show_page("快速开始")
        app._set_quick_details(False)
        root.update()
        controls=(app.q_plan,app.q_ready,app.q_start)
        assert all(fits(widget,app.page_canvas) for widget in controls),(width,tuple(box(x,app.page_canvas) for x in controls))
        assert not any(inside(w,app.q_details) for w in tab_order(app.btn_start)),width
        app.v_dry.set(True);root.update()
        assert "开始预览（不按键）" in app.btn_start.cget("text")
        assert "开始预览（不按键）" in app.q_start.cget("text")
        assert all(fits(b,root) and b.winfo_width()>=b.winfo_reqwidth()
                   for b in (*app._toolbar_primary.winfo_children()[1:],*app._toolbar_tools.winfo_children()))
        app.v_dry.set(False);root.update()
        monitor=next(b for b in app._toolbar_tools.winfo_children() if b.cget("text")=="监控与管理")
        assert monitor in tab_order(app.btn_start)
        print("EDITOR_LAYOUT",width,height,"monitor_px",monitor.winfo_width(),"quick_y",box(app.q_start,app.page_canvas)[1],flush=True)

    app.show_page("快速开始")
    app._quick_show_checklist();root.update()
    assert app.q_details.winfo_viewable() and fits(app.q_check_list,app.page_canvas)
    app.page_canvas.yview_moveto(.25);root.update()
    previous=app.page_canvas.yview()[0]
    app.show_page("共用·基础设定" if "共用·基础设定" in app.pages else "共用·基本设定");root.update()
    app.show_page("快速开始");root.update()
    assert abs(app.page_canvas.yview()[0]-previous)<.03,(previous,app.page_canvas.yview())
    app.page_canvas.yview_moveto(0);root.update()
    assert not fits(app.q_hs_lv,app.page_canvas)
    with patch.object(root,"focus_get",return_value=app.q_hs_lv):
        app._reveal_editor_focus(NS(widget=app.q_hs_lv))
        root.update()
    assert fits(app.q_hs_lv,app.page_canvas),box(app.q_hs_lv,app.page_canvas)
    app._set_quick_details(False);root.update()
    assert not app.q_details.winfo_ismapped()

    app.plans={"示例方案A":{},"示例方案B":{}}
    app.plan="示例方案A"
    app._plan_refresh_combo()
    assert tuple(app.q_plan["values"])==tuple(app.cmb_plan["values"])
    assert app.v_plan.get()=="示例方案A"
    with patch.object(app,"switch_plan") as choose:
        app.q_plan.current(1)
        app.q_plan.event_generate("<<ComboboxSelected>>")
        root.update()
        choose.assert_called_once_with("示例方案B")

    # Confirm the real button wiring without starting game or capture threads.
    app.v_dry.set(True)
    with patch.object(app,"start_preview") as preview,patch.object(app,"_launch_bot") as execute:
        app.btn_start.invoke()
        app.q_start.invoke()
        assert preview.call_count==2 and not execute.called and app.bot_obj is None
    app.v_dry.set(False)
    app.player_det=Mock()
    app.vars["HOME_PLATFORM"][0].set(app.md.platforms[0].id)
    app.vars["MODE"][0].set("fixed")
    app.vars["START_COUNTDOWN"][0].set(0)
    with patch.object(app,"_connection_valid",return_value=True),patch.object(app,"save_config",return_value=getattr(app,"_applied80",{})),\
            patch.object(app,"_launch_bot") as execute,patch.object(bot,"REMOTE_HOST",""),\
            patch("视觉识别.小地图识别.Grabber",return_value=Mock(resolve=Mock(return_value=None))),\
            patch.object(bot,"elevation_status",return_value=(False,False)),patch.object(app,"start_preview") as preview:
        # Sample disables _tick, so consume the worker callback on the UI thread.
        import queue
        def sample_warning(title, text, **kwargs):
            assert title == "需确认" and kwargs.get("default") == "no"
            assert set(text.splitlines()) <= {"游戏画面尚未更新", "定位待确认，请检查小地图", "", "仍要启动吗？"}
            return True  # _launch_bot is a Mock in this block only.
        with patch.object(app, "ui_q", queue.Queue()), patch("配置与维护.启动检查.messagebox.askyesno", side_effect=sample_warning):
            for index, button in enumerate((app.btn_start, app.q_start), 1):
                button.invoke()
                assert app._checking85 is not None
                app.ui_q.get(timeout=5)()
                assert app._checking85 is None and execute.call_count == index
        assert execute.call_count==2 and not preview.called and app.bot_obj is None
    with patch.object(app,"_launch_bot") as execute:
        app._countdown(3)
        assert all("取消开始" in b.cget("text") for b in (app.btn_start,app.q_start))
        app.v_dry.set(True)
        assert app._cd_job is None and not execute.called
        assert all("开始预览（不按键）" in b.cget("text") for b in (app.btn_start,app.q_start))
        app.v_dry.set(False)
        assert all("开始挂机" in b.cget("text") for b in (app.btn_start,app.q_start))
    root.withdraw()
    print(f"EDITOR_UI_CONTRACT {scope} page×size pairs forward/reverse; current focus scrolling, page position restored, plan/checklist, 2 real button paths per mode (mocked), countdown cancellation PASS",flush=True)
