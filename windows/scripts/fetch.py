"""从固定官方发布下载组件，校验GitHub声明摘要并保存可重现清单。"""
import concurrent.futures, hashlib, json, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.cache';CACHE.mkdir(exist_ok=True)
LOCK=ROOT/'sources.lock.json'
items=json.loads(LOCK.read_text())
def fetch(item):
 path=CACHE/item['name']
 if not path.exists():
  request=urllib.request.Request(item['url'],headers={'User-Agent':'Shiying-build/2.1'})
  with urllib.request.urlopen(request,timeout=60) as src, path.with_suffix('.part').open('wb') as dst:
   while chunk:=src.read(1024*1024):dst.write(chunk)
  path.with_suffix('.part').rename(path)
 actual=hashlib.sha256(path.read_bytes()).hexdigest()
 if item.get('sha256') and actual!=item['sha256']:raise RuntimeError('组件校验失败: '+item['name'])
 item['sha256']=actual
 print(item['name'],path.stat().st_size,flush=True)
 return item
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 items=list(pool.map(fetch,items))
LOCK.write_text(json.dumps(items,indent=2,ensure_ascii=False)+'\n')
