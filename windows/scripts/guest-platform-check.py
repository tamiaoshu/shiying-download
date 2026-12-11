"""逐站调用已安装Windows应用同一Runner，并保存真实逐行结果。"""
import json,os,subprocess,sys,time
from pathlib import Path
app=Path(os.environ['LOCALAPPDATA'])/'Programs/ShiyingDownload'
r=app/'resources/runtime';base=Path('C:/Users/Public/ShiyingPlatformCheck');base.mkdir(exist_ok=True)
platform=sys.argv[1]
links={'抖音':'https://v.douyin.com/Jq_u1wQhj-Q/', '快手':'https://www.kuaishou.com/short-video/3x2initstp6sw2m', 'B站':'https://www.bilibili.com/video/BV1bK411W797', 'YouTube':'https://www.youtube.com/watch?v=jNQXAC9IVRw'}
env={**os.environ,'PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1','SHIYING_TOOLS':str(r/'tools'),'SHIYING_SUPPORT':str(base/'data'),'SHIYING_NODE':str(app/'ShiyingDownload.exe'),'ELECTRON_RUN_AS_NODE':'1','SHIYING_CHANNELS':str(r/'tools/Channels'),'SHIYING_TIKTOK':str(r/'tools/tiktok_crawler.exe'),'SHIYING_USE_BROWSER':'0'}
cookie=Path(os.environ['LOCALAPPDATA'])/'ShiyingTestSession/cookies.txt'
if cookie.is_file():
 env['SHIYING_COOKIE_FILE']=str(cookie);env['SHIYING_USE_BROWSER']='1'
request={'text':links[platform],'output':str(base/'videos'),'use_browser':'true' if cookie.is_file() else 'false','timeout':600 if platform=='抖音' else 180}
p=subprocess.Popen([str(r/'python/python.exe'),str(r/'backend/WindowsRunner.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',env=env)
p.stdin.write(json.dumps(request)+'\n');p.stdin.close()
with (base/(platform+'-events.jsonl')).open('w',encoding='utf-8') as log:
 for line in p.stdout:
  log.write(line);log.flush()
  event=json.loads(line)
  if event['event']!='progress':print(line.strip(),flush=True)
code=p.wait();print('EXIT',code,flush=True)
# 只交付经过完整解码检查的成片。
for line in (base/(platform+'-events.jsonl')).read_text(encoding='utf-8').splitlines():
 e=json.loads(line)
 if e['event']=='result':
  for file in e['result'].get('files',[]):
   check=subprocess.run([str(r/'tools/ffmpeg.exe'),'-v','error','-i',file['path'],'-f','null','-'],capture_output=True,timeout=180)
   print(json.dumps({'full_decode':check.returncode==0 and not check.stderr,'file':file['path']},ensure_ascii=False),flush=True)
   if check.returncode or check.stderr:raise SystemExit(2)
raise SystemExit(code)
