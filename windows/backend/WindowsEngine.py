"""Windows DouK 适配；每次任务独立配置，不打包或继承Mac登录信息。"""
import json, os, shutil, sqlite3, subprocess, tempfile, time
from pathlib import Path
from contextlib import contextmanager
from Runtime import TOOLS, has_app_site_session, site_cookie, process_options
from MacCore import links_from_text
from Universal import verify_video

@contextmanager
def private_runtime():
    root=Path(tempfile.mkdtemp(prefix='shiying-douk-'))
    try:
        yield root
    finally:
        # 某些Windows杀毒扫描/ARM转译会在进程退出后短暂锁住DLL。
        # 敏感配置先单独移除，再重试清理二进制；清理锁不应否定有效成片。
        config=root/'Volume/settings.json'
        config.unlink(missing_ok=True)
        for delay in (0,.15,.4,1,2,4):
            if delay:time.sleep(delay)
            try:
                shutil.rmtree(root)
                break
            except (PermissionError,OSError):
                pass

MEDIA={'.mp4','.mov','.webm','.mkv','.jpg','.jpeg','.png','.webp'}

def refresh_cookie():
    # 读取只在Windows用户主动开启登录选项时由Runner调用，明文不回传界面。
    return len(site_cookie('douyin.com'))

def prepare_runtime(root, output, platform='抖音'):
    binary = TOOLS / 'DouK' / 'DouK-Downloader.exe'
    if not binary.is_file():
        raise FileNotFoundError(binary)
    for source in binary.parent.iterdir():
        if source.name == 'Volume':
            continue
        destination = root / source.name
        if source.is_dir():
            shutil.copytree(source, destination, copy_function=shutil.copyfile)
        else:
            shutil.copyfile(source, destination)
    exe = root / binary.name
    environment = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'NO_COLOR': '1', 'TERM': 'dumb'}
    # 选择中文并完成首次启动，之后才能使用固定的下载菜单编号。
    initialized = subprocess.run([str(exe)], input='1\nYES\nq\n', cwd=root, capture_output=True,
                                 text=True, encoding='utf-8', errors='replace', timeout=45,
                                 env=environment, **process_options())
    config = root / 'Volume/settings.json'
    if initialized.returncode or not config.is_file():
        raise RuntimeError('抖音组件初始化未完成，请重试。')
    with sqlite3.connect(root / 'Volume/DouK-Downloader.db') as db:
        db.execute("UPDATE config_data SET VALUE=0 WHERE NAME IN ('Logger','Record')")
        db.execute("UPDATE option_data SET VALUE='zh_CN' WHERE NAME='Language'")
    settings = json.loads(config.read_text(encoding='utf-8-sig'))
    settings.update(root=str(output), folder_name='media', run_command='', storage_format='',
                    max_retry=2, download=True, folder_mode=False)
    domain = 'douyin.com' if platform == '抖音' else 'tiktok.com'
    if has_app_site_session(domain) or os.environ.get('SHIYING_USE_BROWSER') == '1' or os.environ.get('SHIYING_COOKIE_FILE'):
        try:
            key = 'cookie' if platform == '抖音' else 'cookie_tiktok'
            settings[key] = '; '.join(c.name + '=' + c.value for c in site_cookie(domain))
        except Exception:
            pass
    config.write_text(json.dumps(settings, ensure_ascii=False), encoding='utf-8')
    return exe


def download_one(platform,url,output,timeout):
    binary=TOOLS/'DouK'/'DouK-Downloader.exe'
    result={'platform':platform,'url':url,'status':'failed','files':[]}
    if not binary.is_file():
        result['error']='缺少抖音下载组件，请重新安装拾影下载。';return result
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    with private_runtime() as root:
        try:
            exe=prepare_runtime(root,output,platform)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            result['error']='抖音组件初始化未完成，请重试。';return result
        environment={**os.environ,'PYTHONIOENCODING':'utf-8','NO_COLOR':'1','TERM':'dumb'}
        menu='2' if platform=='抖音' else '13'
        proc=subprocess.Popen([str(exe)],cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,env=environment,**process_options())
        try:
            log,_=proc.communicate(('5\n'+menu+'\n1\n'+url+'\nq\n').encode('utf-8'),timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill();proc.communicate();result['error']='抖音下载超时，请检查网络后重试。';return result
        files=[]
        for path in output.rglob('*'):
            if path.is_file() and path.suffix.lower() in MEDIA:
                if path.suffix.lower() in {'.jpg','.jpeg','.png','.webp'}:
                    if path.stat().st_size:files.append({'path':str(path),'bytes':path.stat().st_size})
                else:
                    try:files.append(verify_video(path))
                    except Exception:pass
        if files:
            result.update(status='success',files=files)
        else:
            result['error']='抖音未返回有效视频。请在Windows的Chrome确认可播放，并在设置中开启登录或导入Cookie文件后重试。'
    return result
