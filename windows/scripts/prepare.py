"""组装应用内嵌运行环境；不复制用户Cookie、配置或历史。"""
import json, shutil, subprocess, sys, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parent
OUT=ROOT/'runtime';OUT.mkdir(exist_ok=True)
PYTHON=OUT/'python';PYTHON.mkdir(exist_ok=True)
TOOLS=OUT/'tools';TOOLS.mkdir(exist_ok=True)
BACKEND=OUT/'backend';BACKEND.mkdir(exist_ok=True)
def unpack(name,folder):
 with zipfile.ZipFile(ROOT/'.cache'/name) as z:z.extractall(folder)
unpack('python.zip',PYTHON)
(PYTHON/'python313._pth').write_text('python313.zip\n.\n../backend\n../backend/vendor\nimport site\n')
for name in ['Runtime.py','Universal.py','Xiaohongshu.py','Storage.py','Hongguo.py','TikTok.py','TikTokSeries.py','TikTokSearch.py','Collections.py','DramaGo.py','NetShort.py','DramaCatalog.py','DramaDownload.py','DramaMedia.py','Channels.py','Runner.py']:
 shutil.copy2(PROJECT/name,BACKEND/name)
runner=BACKEND/'Runner.py';s=runner.read_text()
s=s.replace("elif platform == '抖音':", "elif platform == '抖音':")
s=s.replace("if platform == '抖音' and result.get('cookie_hint')", "if os.environ.get('SHIYING_USE_BROWSER') == '1' and platform == '抖音' and result.get('cookie_hint')")
s=s.replace('import importlib.util','import importlib.util\nimport os')
# 视频号尚未验证，Windows不通过任何间接入口访问。
s=s.replace("else:\n                    downloader =", "elif platform == '微信视频号':\n                    result = {'platform': platform, 'url': url, 'status': 'failed', 'files': [], 'error': '视频号尚未接通，当前版本暂不能下载。'}\n                else:\n                    downloader =")
runner.write_text(s)
for name in ['WindowsRunner.py','WindowsEngine.py']:
 shutil.copy2(ROOT/'backend'/name,BACKEND/name)
shutil.copy2(ROOT/'backend/WindowsEngine.py',BACKEND/'download.py')
shutil.copy2(PROJECT/'download.py',BACKEND/'MacCore.py')
shutil.copytree(PROJECT/'HongguoBackend',BACKEND/'HongguoBackend',dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('__pycache__','.DS_Store'))
unpack('douk.zip',TOOLS/'DouK')
# 上游ZIP可能包含一层目录，统一可执行文件位置。
for folder,exe in [(TOOLS/'DouK','DouK-Downloader.exe')]:
 matches=list(folder.rglob(exe))
 if not matches:raise RuntimeError('缺少 '+exe)
 if matches[0].parent!=folder:
  origin=matches[0].parent
  for item in origin.iterdir():
   target=folder/item.name
   if item.is_dir():shutil.copytree(item,target,dirs_exist_ok=True)
   else:shutil.copy2(item,target)
unpack('channels.zip',TOOLS/'Channels')
match=next((TOOLS/'Channels').rglob('wx_video_download.exe'))
if match.parent!=TOOLS/'Channels':shutil.copy2(match,TOOLS/'Channels/wx_video_download.exe')
shutil.copy2(ROOT/'.cache/tiktok_crawler.exe',TOOLS/'tiktok_crawler.exe')
if '--backend-only' not in sys.argv:
 with zipfile.ZipFile(ROOT/'.cache/ffmpeg.zip') as z:
  for name in z.namelist():
   if '/bin/' in name and (name.endswith(('/ffmpeg.exe','/ffprobe.exe','.dll'))):
    (TOOLS/Path(name).name).write_bytes(z.read(name))
# 上游许可随组件保留。
license_dir=TOOLS/'FFmpeg-Licenses';license_dir.mkdir(exist_ok=True)
with zipfile.ZipFile(ROOT/'.cache/ffmpeg.zip') as z:
 for name in z.namelist():
  if name.lower().endswith('license.txt'):
   (license_dir/'LICENSE.txt').write_bytes(z.read(name))
shutil.copy2(Path.home()/'Applications/TikTok-Crawler/LICENSE',TOOLS/'TikTok-Crawler-LICENSE')
# 官方Windows wheel，禁止混入这台Mac的原生依赖。
if not (BACKEND/'vendor/psutil').exists():
 subprocess.run([sys.executable,'-m','pip','install','--timeout','120','--retries','5','--disable-pip-version-check','--index-url','https://pypi.org/simple','--only-binary=:all:',
  '--platform','win_amd64','--python-version','3.13','--implementation','cp','--abi','cp313',
  '--upgrade','--target',str(BACKEND/'vendor'),'yt-dlp[default]==2026.10.26','yt-dlp-ejs==0.8.0',
  'browser-cookie3==0.20.1','psutil==7.2.2','pywin32==311','wmi==1.5.1'],check=True)
for p in OUT.rglob('__pycache__'):shutil.rmtree(p)
print('Windows运行组件已就绪',flush=True)
