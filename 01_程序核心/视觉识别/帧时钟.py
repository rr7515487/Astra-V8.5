"""会话局部帧时钟，实例持有并关闭定时器。"""
import time


class FrameClock:
    """A local Windows waitable timer. No process-wide timer resolution changes."""
    def __init__(self):
        self.handle=None
        try:
            import ctypes as c
            k=c.WinDLL("kernel32",use_last_error=True)
            create=k.CreateWaitableTimerExW
            create.argtypes=[c.c_void_p,c.c_wchar_p,c.c_ulong,c.c_ulong]
            create.restype=c.c_void_p
            self.arm=k.SetWaitableTimer
            self.arm.argtypes=[c.c_void_p,c.POINTER(c.c_longlong),c.c_long,c.c_void_p,c.c_void_p,c.c_int]
            self.wait=k.WaitForSingleObject
            self.wait.argtypes=[c.c_void_p,c.c_ulong]
            self.close=k.CloseHandle
            self.close.argtypes=[c.c_void_p]
            self.due=c.c_longlong()
            self.handle=create(None,None,2,0x100002)
        except (OSError,AttributeError):
            pass

    def sleep(self,dt):
        if dt<=0:return
        if self.handle:
            self.due.value=-max(1,int(dt*10000000))
            if self.arm(self.handle,self.due,0,None,None,False) and self.wait(self.handle,int(dt*1000)+20)==0:
                return
        time.sleep(dt)

    def __enter__(self):return self
    def __exit__(self,*args):
        if self.handle:
            self.close(self.handle)
            self.handle=None
