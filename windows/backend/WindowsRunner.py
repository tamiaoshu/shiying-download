"""Windows任务入口：复用原平台路由，以停止标记协作取消并清理所有子进程。"""
import _thread, importlib.util, json, os, sys, threading, time
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor')]
import WindowsEngine
sys.modules['douk_engine']=WindowsEngine
# 原Runner按文件载入download.py；Windows包内该文件为WindowsEngine。

def cancellation_watch():
    marker=os.environ.get('SHIYING_CANCEL_FILE')
    if not marker:return
    while True:
        if Path(marker).exists():
            import psutil
            # 先终止本任务的外部组件，使主线程的阻塞等待也能及时返回。
            for child in reversed(psutil.Process().children(recursive=True)):
                try:child.kill()
                except psutil.Error:pass
            _thread.interrupt_main()
            return
        time.sleep(.1)

threading.Thread(target=cancellation_watch,daemon=True).start()
import runpy
runpy.run_path(str(ROOT/'Runner.py'),run_name='__main__')
