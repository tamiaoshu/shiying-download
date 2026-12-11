import hashlib,json,requests,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
item=next(i for i in json.loads((root/'sources.lock.json').read_text()) if i['name']=='electron.zip')
dst=root/'.cache/electron.zip';part=root/'.cache/electron.resume'
for attempt in range(5):
 try:
  offset=part.stat().st_size if part.exists() else 0
  with requests.get(item['url'],stream=True,headers={'Range':f'bytes={offset}-'} if offset else {},timeout=(20,30)) as r:
   r.raise_for_status();print('接续下载Electron',r.status_code,offset,flush=True)
   with part.open('ab' if r.status_code==206 else 'wb') as f:
    for c in r.iter_content(1024*256):
     if c:f.write(c)
  if item.get('sha256') and hashlib.sha256(part.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('SHA不符')
  part.replace(dst);print('Electron已完整校验',dst.stat().st_size,flush=True);break
 except Exception as e:print(type(e).__name__,flush=True);time.sleep(1)
else:raise SystemExit(1)
