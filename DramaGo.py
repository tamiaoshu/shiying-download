"""下载用户明确选择的 DramaGo 公开分集。"""
import json
import math
import re
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, getproxies

from Runtime import process_options, stop_process, tool

SITE = 'https://dramago.watch'
PLATFORM = 'DramaGo 短剧'
PAGE = re.compile(r'/drama/([0-9]{1,12})(?:-[\w-]+)?(?:/(ep-([1-9][0-9]{0,3})|final-episode))?/?')
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36'


def parse_page(url):
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != 'https' or parsed.netloc != 'dramago.watch':
        return None
    match = PAGE.fullmatch(parsed.path)
    if not match:
        return None
    series_id, suffix, episode = match.groups()
    return series_id, int(episode) if episode else suffix


def episode_url(series_id, episode):
    return f'{SITE}/drama/{series_id}/ep-{episode}'


class SameSiteRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        parsed = urlsplit(new_url)
        if parsed.scheme != 'https' or parsed.netloc != 'dramago.watch':
            raise ValueError('公开片源接口跳转到了其他网站。')
        return super().redirect_request(request, fp, code, message, headers, new_url)


class RateLimited(ValueError):
    pass


def query(path, params, referer):
    request = Request(f'{SITE}{path}?{urlencode(params)}', headers={
        'Accept': 'application/json', 'User-Agent': USER_AGENT, 'Referer': referer,
    })
    opener = build_opener(SameSiteRedirect())
    for attempt in range(2):
        try:
            with opener.open(request, timeout=8) as response:
                data = json.loads(response.read(2_000_000))
            if not isinstance(data, dict):
                raise ValueError('公开片源返回的数据格式不正确。')
            return data
        except HTTPError as error:
            if error.code == 429:
                raise RateLimited('公开片源暂时限流，请稍后重试失败分集。') from None
            if error.code in (401, 403):
                raise ValueError('公开片源拒绝访问此分集。') from None
            if attempt or error.code not in (408, 500, 502, 503, 504):
                raise ValueError(f'公开片源请求失败（HTTP {error.code}）。') from None
        except OSError:
            if attempt:
                raise ValueError('连接公开片源失败，请检查网络后重试。') from None
        time.sleep(1)


def read_catalog(series_id):
    data = query(f'/api/dramas/{series_id}', {'lang': 'en'}, f'{SITE}/drama/{series_id}')
    title, count, episodes = data.get('title'), data.get('total_eps'), data.get('episodes')
    if (str(data.get('id')) != series_id or not isinstance(title, str) or not title.strip()
            or type(count) is not int or not 1 <= count <= 1000 or not isinstance(episodes, list)
            or len(episodes) != count or any(not isinstance(row, dict) or type(row.get('ep')) is not int
                                             or row['ep'] != number for number, row in enumerate(episodes, 1))):
        raise ValueError('公开片源未返回可核对的剧名和连续分集。')
    return title.strip(), episodes


def is_public(row):
    return row.get('free') is True and row.get('locked') is False


def lookup_series(series_id):
    title, episodes = read_catalog(series_id)
    links = [episode_url(series_id, row['ep']) for row in episodes if is_public(row)]
    if not links:
        raise ValueError('该片源没有可公开下载的分集。')
    return {'title': title, 'total': len(episodes), 'links': links, 'source': 'DramaGo'}


def safe_media(data):
    if data.get('status') != 'ready' or data.get('live') is True:
        return None
    raw = data.get('url')
    if not isinstance(raw, str):
        return None
    address = urlsplit(raw)
    if address.scheme != 'https' or not address.hostname or address.netloc != address.hostname:
        raise ValueError('公开片源返回了不受支持的视频地址。')
    if address.hostname == 'v.dramago.watch' and address.path.endswith(('.m3u8', '.mp4')):
        return raw
    if data.get('direct') is True and address.hostname.endswith('.tiktokcdn.com'):
        return raw
    raise ValueError('公开片源返回了不受支持的视频地址。')


