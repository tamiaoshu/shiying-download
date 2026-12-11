import os,sys,json,re,subprocess,sqlite3
from pathlib import Path
app=Path(os.environ['LOCALAPPDATA'])/'Programs/ShiyingDownload';r=app/'resources/runtime'
sys.dont_write_bytecode=True;sys.path[:0]=[str(r/'backend'),str(r/'backend/vendor')]
os.environ.update(SHIYING_TOOLS=str(r/'tools'),SHIYING_COOKIE_FILE=str(Path(os.environ['LOCALAPPDATA'])/'ShiyingTestSession/cookies.txt'),SHIYING_USE_BROWSER='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
from Runtime import site_cookie
jar=site_cookie('douyin.com');print(json.dumps({'cookies':len(jar),'has_session':any(c.name in ('sessionid','sessionid_ss','sid_guard') for c in jar)}),flush=True)
real=subprocess.Popen
class Diagnostic(real):
 def __init__(self,*args,**kwargs):
  self.workspace=kwargs.get('cwd');super().__init__(*args,**kwargs)
 def communicate(self,*args,**kwargs):
  out,err=super().communicate(*args,**kwargs)
  if Path(self.args[0]).name=='DouK-Downloader.exe':
   value=out.decode('utf-8','replace') if isinstance(out,bytes) else out or ''
   for c in jar:
    if c.value and len(c.value)>4:value=value.replace(c.value,'[会话值]')
   lines=[]
   for line in value.splitlines():
    if 'cookie' in line.lower():continue
    if any(k in line for k in ('请选择','批量下载','下载作品','下载链接','提取作品','作品数据','失败','成功','错误','无效','退出','输入','运行模式','单个链接','下载模式','获取数据','Traceback','Error:','Exception:','File "')):
     line=re.sub(r'https?://\S+','[链接]',line)
     line=re.sub(r'[A-Za-z0-9_\-=%]{20,}','[字段]',line)
     lines.append(line[:180])
   with sqlite3.connect(Path(self.workspace)/'Volume/DouK-Downloader.db') as db:
    language=db.execute("SELECT NAME,VALUE FROM option_data WHERE NAME='Language'").fetchall()
   print(json.dumps({'component_returncode':self.returncode,'language_record':language,'safe_flow':lines[-45:]},ensure_ascii=False),flush=True)
  return out,err
subprocess.Popen=Diagnostic
import WindowsEngine
result=WindowsEngine.download_one('抖音','https://v.douyin.com/Jq_u1wQhj-Q/',Path('C:/Users/Public/ShiyingPlatformCheck/diagnostic-video'),120)
print(json.dumps(result,ensure_ascii=False),flush=True)
