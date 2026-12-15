"""本机 wx_channels_download 接口；仅启动回环服务，不安装证书、不改系统代理。"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from Runtime import WINDOWS, site_cookie, process_options

APP = Path(os.environ.get('SHIYING_CHANNELS', Path.home() / 'Applications/wx_channels_download'))
BINARY = APP / ('wx_video_download.exe' if WINDOWS else 'wx_video_download')
BASE = 'http://127.0.0.1:2022'
LOCAL = build_opener(ProxyHandler({}))


def api(path, body=None, timeout=15):
    request = Request(BASE + path,
                      json.dumps(body).encode() if body is not None else None,
                      {'Content-Type': 'application/json'})
    with LOCAL.open(request, timeout=timeout) as response:
        data = json.load(response)
    if data.get('code') != 0:
        raise RuntimeError('本机视频组件未能完成请求。')
    return data.get('data', {})


def chrome_kuaishou_cookie():
    """仅读取已授权的 Chrome Default 快手 Cookie，不返回给界面或日志。"""
    jar = site_cookie('kuaishou.com')
    cookies = {c.name: c.value for c in jar
               if c.domain.lstrip('.') == 'kuaishou.com' or c.domain.endswith('.kuaishou.com')}
    return '; '.join(f'{name}={value}' for name, value in cookies.items())


@contextmanager
def service(kuaishou_cookie=''):
    """已有服务可复用；自行启动的服务在本次任务结束或取消时关闭。"""
    try:
        status = api('/api/status', timeout=1)
    except Exception:
        status = None
    if status:
        if status.get('version') != '260907':
            raise RuntimeError('本机 2022 端口被其他版本占用，请关闭后再试。')
        if kuaishou_cookie:
            raise RuntimeError('请先关闭独立运行的视频组件，再重试以应用 Chrome 快手登录。')
        yield
        return
    if not BINARY.is_file():
        raise RuntimeError('缺少快手和视频号组件，请重新安装黑喵下崽。')
    # 独立工作目录保存临时记录。JSON 也是合法 YAML，避免增加应用依赖。
    with tempfile.TemporaryDirectory(prefix='shiying-channels-') as tmp:
        root = Path(tmp)
        config = {
            'workdir': tmp, 'debug': {'error': False, 'echolog': False},
            'api': {'protocol': 'http', 'hostname': '127.0.0.1', 'port': 2022},
            'proxy': {'enabled': False, 'system': False, 'tun': False,
                      'skipInstallRootCert': True, 'hostname': '127.0.0.1', 'port': 2023},
            'mcp': {'enabled': False}, 'bridge': {'enabled': False},
            'db': {'type': 'sqlite', 'filepath': str(root / 'data.db')},
            'download': {'dir': str(Path.home() / 'Downloads/黑喵下崽'), 'playDoneAudio': False,
                         'maxRunning': 1, 'resourceConcurrency': 4, 'segmentConcurrency': 4,
                         'remoteServer': {'enabled': False}},
        }
        if kuaishou_cookie:
            config['kuaishou'] = {'cookie': kuaishou_cookie}
        path = root / 'config.yaml'
        with open(path, 'x', opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            json.dump(config, stream)
        logdir = root / 'wx_channels_download'
        logdir.mkdir(mode=0o700, exist_ok=True)
        logdir.chmod(0o700)
        proc = subprocess.Popen([str(BINARY), '-c', str(path)],
                                cwd=root, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={**os.environ, 'TMPDIR': tmp}, **process_options())
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError('视频组件启动失败，请检查本机 2022 端口是否可用。')
                try:
                    if api('/api/status', timeout=0.5).get('version') == '260907':
                        break
                except Exception:
                    time.sleep(0.15)
            else:
                raise RuntimeError('视频组件启动超时，请稍后重试。')
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def channels_available():
    states = api('/api/scraper/platform/status').get('statuses', [])
    return any(s.get('platform') == 'wxchannels' and s.get('available') for s in states)


def download_one(platform, url, output, callback, use_browser=True):
    from Universal import verify_video
    output.mkdir(parents=True, exist_ok=True)
    result = {'platform': platform, 'url': url, 'status': 'failed', 'files': []}
    job_id = None
    task_id = None
    try:
        cookie = ''
        if platform == '快手' and use_browser:
            callback('stage', message='正在读取 Chrome 的快手登录状态…')
            try:
                cookie = chrome_kuaishou_cookie()
                if not cookie:
                    callback('stage', message='未读取到快手登录，正在尝试公开访问…')
            except Exception:
                callback('stage', message='未能读取快手登录，正在尝试公开访问…')
        with service(kuaishou_cookie=cookie):
            if platform == '微信视频号' and not channels_available():
                result['error'] = '视频号尚未连接。请在菜单查看“视频号连接说明”；微信登录本身还不能直接解析分享链接。'
                return result
            try:
                callback('stage', message='正在解析分享链接…')
                job = api('/api/scraper/fetch', {'url': url})
                job_id = job['id']
                deadline = time.monotonic() + 100
                while job.get('status') not in ('completed', 'failed', 'interrupted'):
                    if time.monotonic() > deadline:
                        raise RuntimeError('解析超时，请确认该视频可公开播放后重试。')
                    time.sleep(0.35)
                    job = api('/api/scraper/job?' + urlencode({'id': job_id}))
                if job.get('status') != 'completed':
                    raise RuntimeError('未取得视频信息，请确认链接可以播放，或稍后重试。')
                site = 'kuaishou' if platform == '快手' else 'wxchannels'
                # output 是平台原始解析结果，避免重复解析；缺少时由 URL 构建。
                raw = (job.get('output') or {}).get('result')
                content = raw if isinstance(raw, dict) and raw else {'url': url}
                created = api('/api/v1/download_task/create', {'objects': [{
                    'platform': site, 'content': content, 'build_from_fetch': content is raw,
                    'download_dir': str(output), 'auto_start': True,
                    'config': {'existing_action': 'duplicate', 'download_cover': False},
                }]}, timeout=60)
                if not created.get('ids') or any(t.get('code') != 0 for t in created.get('tasks', [])):
                    raise RuntimeError('未能创建下载任务，请稍后重试。')
                task_id = created['ids'][0]
                deadline = time.monotonic() + 600
                while True:
                    task = api('/api/v1/download_task/detail?' + urlencode({'id': task_id}))
                    state = task.get('status')
                    if state == 5:
                        break
                    if state in (6, 7):
                        raise RuntimeError('视频下载失败，请确认链接有效、网络正常后重试。')
                    if time.monotonic() > deadline:
                        raise RuntimeError('下载超时，请稍后重试。')
                    callback('progress', downloaded=task.get('downloaded', 0), speed=task.get('speed', 0))
                    time.sleep(0.5)
                callback('stage', message='正在检查本地视频…')
                files = []
                for entry in task.get('files', []):
                    path = Path(entry.get('local_path') or entry.get('file_path') or '')
                    # 只接受当前任务目录内的完整视频，不能把旧记录当作成功。
                    if path.is_file() and path.resolve().is_relative_to(output.resolve()) and entry.get('file_type') == 'video':
                        files.append(verify_video(path))
                if not files:
                    raise RuntimeError('没有生成有效视频文件。')
                result.update(status='success', files=files)
            finally:
                # 停止或异常时也停止我们创建的后台任务，不影响其他任务。
                if result['status'] != 'success':
                    if job_id:
                        try: api('/api/scraper/fetch/interrupt', {'id': job_id})
                        except Exception: pass
                    if task_id:
                        try: api('/api/v1/download_task/pause', {'task_ids': [task_id]})
                        except Exception: pass
    except RuntimeError as exc:
        result['error'] = str(exc)
    except Exception:
        result['error'] = '快手或视频号组件连接失败，请检查网络后重试。'
    return result
