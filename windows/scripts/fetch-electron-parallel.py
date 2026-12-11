import concurrent.futures,hashlib,json,requests,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
item=next(i for i in json.loads((root/'sources.lock.json').read_text()) if i['name']=='electron.zip')
base=root/'.cache/electron.resume';start=base.stat().st_size;total=item['bytes'];step=(total-start+3)//4
ranges=[(start+i*step,min(total-1,start+(i+1)*step-1)) for i in range(4) if start+i*step<total]
def fetch(entry):
 idx,(lo,hi)=entry;out=root/'.cache'/('electron-segment-'+str(idx))
 for attempt in range(5):
  done=out.stat().st_size if out.exists() else 0
  if done==hi-lo+1:return out
  try:
   with requests.get(item['url'],headers={'Range':f'bytes={lo+done}-{hi}'},stream=True,timeout=(20,30)) as r:
    r.raise_for_status()
    if r.status_code!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {lo+done}-'):raise ValueError('Range不匹配')
    with out.open('ab') as f:
     for data in r.iter_content(256*1024):
      if data:f.write(data)
   if out.stat().st_size==hi-lo+1:print('Electron分段',idx,'完成',flush=True);return out
  except Exception as e:print('分段',idx,'重试',attempt,type(e).__name__,flush=True)
 raise RuntimeError('分段未完成')
print('现有字节',start,'总字节',total,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:parts=list(pool.map(fetch,enumerate(ranges)))
with base.open('ab') as dest:
 for part in parts:
  with part.open('rb') as src:
   while data:=src.read(1024*1024):dest.write(data)
assert base.stat().st_size==total
actual=hashlib.sha256(base.read_bytes()).hexdigest();assert not item['sha256'] or actual==item['sha256']
base.replace(root/'.cache/electron.zip')
print('Electron完整SHA256校验通过',actual,flush=True)
