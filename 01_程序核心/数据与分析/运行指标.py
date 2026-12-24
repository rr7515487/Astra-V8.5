"""与 Tk 独立的资源采样和历史记录。"""
import threading, subprocess, os
from collections import deque

class Resources:
    def __init__(self):
        self.stop = threading.Event()
        self.values = {}
        self.history = deque(maxlen=7200)
        self.worker85 = threading.Thread(target=self.run,daemon=True,name="Astra资源")
        self.worker85.start()

    def run(self):
        try:
            import psutil
            proc = psutil.Process()
            proc.cpu_percent()
        except ImportError:
            proc = None
        retry=0
        while not self.stop.wait(2):
            try:
                values = {"线程数":proc.num_threads(), "内存 MB":round(proc.memory_info().rss/1048576,1),
                          "进程 CPU %":round(proc.cpu_percent()/(psutil.cpu_count() or 1),1)} if proc else {}
                if retry>0:retry-=1
                else:
                    try:
                        result = subprocess.check_output([os.path.join(os.environ["SystemRoot"],"System32","nvidia-smi.exe"),"--query-gpu=utilization.gpu,memory.used","--format=csv,noheader,nounits"],
                            creationflags=subprocess.CREATE_NO_WINDOW,timeout=1,stderr=subprocess.DEVNULL)
                        gpu,used = map(int,result.splitlines()[0].split(b","))
                        values["整卡显存 MB"]=used
                        values["整卡 GPU %"] = gpu
                    except (OSError,ValueError,KeyError,IndexError,subprocess.SubprocessError):
                        retry=15
                self.values = values
            except Exception:
                continue
