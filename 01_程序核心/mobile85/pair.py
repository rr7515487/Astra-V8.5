"""Local-only pairing for the verified Tailscale Serve target."""
import json
import subprocess
import tkinter as tk
from tkinter import messagebox
import time

from mobile85.gateway import issue, offer45, local45, revoke, devices, audit_permission, recent_audit


def address():
    cfg = json.loads(subprocess.check_output(['tailscale','serve','status','--json'],timeout=3,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
    hosts = [name for name,web in cfg.get('Web',{}).items()
             if name.endswith('.ts.net:8443') and web['Handlers']['/'].get('Proxy')=='http://127.0.0.1:18785']
    if json.dumps(cfg).count("18785") != 1 or len(hosts)!=1 or not cfg['TCP']['8443'].get('HTTPS') or any(cfg.get('AllowFunnel',{}).values()):
        raise ValueError('需要私网 HTTPS')
    return hosts[0]


def qr(url):
    import cv2
    from PIL import Image
    matrix = cv2.QRCodeEncoder_create().encode(url)
    image = Image.fromarray(cv2.copyMakeBorder(matrix,4,4,4,4,cv2.BORDER_CONSTANT,value=255))
    return image.resize((image.width*7,image.height*7),Image.Resampling.NEAREST)


class Preview:
    def __init__(self, owner):
        self.owner = owner
        self.batch = None
        self.bridge = None
        self.device = None
        self.until = self.sim_end = 0

    def cancel(self):
        if self.bridge:
            self.bridge.signal.with_suffix('.demo').unlink(missing_ok=True)
        if self.batch:
            try:
                audit_permission(self.device,self.batch,'revoke')
            except Exception:
                # Never leave an active display file just because the ledger is unavailable.
                self.bridge = self.device = self.batch = None
                self.until = self.sim_end = 0
                raise OSError('已移除展示，撤销记录写入失败')
            self.batch = None
        self.bridge = self.device = None
        self.until = self.sim_end = 0

    def grant(self, device):
        import secrets
        bridge = getattr(self.owner, 'bridge', None)
        if not bridge or bridge.stop.is_set() or not device.startswith('device-') or device not in dict(devices()):
            raise ValueError('需要已上线的主程序和有效扫码设备')
        self.cancel()
        path = bridge.signal.with_suffix('.demo')
        tmp = path.with_suffix('.pending')
        until = time.monotonic()+300
        tmp.write_text(json.dumps(dict(device=device,until=until,id=secrets.token_hex(8))), 'utf8')
        tmp.replace(path)
        self.bridge, self.device, self.until = bridge, device, until


    def permit_simulation(self, device):
        """Change display metadata only. This never grants desktop execution."""
        import secrets
        now = time.monotonic()
        if (not self.bridge or self.bridge is not getattr(self.owner, 'bridge', None)
                or self.bridge.stop.is_set() or self.device != device
                or now >= self.until or device not in dict(devices())):
            raise ValueError('请重新选择并授权演示设备')
        path = self.bridge.signal.with_suffix('.demo')
        row = json.loads(path.read_text('utf8'))
        if row['device'] != device or row['until'] != self.until:
            raise ValueError('设备已变化')
        end = min(now + 60, self.until)
        row.update(sim_id=secrets.token_hex(8), sim_end=end)
        tmp = path.with_suffix('.pending')
        tmp.write_text(json.dumps(row), 'utf8')
        audit_permission(device,row['sim_id'],'grant')
        try:
            tmp.replace(path)
        except OSError:
            audit_permission(device,row['sim_id'],'revoke')
            raise
        self.batch = row['sim_id']
        self.sim_end = end


def main(parent=None, owner=None):
    from PIL import ImageTk
    if parent is not None:
        previous = getattr(parent, '_phone41', None)
        if previous and previous.winfo_exists():
            previous.deiconify()
            previous.lift()
            return previous
        root = parent._phone41 = tk.Toplevel(parent)
        root.transient(parent)
    else:
        root = tk.Tk()
    preview = Preview(owner)
    root.title('Astra V8.5 · 手机配对与权限')
    root.configure(padx=22,pady=16)
    tk.Label(root,text='手机网页输入六位码或扫码，核对编号后在此批准。\n仅查看 · 信任 30 天 · 请勿分享配对码。').pack()
    from mobile85.lifecycle import enabled, save, folder
    try:
        last = (folder() / "readonly-status.txt").read_text("utf8")[:120]
        tk.Label(root,text="最近记录 · " + last).pack()
    except (OSError, KeyError, UnicodeError):
        pass
    auto = tk.BooleanVar(master=root,value=enabled())
    def change():
        try:
            save(auto.get())
        except OSError:
            auto.set(enabled())
            messagebox.showerror('保存失败','请检查本机用户目录权限')
    tk.Checkbutton(root,text='随主程序启动手机服务（下次启动生效）',
                   variable=auto,command=change).pack()
    import queue
    import threading
    popup = tk.Toplevel(root)
    popup.withdraw()
    popup.transient(root)
    popup.title('扫码配对 · 请勿分享')
    offer = label = None
    pin = tk.Label(popup,font=('Consolas',24,'bold'))
    pin.pack(padx=12,pady=5)
    def discard():
        nonlocal offer,deadline,label
        if offer:
            try:
                local45(offer,'cancel')
            except Exception:
                status.configure(text='取消失败，请重试或等待到期')
                return False
        offer=label=None
        deadline=0
        popup.withdraw()
        panel.configure(image='')
        panel.image=None
        pin.configure(text='')
        approve.pack_forget()
        return True
    def reject():
        if discard():
            status.configure(text='已取消本次配对')
    def allow_read():
        if not offer or not label or time.monotonic()>=deadline:
            return
        try:
            if local45(offer,'approve',label):
                approve.pack_forget()
                pin.configure(text='等待手机完成连接')
                return
        except Exception:
            pass
        status.configure(text='未批准，请核对有效期与本地存储')
    popup.protocol('WM_DELETE_WINDOW',reject)
    approve=tk.Button(popup,text='编号一致，允许只读 30 天',command=allow_read)
    tk.Button(popup,text='拒绝或取消配对',command=reject).pack(side='bottom',pady=8)
    tk.Label(popup,text='在手机网页输入六位码，或用网页相机扫描。').pack()
    panel = tk.Label(popup)
    panel.pack()
    status = tk.Label(root,text='点击生成二维码，或撤销所有授权')
    status.pack()
    deadline = 0
    generation = 0
    def generate():
        nonlocal deadline, generation
        if not discard():return
        generation += 1
        current = generation
        deadline = 0
        popup.withdraw()
        generate_button.configure(state='disabled')
        status.configure(text='正在检查私网…')
        result = queue.Queue()
        def work():
            try:
                result.put(address())
            except Exception:
                result.put(None)
        def finish():
            nonlocal deadline,offer
            if current != generation:
                return
            if result.empty():
                root.after(60,finish)
                return
            generate_button.configure(state='normal')
            try:
                host = result.get_nowait()
                if not host:
                    raise ValueError()
                offer,code,digits = offer45(host)
                pin.configure(text=digits[:3]+' '+digits[3:])
                image = ImageTk.PhotoImage(qr('https://'+host+'/#pair='+code),master=root)
                panel.configure(image=image)
                panel.image = image
                popup.deiconify()
                popup.lift()
                deadline = time.monotonic()+120
                tick_text()
            except Exception:
                discard()
                status.configure(text='生成失败，请检查 Tailscale Serve 与运行环境')
        threading.Thread(target=work,daemon=True).start()
        root.after(60,finish)
    def drop_trust(kind=None):
        warning = False
        if kind is None or kind==preview.device:
            try:
                preview.cancel()
            except OSError:
                warning = True
        # A failed audit must not prevent removing browser trust.
        revoke(kind)
        if warning:
            messagebox.showwarning('查看权限已撤销','模拟许可清理或审计异常，请检查存储。',parent=root)
        if parent is not None and not preview.device:
            note.configure(text='只读 · 未开启演示')
    def clear():
        nonlocal deadline, generation
        generation += 1
        generate_button.configure(state="normal")
        try:
            drop_trust()
        except Exception:
            return messagebox.showerror('撤销未完成','请重试')
        discard()
        status.configure(text='已撤销手机授权及未使用的二维码')
    def tick_text():
        nonlocal label
        if not deadline:return
        left=int(deadline-time.monotonic())
        if left<=0:
            if discard():status.configure(text='配对已到期，请重新生成')
            return
        try:
            row=local45(offer)
        except Exception:
            status.configure(text='无法读取配对请求，请检查存储')
            return
        if not row:
            if discard():
                refresh()
                status.configure(text='本次配对已结束，请在设备列表核对')
            return
        if row[0] and not row[1] and row[0]!=label:
            label=row[0]
            panel.configure(image='')
            panel.image=None
            pin.configure(text='核对 '+label)
            approve.pack(padx=12,pady=8)
            popup.lift()
        status.configure(text=f'只读配对 · 剩余 {left} 秒')
    listing=tk.Listbox(root,width=50,height=4,exportselection=False)
    ids=[]
    def refresh():
        try:
            rows=devices()
        except Exception:
            status.configure(text='读取失败，请稍后刷新')
            return
        ids.clear()
        listing.delete(0,tk.END)
        for kind,until in rows:
            ids.append(kind)
            label=kind[7:] if kind!='device' else '原有设备'
            listing.insert(tk.END,label+'  ·  '+time.strftime('%Y-%m-%d %H:%M',time.localtime(until))+' 到期')
    def remove():
        index=listing.curselection()
        if not index:
            return status.configure(text='请先选择需要撤销的设备')
        try:
            drop_trust(ids[index[0]])
            refresh()
            status.configure(text='已撤销选中授权')
        except Exception:
            messagebox.showerror('撤销未完成','请重试')
    def disable_live():
        bridge=getattr(owner,'bridge',None)
        from mobile85.gateway import revoke_control
        if bridge:
            bridge.live=None
        try:
            revoke_control()
        except Exception:
            messagebox.showerror('撤销未保存','请重试，持久授权可能在下次启动时恢复。',parent=root)
            return False
        if parent is not None:
            live_note.configure(text='实际控制已收回')
        return True
    def enable_live():
        from mobile85.bridge import LiveControl
        from mobile85.lifecycle import private_host
        sel=listing.curselection()
        bridge=getattr(owner,'bridge',None)
        if not sel or not bridge or bridge.stop.is_set():
            return live_note.configure(text='请先连接服务并选中可信设备')
        device=ids[sel[0]]
        if not messagebox.askokcancel('实际控制授权',device[7:]+' 可启动、暂停、继续和停止当前方案，最长 30 天，随配对到期。替换旧授权，关闭窗口及重启仍有效。确认授权？',parent=root):
            return
        try:
            private_host()
            preview.cancel()
            bridge.live=LiveControl(device)
        except Exception:
            messagebox.showerror('未更换授权','请检查 HTTPS 私网及设备列表，原授权不变。',parent=root)
    def cancel():
        disable_live()
        try:
            preview.cancel()
            note.configure(text='只读 · 未开启演示')
        except OSError:
            note.configure(text='撤销或审计异常，请检查设备和本地存储')
    def allow():
        sel = listing.curselection()
        if not sel:
            return note.configure(text='请先选择一台扫码设备')
        device = ids[sel[0]]
        if not messagebox.askokcancel('模拟授权', '允许 '+device[7:]+' 演示 5 分钟？将替换原演示设备。不会操作电脑。', parent=root):
            return
        try:
            if not disable_live():return
            preview.grant(device)
            update_note()
        except Exception:
            note.configure(text='请检查只读服务与扫码设备状态')
    def permit():
        sel = listing.curselection()
        if not sel or ids[sel[0]] != preview.device:
            return note.configure(text='请先授权选中设备展示模拟栏')
        device = preview.device
        if messagebox.askokcancel('仅模拟', '允许 '+device[7:]+' 模拟四项操作，最长 60 秒？电脑不执行。',parent=root):
            try:
                preview.permit_simulation(device)
                update_note()
            except Exception:
                note.configure(text='未签发新许可，请核对设备、磁盘空间与数据库')
    def update_note():
        if preview.device:
            left = int(preview.until-time.monotonic())
            try:
                valid = (left>0 and preview.bridge is getattr(owner,'bridge',None)
                         and preview.device in dict(devices()))
            except Exception:
                valid = False
            if not valid:
                cancel()
            else:
                remaining = max(0,int(preview.sim_end-time.monotonic()))
                note.configure(text=f'{preview.device[7:]} · 展示 {left} 秒 · 模拟许可 {remaining} 秒')
    def tick():
        update_note()
        live=getattr(getattr(owner,'bridge',None),'live',None)
        if parent is not None and live:
            live_note.configure(text='实际控制 · '+live.device[7:]+' · '+time.strftime('%m-%d %H:%M 到期',time.localtime(live.expires)))
        elif parent is not None and live_note['text'].startswith('实际控制 ·'):
            live_note.configure(text='实际控制已收回')
        tick_text()
        root.after(1000,tick)
    generate_button = tk.Button(root,text='生成配对二维码',command=generate,width=26)
    generate_button.pack(pady=2)
    tk.Button(root,text='生成六位配对码',command=generate,width=26).pack(pady=2)
    tk.Button(root,text='撤销全部授权与二维码',command=lambda: (clear(),refresh()),width=26).pack()
    tk.Label(root,text='可信浏览器 · 对照手机设备页编号').pack()
    listing.pack()
    tk.Button(root,text='刷新设备列表',command=refresh).pack()
    tk.Button(root,text='撤销选中设备',command=remove).pack()
    if parent is not None:
        tk.Label(root,text='控制栏演示 · 仅本页模拟，不执行挂机操作').pack(pady=(8,0))
        note = tk.Label(root,text='只读 · 未开启演示')
        note.pack()
        bar = tk.Frame(root)
        bar.pack()
        tk.Button(bar,text='授权选中设备演示',command=allow).pack(side='left')
        tk.Button(bar,text='允许模拟操作',command=permit).pack(side='left')
        tk.Button(bar,text='电脑接管 · 取消演示',command=cancel).pack(side='left')
        def show_receipts():
            try:
                rows = recent_audit()
            except Exception:
                return messagebox.showerror('无法读取演练记录','请检查本地数据库',parent=root)
            window = tk.Toplevel(root)
            window.title('模拟审计 · 最近 80 条 · 不执行实际操作')
            tk.Label(window,text='最多 4096 条 · 写入时清理 30 天前旧记录，至少保留最近 1001 条').pack()
            log = tk.Listbox(window,width=70,height=16)
            log.pack(fill='both',expand=True)
            labels = dict(grant='授予模拟许可',revoke='撤销许可',start='模拟启动',pause='模拟暂停',
                          resume='模拟继续',stop='模拟停止',running='运行中',paused='已暂停',stopped='已停止')
            for number,stamp,device,event,result in rows:
                when=time.strftime('%m-%d %H:%M:%S',time.localtime(stamp))
                log.insert(tk.END,f'#{number}   {when}   {device[7:]}   {labels.get(event,event)}   {labels.get(result,"")}')
            if not rows:
                log.insert(tk.END,'尚无模拟记录')
        tk.Button(root,text='查看电脑端模拟审计与回执',command=show_receipts).pack()
        live_note=tk.Label(root,text='控制授权独立保存 · 关闭窗口不撤销')
        live_note.pack()
        real=tk.Frame(root)
        real.pack()
        tk.Button(real,text='授权实际控制 30 天',command=enable_live).pack(side='left')
        tk.Button(real,text='立即收回控制',command=disable_live).pack(side='left')
        def leave():
            try:
                preview.cancel()
            except OSError:
                status.configure(text='演示撤销异常，请重试')
                return
            if not preview.device and discard():
                root.destroy()
        root.protocol('WM_DELETE_WINDOW',leave)
    else:
        root.protocol('WM_DELETE_WINDOW',lambda: discard() and root.destroy())
    refresh()
    tick()
    if parent is None:
        root.mainloop()
    return root


if __name__=='__main__':
    main()
