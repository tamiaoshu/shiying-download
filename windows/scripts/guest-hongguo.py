import json,os,subprocess
from pathlib import Path
app=Path(os.environ['LOCALAPPDATA'])/'Programs/ShiyingDownload'
r=app/'resources/runtime';out=Path('C:/Users/Public/ShiyingTest/redfruit-videos')
env={**os.environ,'PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1','SHIYING_TOOLS':str(r/'tools'),'SHIYING_SUPPORT':'C:/Users/Public/ShiyingTest/redfruit-data','SHIYING_NODE':str(app/'ShiyingDownload.exe'),'ELECTRON_RUN_AS_NODE':'1'}
p=subprocess.Popen([str(r/'python/python.exe'),str(r/'backend/WindowsRunner.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',env=env)
p.stdin.write(json.dumps({'text':'hongguo://series/7686141621909326873?episode=6','output':str(out),'use_browser':'false'})+'\n');p.stdin.close()
for line in p.stdout:
 event=json.loads(line)
 if event['event']!='progress':print(line.strip(),flush=True)
p.wait(timeout=600);assert p.returncode==0,(p.returncode,p.stderr.read()[:1000])
file=next(out.glob('*.mp4'))
probe=subprocess.run([str(r/'tools/ffmpeg.exe'),'-v','error','-i',str(file),'-f','null','-'],capture_output=True,timeout=120)
assert probe.returncode==0 and not probe.stderr,probe.stderr[:1000]
print('WINDOWS_HONGGUO_FULL_DECODE_PASSED',file.stat().st_size,flush=True)
