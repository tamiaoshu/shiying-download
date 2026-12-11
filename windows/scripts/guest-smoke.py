import json,os,subprocess,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parent
os.environ.update(SHIYING_TOOLS=str(root/'runtime/tools'),SHIYING_SUPPORT=str(root/'test-data'))
# 所有调用均使用应用内嵌Python，不依赖系统Python或PATH。
python=root/'runtime/python/python.exe';runner=root/'runtime/backend/WindowsRunner.py'
def run(request):
 p=subprocess.run([str(python),str(runner)],input=json.dumps(request)+'\n',text=True,encoding='utf-8',capture_output=True,timeout=90)
 print(p.stdout,flush=True)
 if p.returncode:print('stderr',p.stderr[:1000],flush=True)
 return p
assert run({'mode':'resolve','text':'hongguo://series/7686141621909326873?episode=6 https://www.tiktok.com/@patroxofficial/video/6742501081818877190 https://www.bilibili.com/video/BV1bK411W797'}).returncode==0
request={'text':'https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4','output':str(root/'videos'),'use_browser':'false'}
assert run(request).returncode==0
assert run(request).returncode==0
assert (root/'videos/flower [flower].mp4').is_file()
assert (root/'videos/flower [flower] (2).mp4').is_file()
print('WINDOWS_DOWNLOAD_AND_NO_OVERWRITE_PASSED',flush=True)
