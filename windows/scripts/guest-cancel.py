import json,os,subprocess,sys,tempfile,time
from pathlib import Path
root=Path(__file__).resolve().parent
python=root/'runtime/python/python.exe';runner=root/'runtime/backend/WindowsRunner.py'
support=root/'cancel-data';support.mkdir(exist_ok=True)
marker=support/'stop';marker.unlink(missing_ok=True)
env={**os.environ,'SHIYING_TOOLS':str(root/'runtime/tools'),'SHIYING_SUPPORT':str(support),'SHIYING_CANCEL_FILE':str(marker),'SHIYING_TIKTOK':str(root/'runtime/tools/tiktok_crawler.exe'),'PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8'}
request={'text':'https://www.tiktok.com/@patroxofficial/video/6742501081818877190','output':str(root/'cancel-videos'),'use_browser':'false'}
p=subprocess.Popen([str(python),str(runner)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env=env)
p.stdin.write(json.dumps(request)+'\n');p.stdin.close()
time.sleep(3);marker.write_text('stop')
p.wait(timeout=30);out=p.stdout.read();err=p.stderr.read()
print(out,flush=True);assert p.returncode==130,(p.returncode,err[:1000])
assert not list((root/'cancel-videos').glob('.拾影-处理中-*'))
# 终止后不应留下本测试的外部DouK/TikTok进程。
sys.path[:0]=[str(root/'runtime/backend/vendor')]
import psutil
for proc in psutil.process_iter(['pid','exe']):
 exe=(proc.info['exe'] or '').lower()
 assert not ('shiying-douk-' in exe or (str(root).lower() in exe and exe.endswith('tiktok_crawler.exe'))),proc.info
print('WINDOWS_CANCEL_AND_CHILD_CLEANUP_PASSED',flush=True)
