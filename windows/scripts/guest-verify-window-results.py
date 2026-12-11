import json,os,subprocess,sys
from pathlib import Path
app=Path(os.environ['LOCALAPPDATA'])/'Programs/ShiyingDownload';r=app/'resources/runtime'
rows=json.loads((Path(os.environ['APPDATA'])/'拾影下载/queue-windows.json').read_text(encoding='utf-8'))
results=[]
selected=set(sys.argv[1:])
for platform in ('红果','B站','快手','YouTube','抖音'):
 if selected and platform not in selected:continue
 candidates=[row for row in rows if row.get('platform')==platform]
 if not candidates or not candidates[-1].get('finished') or candidates[-1].get('failed'):
  results.append({'platform':platform,'status':'pending_or_failed'});continue
 row=candidates[-1]
 for f in row.get('files',[]):
  p=subprocess.run([str(r/'tools/ffmpeg.exe'),'-v','error','-i',f['path'],'-f','null','-'],capture_output=True,timeout=180)
  entry={'platform':platform,'status':'success' if p.returncode==0 and not p.stderr else 'decode_failed',**{k:f.get(k) for k in ('bytes','width','height','duration','audio')}}
  results.append(entry)
print(json.dumps(results,ensure_ascii=False,indent=2),flush=True)
report=Path('C:/Users/Public/ShiyingPlatformCheck')/'window-verification.json'
previous=json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
merged={v['platform']:v for v in previous}
merged.update({v['platform']:v for v in results})
report.write_text(json.dumps(list(merged.values()),ensure_ascii=False,indent=2),encoding='utf-8')
