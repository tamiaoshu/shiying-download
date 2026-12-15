"""普通作品复用 DouK；短剧单集由 tiktok-crawler v1.1.9 解析下载。"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, getproxies, proxy_bypass

from Runtime import WINDOWS, site_cookie, process_options, stop_process

CRAWLER = Path(os.environ.get('SHIYING_TIKTOK', Path.home() / 'Applications/TikTok-Crawler/tiktok_crawler'))


def resolve_short_link(url):
    """官方短链接只允许跳转到 TikTok，禁止误触发主页或整号下载。"""
    class TikTokRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, message, headers, newurl):
            parsed = urlsplit(newurl)
            host = (parsed.hostname or '').lower()
            if parsed.scheme != 'https' or not (host == 'tiktok.com' or host.endswith('.tiktok.com')):
                raise ValueError('不支持的跳转目标')
            return super().redirect_request(request, fp, code, message, headers, newurl)
    request = Request(url, headers={'User-Agent': 'facebookexternalhit/1.1'})
    with build_opener(TikTokRedirect()).open(request, timeout=20) as response:
        final = urlsplit(response.url)
    if not re.search(r'/(?:video|photo)/\d+|^/shortdrama/episode/\d+/[1-9]\d*/?$', final.path):
        raise ValueError('短链接未指向单个作品')
    return urlunsplit(('https', final.netloc, final.path, '', ''))


def cookie_header():
    """仅读取已授权的 Chrome Default TikTok Cookie，不显示或持久保存。"""
    jar = site_cookie('tiktok.com')
    values = {c.name: c.value for c in jar
              if c.domain.lstrip('.') == 'tiktok.com' or c.domain.endswith('.tiktok.com')}
    return '; '.join(f'{name}={value}' for name, value in values.items())


def crawler_environment(url):
    """让 Windows 单集组件与 Python 目录请求使用相同的系统 HTTPS 代理。"""
    env = os.environ.copy()
    if not WINDOWS or env.get('HTTPS_PROXY') or env.get('https_proxy'):
        return env
    try:
        proxy = getproxies().get('https')
        host = urlsplit(url).hostname
        if not proxy or not host or proxy_bypass(host):
            return env
        route = urlsplit(proxy)
        # 只传递系统设置中的代理地址，不传登录信息，也不改进程外的环境。
        if (route.scheme in ('http', 'https', 'socks5', 'socks5h') and route.hostname
                and route.username is None and route.password is None
                and route.path in ('', '/') and not route.query and not route.fragment
                and route.port != 0 and not any(c.isspace() for c in proxy)):
            env['HTTPS_PROXY'] = proxy
    except (ValueError, OSError):
        pass
    return env


def crawler_error(message):
    # 原始输出可能包括临时媒体网址、目录或账号参数，只回传固定提示与数字状态码。
    message = re.sub(r'https?://[^\s"<>]+', '[url]', message.lower())
    media = 'all tiktok media urls failed' in message or 'download media ' in message
    playback = 'short drama playback metadata' in message or 'item detail' in message
    stage = ('视频传输' if media else '播放信息' if playback else
             '分集信息' if 'short drama episode' in message else '视频解析')
    if re.search(r'\b(?:http(?: status)?|status|code)[: =]+429\b', message):
        return '限流', 'TikTok 或代理线路返回了限流，请稍后重试。'
    if 'read cookies from' in message and any(
        reason in message for reason in ('operation not permitted', 'permission denied', 'access is denied')
    ):
        return '浏览器权限', '拾影无法读取浏览器会话，系统拒绝了访问。'
    if any(word in message for word in ('disallowed media url', 'disallowed host', 'invalid https media url')):
        return '地址', '视频地址或跳转域名不受当前组件支持，下载已停止。'
    if any(word in message for word in ('no episode', 'no downloadable', 'status 102',
                                         'is private', 'private video', 'private account',
                                         'episode not found', 'video not found', 'item not found')):
        return '访问', 'TikTok 没有返回可下载的单集，请确认该集可播放且当前账号有访问权限。'
    if any(word in message for word in ('requires a valid mstoken', 'empty signed response',
                                         'no tiktok cookies found', 'login required', 'requires login')):
        guidance = ('请在下载设置同步 TikTok 浏览器登录，确认该集能完整播放，再重试。' if WINDOWS else
                    '请检查下载设置中的浏览器会话选项。')
        return '会话', 'TikTok 需要有效网页会话。' + guidance
    if any(word in message for word in ('proxyconnect', 'proxy authentication required',
                                         'http 407', 'socks connect', 'proxy error')):
        return '代理', f'{stage}无法通过代理连接。请检查系统代理及代理程序是否已启动。'
    if any(word in message for word in ('no such host', 'getaddrinfo', 'name resolution', 'server misbehaving')):
        return '域名', f'{stage}的域名解析失败。请检查 DNS 和系统代理设置。'
    if 'x509:' in message or 'certificate verify failed' in message:
        return '证书', f'{stage}的 HTTPS 证书校验失败。请检查系统时间和代理证书。'
    if any(word in message for word in ('create temporary download', 'write temporary download',
                                         'sync temporary download', 'publish download', 'output directory',
                                         'output path', 'output file already exists', 'not enough space')):
        return '写入', '视频文件写入失败。请检查保存目录权限、路径长度和剩余空间。'
    if any(word in message for word in ('deadline exceeded', 'timed out', 'i/o timeout',
                                         'tls handshake timeout', 'timeout exceeded')):
        return '连接', f'{stage}请求超时。请检查下载组件与浏览器是否使用同一网络。'
    if any(word in message for word in ('unexpected eof', ': eof', 'connection reset', 'connection refused',
                                         'connectex:', 'wsarecv:', 'forcibly closed', 'incomplete download')):
        return '连接', f'{stage}连接中断。请检查系统网络或代理设置后重试。'
    status = re.search(r'\bhttp(?: status)?[: =]+([45]\d\d)\b', message)
    if status:
        code = status[1]
        if code in ('502', '503', '504'):
            return '连接', f'{stage}服务暂不可用（HTTP {code}），请稍后重试。'
        if code in ('401', '403'):
            hint = '请稍后重试此集。' if media else '请重新同步 TikTok 登录并重试此集。'
            return '拒绝', f'{stage}请求被拒绝（HTTP {code}）。' + hint
        return '响应', f'{stage}请求失败（HTTP {code}），请稍后重试。'
    status = re.search(r'tiktok (?:short drama|item detail) returned status (-?\d{1,10})\b', message)
    if status:
        return '响应', f'TikTok 未提供{stage}（平台状态 {status[1]}），请在网页检查本集访问权限。'
    if any(word in message for word in ('invalid character', 'unexpected end of json', 'decode short drama',
                                         'instead of video data', 'unexpected partial response')):
        return '响应', f'{stage}返回的内容格式异常，请在网页确认有无验证提示。'
    return '失败', f'TikTok {stage}失败，下载组件未返回可识别的错误。'


def run_download(args, root, target, callback):
    with (root / 'output').open('w+b') as log:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                cwd=root, env={**crawler_environment(args[-1]), 'TMPDIR': str(root)}, **process_options())
        start = last_time = time.monotonic()
        last_size = 0
        try:
            while proc.poll() is None:
                now = time.monotonic()
                if now - start > (600 if WINDOWS else 240):
                    return '超时', 'TikTok 下载超时，请检查当前网络和作品访问状态。'
                size = target.stat().st_size if target.is_file() else 0
                if size > last_size:
                    callback('progress', downloaded=size, speed=(size - last_size) / max(now - last_time, 0.01))
                last_time, last_size = now, size
                time.sleep(0.4)
            if proc.returncode:
                log.seek(0)
                return crawler_error(log.read().decode('utf-8', 'replace'))
            return None
        finally:
            stop_process(proc)


def download_one(platform, url, output, callback, *, engine, use_browser=True):
    from Universal import verify_video
    original_url = url
    parsed = urlsplit(url)
    if parsed.hostname in ('vm.tiktok.com', 'vt.tiktok.com') or parsed.path.startswith('/t/'):
        callback('stage', message='正在解析 TikTok 官方短链接…')
        try:
            url = resolve_short_link(url)
        except Exception:
            return {'platform': platform, 'url': original_url, 'status': 'failed', 'files': [],
                    'error': 'TikTok 短链接已失效或当前网络无法解析。请重新复制作品链接，或使用浏览器中的完整视频网址。'}
    drama = re.fullmatch(r'/shortdrama/episode/(\d+)/([1-9]\d*)/?', urlsplit(url).path)
    if not drama and not WINDOWS:
        callback('stage', message='正在下载 TikTok 作品…')
        result = engine.download_one('TikTok', url, output, 180)
        result['url'] = original_url
        if result.get('status') == 'success':
            return result
        callback('stage', message='正在尝试另一种 TikTok 解析方式…')
    result = {'platform': platform, 'url': original_url, 'status': 'failed', 'files': []}
    output.mkdir(parents=True, exist_ok=True)
    if not CRAWLER.is_file():
        result['error'] = '缺少 TikTok 短剧组件，请重新安装拾影下载。'
        return result
    name = (f'TikTok短剧-{drama[1]}-第{drama[2]}集.mp4' if drama else
            'TikTok-' + re.sub(r'[^\w-]', '', urlsplit(url).path.rstrip('/').split('/')[-1]) + '.mp4')
    target = output / name
    try:
        with tempfile.TemporaryDirectory(prefix='shiying-tiktok-') as temp:
            root = Path(temp)
            args = [str(CRAWLER), '-output', str(target)]
            if use_browser:
                callback('stage', message='正在读取 TikTok 网页会话…')
                try:
                    cookie = cookie_header()
                except Exception:
                    cookie = ''
                    callback('stage', message='未能读取 TikTok 会话，正在尝试公开访问…')
                if cookie:
                    cookie_path = root / 'cookies.txt'
                    with open(cookie_path, 'x', opener=lambda p, f: os.open(p, f, 0o600)) as stream:
                        stream.write(cookie)
                    args.extend(['-cookies-file', str(cookie_path)])
            args.append(url)
            callback('stage', message='正在获取 TikTok 短剧单集…' if drama else '正在解析 TikTok 分享链接…')
            failure = run_download(args, root, target, callback)
            if drama and failure and failure[0] == '连接':
                callback('stage', message='TikTok 连接中断，正在重试此集…')
                target.unlink(missing_ok=True)
                time.sleep(2)
                failure = run_download(args, root, target, callback)
            if not WINDOWS and use_browser and not cookie and failure and failure[0] == '会话':
                callback('stage', message='正在直接从默认浏览器同步 TikTok 会话…')
                target.unlink(missing_ok=True)
                direct_args = [str(CRAWLER), '-output', str(target), '-cookies-from-browser', 'chrome', url]
                retry_failure = run_download(direct_args, root, target, callback)
                if retry_failure is None or retry_failure[0] != '失败':
                    failure = retry_failure
            if failure:
                result['error'] = failure[1]
                if failure[0] == '限流':
                    result['error_code'] = 'rate_limited'
                elif WINDOWS and failure[0] == '会话':
                    result['error_code'] = 'session_required'
                elif WINDOWS and drama and failure[0] in ('连接', '代理', '域名', '证书', '写入', '超时',
                                                           '拒绝', '地址', '响应', '失败'):
                    result['error_code'] = 'tiktok_blocked'
                return result
            callback('stage', message='正在检查 TikTok 视频…')
            result.update(status='success', files=[verify_video(target)])
    except Exception:
        result['status'] = 'failed'
        result['files'] = []
        result['error'] = 'TikTok 文件未通过检查，请确认保存位置可用后重试。'
    return result