def wait_for_media(series_id, episode, referer, callback):
    params = {'drama_id': series_id, 'ep': episode, 'hevc': 0}
    media_deadline = time.monotonic() + 80
    data = query('/api/play', params, referer)
    retried = False
    while time.monotonic() < media_deadline:
        if source := safe_media(data):
            return source
        status = data.get('status')
        if status == 'error' and not retried:
            retried = True
            data = query('/api/play', params, referer)
            continue
        if status not in ('preparing', 'ready'):
            raise ValueError('公开片源暂未提供该集视频，可稍后重试。')
        callback('stage', message='公开片源正在准备完整视频…')
        poll = data.get('poll_ms', 3000)
        time.sleep(min(5, max(2, poll / 1000)) if type(poll) in (int, float) and math.isfinite(poll) else 3)
        data = query('/api/play/status', {**params, 'a': 1}, referer)
    raise ValueError('公开片源准备超时，可稍后只重试此集。')


def download_one(url, output, callback):
    from Universal import verify_video

    result = {'platform': PLATFORM, 'url': url, 'status': 'failed', 'files': []}
    try:
        parsed = parse_page(url)
        if not parsed or type(parsed[1]) is not int:
            raise ValueError('请在「短剧整剧」识别片源，或粘贴具体分集的网址。')
        series_id, episode = parsed
        _, episodes = read_catalog(series_id)
        if episode > len(episodes) or not is_public(episodes[episode - 1]):
            raise ValueError('此分集未公开或需要访问权限。')
        referer = f'{SITE}/drama/{series_id}'
        media = wait_for_media(series_id, episode, referer, callback)
        target = output / f'第{episode:02d}集.mp4'
        callback('stage', message='正在下载 DramaGo 公开分集…')
        command = [tool('ffmpeg'), '-nostdin', '-v', 'error', '-xerror', '-rw_timeout', '12000000',
                   '-protocol_whitelist', 'https,tls,tcp,crypto,httpproxy', '-tls_verify', '1',
                   '-user_agent', USER_AGENT, '-referer', referer]
        proxy = getproxies().get('https')
        if proxy and urlsplit(proxy).scheme == 'http':
            command.extend(['-http_proxy', proxy])
        command.extend(['-i', media, '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy',
                        '-movflags', '+faststart', str(target)])
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, **process_options())
        try:
            start = time.monotonic()
            last_size = 0
            while process.poll() is None:
                if time.monotonic() - start >= 120:
                    raise ValueError('分集传输超时，可稍后重试此集。')
                size = target.stat().st_size if target.is_file() else 0
                if size > last_size:
                    callback('progress', downloaded=size)
                    last_size = size
                time.sleep(0.4)
            if process.returncode:
                raise ValueError('公开片源传输未完成，可稍后重试此集。')
        finally:
            stop_process(process)
        callback('stage', message='正在核对视频和音轨…')
        media_file = verify_video(target)
        duration = media_file['duration']
        expected = episodes[episode - 1].get('duration_s')
        if not media_file.get('audio') or not math.isfinite(duration):
            raise ValueError('该集音画校验失败，可稍后重试。')
        if type(expected) in (int, float) and expected > 0 and abs(expected - duration) > 2.2:
            raise ValueError('该集时长与所选片源目录不符，已保留为待重试。')
        return {**result, 'status': 'success', 'files': [media_file]}
    except RateLimited as error:
        result.update(error=str(error), error_code='rate_limited')
    except ValueError as error:
        # 原始网络错误、重定向地址或带签名的媒体地址不写入历史。
        message = str(error)
        result['error'] = (message if re.fullmatch(r'[\w\s（）。，·]+', message) and len(message) <= 100
                           else '无法读取完整分集，可稍后重试。')
    except (OSError, subprocess.SubprocessError):
        result['error'] = '公开片源下载或校验失败，请检查连接和保存位置。'
    return result
