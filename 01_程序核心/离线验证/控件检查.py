"""Hidden, offline Tk UI contract tests. All writes use an isolated temporary config."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout


import copy

import os

import sys

import tempfile

from contextlib import ExitStack

from pathlib import Path

from unittest.mock import Mock, patch

from tkinter import ttk

import tkinter as tk



from 离线验证.界面回归 import Preview, bot

import 主窗口与设置.主窗口 as app

import 配置与维护.配置存储 as astra_store



def descendants(w):

    for child in w.winfo_children():

        yield child

        yield from descendants(child)



class UI(Preview):

    save_config=app.App.save_config

    def log(self,msg):

        self.log_q.put(msg)

    def _start_hotkeys(self):

        pass



def check():

    with tempfile.TemporaryDirectory() as td, ExitStack() as stack:

        sandbox=Path(td)

        config=_layout.locate(sandbox/'config.json')

        stack.enter_context(patch.object(app,'CONFIG_PATH',str(config)))

        stack.enter_context(patch.object(app,'ensure_defaults',return_value=None))

        stack.enter_context(patch('配置与维护.数据补写.retry',return_value=0))

        stack.enter_context(patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}))

        stack.enter_context(patch('socket.socket.connect',side_effect=AssertionError('network disabled')))

        stack.enter_context(patch.object(bot.Keyboard,'_send',side_effect=AssertionError('keyboard disabled')))

        stack.enter_context(patch('tkinter.messagebox.showerror',side_effect=AssertionError('unexpected UI error')))

        root=tk.Tk()

        root.withdraw()

        errors=[]

        root.report_callback_exception=lambda *x:errors.append(str(x[1]))

        a=UI(root)

        root.update()

        for page in a.pages:

            a.show_page(page)

            root.update()

            assert a.pages[page].winfo_exists(),page

        a.show_home()

        nodes=list(descendants(root))

        binds={}

        for w in nodes:

            if w.winfo_class() not in ('TEntry','TSpinbox','TCombobox','TCheckbutton','TRadiobutton','TScale','Spinbox','Scale','Entry','Checkbutton','Radiobutton'):

                continue

            options=w.keys()

            name=next((str(w.cget(k)) for k in ('textvariable','variable') if k in options and str(w.cget(k))), '')

            if name:binds.setdefault(name,[]).append(w)

        buttons=[w for w in nodes if isinstance(w,(ttk.Button,tk.Button))]

        bound_buttons=[w for w in buttons if str(w.cget('command')).strip()]

        print('BUTTON_INVENTORY',len(buttons),'bound',len(bound_buttons),flush=True)



        dynamic = {btn for _,btn in a.q_checks}

        assert len(buttons)>=40 and (set(buttons)-set(bound_buttons))<=dynamic  # 已访问快速开始会预先绑定部分动作

        a._quick_next=0

        a._quick_update()

        active=[btn for _,btn in a.q_checks if btn.grid_info()]

        assert active and all(str(btn.cget('command')) for btn in active)

        with patch.object(a,'show_page') as opened:

            for btn in active:btn.invoke()

            destinations=[args[0] for args,_ in opened.call_args_list]

        assert '共用·基本设定' in destinations and '共用·人物定位' in destinations

        assert all(destination in a.pages for destination in destinations)

        print('DYNAMIC_QUICK_BUTTONS',len(dynamic),'active actions:',destinations,flush=True)

        baseline=a.collect_config()

        assert all(k in baseline for k in a.vars)

        counters={}

        mutated={}

        text_roundtrips=0

        for k,(v,kind) in a.vars.items():

            if str(v) in binds:

                counters[kind]=counters.get(kind,0)+1

            old=v.get()

            if kind=='bool':

                value=not old

            elif kind in ('int','float','optint'):

                value=(float(old)+0.125 if kind=='float' else int(float(old or 0))+1)

            elif kind=='str':

                options=[str(option) for w in binds.get(str(v),[]) if 'values' in w.keys()

                         for option in w['values'] if str(option).strip() and str(option)!=str(old)]

                value=options[0] if options else "__offline_fixture__"

                if k=='MAP_JSON':value="地图数据/101030111.json"

                text_roundtrips+=1

            else:

                continue

            if k in ('TAG_DX','TAG_DY') and abs(value)>80:

                value=0

            v.set(value)

            try:

                w=a.collect_config()[k]

                assert w==(value.strip() if kind=='str' else value),(k,kind)

            finally:

                v.set(old)

            if kind!='str':mutated[k]=value

        runtime=copy.deepcopy(baseline)

        runtime.update(mutated)

        runtime.update(MODE='fixed',RUN_MODE='本机',REMOTE_HOST='')

        a.apply_config(runtime)

        legacy={"ATTACK_RANGE_X","ATTACK_RANGE_UP","ATTACK_RANGE_DOWN","ATTACK_RANGE_Y","ATTACK_MIN_MOBS",

                "ATTACK_DIRECTIONAL","ATTACK_INTERVAL","ATTACK_STUN","SKILL2_INTERVAL"}

        missing=[k for k,v in mutated.items() if k not in legacy and getattr(bot,k,None)!=v]

        assert not missing,missing

        assert "简易设定（已停用）" in a._sk_ed["fixed"]["sf"].cget("text")

        assert not a._sk_ed["fixed"]["sf"].winfo_manager()

        a.apply_config(baseline)

        print('CONFIG_FIELDS',len(a.vars),'numeric_boolean_roundtrip',len(mutated),

              'runtime_direct_numeric_bool',len(mutated.keys()-legacy),'legacy_derived_from_active_skills',len(legacy),

              'text_roundtrip',text_roundtrips,'widget_bindings',counters,flush=True)

        mode=a.vars['MODE'][0]

        by_label={str(w.cget('text')):w for w in nodes if isinstance(w,ttk.Radiobutton)}

        for label,want in (('定点挂机','fixed'),('平台巡逻','platform'),('⚔  抢怪模式','grab')):

            if label not in by_label:continue

            by_label[label].invoke()

            assert mode.get()==want,(label,mode.get())

        for w in [w for w in nodes if isinstance(w,ttk.Combobox)

                  and '选择职业'==str(w.get())]:

            index=next(i for i,v in enumerate(w['values']) if '龙骑士' in v)

            w.current(index);w.event_generate('<<ComboboxSelected>>');root.update()

        assert any(s.get('cn_id')==1311006 for batch in a.skills_by.values() for s in batch)

        before={m:len(v) for m,v in a.skills_by.items()}

        for w in [w for w in nodes if isinstance(w,ttk.Combobox)

                  and '选择职业'==str(w.get())]:

            index=next(i for i,v in enumerate(w['values']) if '龙骑士' in v)

            w.current(index);w.event_generate('<<ComboboxSelected>>');root.update()

        assert before=={m:len(v) for m,v in a.skills_by.items()}

        names={fn:label for fn,label in a._maps_cache}

        for fn in ('000030000.json','000040000.json','001000000.json'):

            assert fn in names and fn[:-5] in names[fn] and names[fn][0] not in '0123456789'

        a._select_map_file('101030112.json')

        assert str(a.md.id)=='101030112'

        assert a.save_config(quiet=True) is not None

        saved=astra_store.read(config)

        assert saved['MODE']==mode.get() and len(saved.get('SKILLS',[]))==before['fixed']

        saved_keys=set(saved)

        assert set(a.vars)<=saved_keys

        a._apply_loaded(copy.deepcopy(saved))

        assert len(a.skills_by['fixed'])==before['fixed']



        with patch.object(a,'recorder',Mock(on=False)) as rec:

            a.btn_rec.invoke()

            assert rec.toggle.call_count==1

        a.mode='preview'

        a.v_dry.set(True)

        a.btn_start.state(['!disabled'])

        with patch.object(a,'start_preview') as preview:

            a.btn_start.invoke()

            assert preview.called and a.mode=='preview'

        a.v_dry.set(False)

        from types import SimpleNamespace

        motion=SimpleNamespace(paused=False)

        def toggle_pause():

            motion.paused=not motion.paused

        motion.toggle_pause=toggle_pause

        a.bot_obj=SimpleNamespace(motion=motion)

        a.mode='bot'

        a.btn_pause.state(['!disabled'])

        a.btn_pause.invoke(); assert motion.paused

        a.btn_pause.invoke(); assert not motion.paused

        bot.STOP_EVENT.clear()

        a.btn_stop.state(['!disabled'])

        a.btn_stop.invoke(); assert bot.STOP_EVENT.is_set()

        bot.STOP_EVENT.clear()

        a.mode='idle'

        a.bot_obj=None

        print('SAFE_UI_ACTIONS',f'{len(a.pages)} pages + mode radios, preset choices and duplicate rejection, Chinese map chooser, save+reload, dry start, pause/resume, stop, recorder callback',flush=True)

        print('LIMITS','Button registration is not a functional test; destructive/remote commands are not invoked',flush=True)

        root.destroy()

        assert not errors,errors



if __name__=='__main__':

    check()

