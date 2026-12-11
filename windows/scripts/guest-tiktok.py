import os,json,subprocess
from pathlib import Path
r=Path(__file__).resolve().parent
req={'text':'https://www.tiktok.com/@patroxofficial/video/6742501081818877190','output':str(r/'tiktok-videos'),'use_browser':'false'}
env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','SHIYING_TOOLS':str(r/'runtime/tools'),'SHIYING_SUPPORT':str(r/'tiktok-data'),'SHIYING_TIKTOK':str(r/'runtime/tools/tiktok_crawler.exe')}
p=subprocess.run([str(r/'runtime/python/python.exe'),str(r/'runtime/backend/WindowsRunner.py')],input=json.dumps(req)+'\n',capture_output=True,text=True,encoding='utf-8',env=env,timeout=360)
print(p.stdout,flush=True);print('exit',p.returncode,flush=True)
if p.returncode:print(p.stderr[:1000],flush=True)
raise SystemExit(p.returncode)
