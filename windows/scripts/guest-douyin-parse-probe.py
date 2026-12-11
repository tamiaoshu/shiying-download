import os,sys,json
from pathlib import Path
app=Path(os.environ['LOCALAPPDATA'])/'Programs/ShiyingDownload';r=app/'resources/runtime'
sys.dont_write_bytecode=True;sys.path[:0]=[str(r/'backend'),str(r/'backend/vendor')]
os.environ.update(SHIYING_TOOLS=str(r/'tools'),SHIYING_COOKIE_FILE=str(Path(os.environ['LOCALAPPDATA'])/'ShiyingTestSession/cookies.txt'))
import yt_dlp
from Runtime import site_cookie
from Universal import QuietLogger,error_message
log=QuietLogger()
opts={'quiet':True,'no_warnings':True,'logger':log,'socket_timeout':15,'retries':0,'extractor_retries':0,'noplaylist':True,'skip_download':True,'cachedir':False}
try:
 with yt_dlp.YoutubeDL(opts) as ydl:
  for cookie in site_cookie('douyin.com'):ydl.cookiejar.set_cookie(cookie)
  info=ydl.extract_info('https://v.douyin.com/Jq_u1wQhj-Q/',download=False)
  print(json.dumps({'status':'success','id':info.get('id'),'format_count':len(info.get('formats') or []),'duration':info.get('duration')},ensure_ascii=False))
except Exception as e:print(json.dumps({'status':'failed','error':error_message(str(e)+' '.join(log.errors))},ensure_ascii=False))
