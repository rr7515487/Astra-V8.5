
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from 离线验证.界面回归 import Preview,bot,Mock,patch,tk,sys,Path,time
import 界面组件.桌面工具 as d,tempfile
with tempfile.TemporaryDirectory() as td,patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch("socket.socket.connect",side_effect=AssertionError("offline")),patch.object(bot.Keyboard,"_send",side_effect=AssertionError("offline")),patch("配置与维护.数据补写.retry",return_value=0),patch("tkinter.messagebox.showerror",side_effect=AssertionError("error")),patch("tkinter.messagebox.showwarning",side_effect=AssertionError("warning")):
 root=tk.Tk();root.withdraw();root.attributes('-alpha',0)
 errors=[];root.report_callback_exception=lambda *x:errors.append(repr(x[1]))
 a=Preview(root);a.tools24=d.Tools(a,td);tool=a.tools24
 tool.win=None
 def pump(t):
    end=time.monotonic()+t
    while time.monotonic()<end:root.update();time.sleep(.01)
    assert not errors,errors
 def find(w,cls):
    if isinstance(w,cls):yield w
    for x in w.winfo_children():yield from find(x,cls)
 def button(i,title):next(x for x in find(tool.pages[i][0],d.ttk.Button) if x.cget('text')==title).invoke()
 key=d.context(a)[2]
 assert key=='101030112'
 a.full_patrol_routes[key]=[1,2];a.full_patrol_dwells[key]=[30,12];a._full_route_refresh()
 a.full_patrol_routes[key]=[2,1];a.full_patrol_dwells[key]=[12,30];a._full_route_refresh()
 d.track(a,-1);assert a.full_patrol_routes[key]==[1,2] and a.full_patrol_dwells[key]==[30,12]
 d.track(a,1);assert a.full_patrol_dwells[key]==[12,30]
 tool.record(True);old=d.snapshot(a);a.vars['SPEED_PCT'][0].set(109);tool.record(True)
 folder=Path(td);(_layout.locate(folder/'经验分段.csv')).write_text('2026-12-14 11:12:13,A,123,test,mode,60,900,2\n',encoding='utf8')
 (_layout.locate(folder/'运行分析')).mkdir();(_layout.locate(folder/'运行分析/20261216_034125_000000.jsonl')).write_text('{"t":1,"event":"定位"}\n{"t":2,"event":"走动"}',encoding='utf8')
 assert len(d.history(folder))==3
 assert d.index_maps(Path.cwd(),[(key+'.json','')])[key+'.json'][1]
 tool.show(0);tool.win.attributes('-alpha',0);pump(.5)
 for i in range(5):
    tool.show(i);pump(.4)
    if i in (0,1,3,4):
        tree=next(find(tool.pages[i][0],d.ttk.Treeview));print(i,len(tree.get_children()))
        assert tree.get_children()
    if i==0:button(i,'收藏 / 取消');assert tool.store.data['stars']
    if i==1:
        tree.selection_set('1');button(i,'应用选中草稿');pump(.2);assert d.snapshot(a)==old
        button(i,'保存地图参数');button(i,'恢复地图参数');pump(.3)
    if i==4:button(i,'逐条播放');pump(.6);button(i,'暂停')
 tool.win.destroy();pump(.1);root.destroy()
 assert 'PySide6' not in sys.modules
 print('native 24 OK')
