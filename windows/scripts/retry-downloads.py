import concurrent.futures,hashlib,json,time,requests
from pathlib import Path
root=Path(__file__).resolve().parents[1];lock=root/'sources.lock.json';items=json.loads(lock.read_text())
def get(item):
 dst=root/'.cache'/item['name'];partial=dst.with_suffix('.resume')
 if dst.exists() and (not item['sha256'] or hashlib.sha256(dst.read_bytes()).hexdigest()==item['sha256']):return item
 if item['name']=='ffmpeg.zip':partial=root/'.cache/ffmpeg-shared.part'
 for attempt in range(5):
  try:
   offset=partial.stat().st_size if partial.exists() else 0
   with requests.get(item['url'],headers={'Range':'bytes='+str(offset)+'-'} if offset else {},stream=True,timeout=(20,30)) as response:
    response.raise_for_status()
    mode='ab' if response.status_code==206 else 'wb'
    with partial.open(mode) as out:
     for chunk in response.iter_content(1024*256):
      if chunk:out.write(chunk)
   actual=hashlib.sha256(partial.read_bytes()).hexdigest()
   if item['sha256'] and actual!=item['sha256']:raise ValueError('摘要不匹配')
   partial.replace(dst);item['sha256']=actual;print(item['name'],'完成',dst.stat().st_size,flush=True);return item
  except Exception as e:print(item['name'],'重试',attempt+1,type(e).__name__,flush=True);time.sleep(1)
 raise RuntimeError(item['name']+'未下载完成')
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:items=list(pool.map(get,items))
for item in items:
 if not item['sha256']:item['sha256']=hashlib.sha256((root/'.cache'/item['name']).read_bytes()).hexdigest()
lock.write_text(json.dumps(items,indent=2)+'\n')
