"""NetShort 单集与整剧。只保存稳定的分集页，下载时再匹配当集视频。"""
import json
import math
import re
import subprocess
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PLATFORM = 'NetShort 短剧'
SITE = 'https://netshort.com'
PLAYER = 'https://cdn-netshort.dramafren.org/index.php'
HOSTS = {'netshort.com', 'www.netshort.com', 'web.netshort.com'}
PATH = re.compile(r'/(?:[a-z]{2}(?:-[a-zA-Z]{2,4})?/)?(?:episode|full-episodes|hotseries)/'
                  r'(?:[^/]+-)?([0-9]{15,20})(?:-ep-([1-9][0-9]{0,3}))?/?')
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36'


class NetShortError(ValueError):
    """只向界面返回固定文案，不透传响应正文或临时媒体地址。"""


class RateLimited(NetShortError):
    pass


def parse_page(url):
    try:
        p = urlsplit(url)
        if p.scheme != 'https' or p.netloc.lower() not in HOSTS:
            return None
        m = PATH.fullmatch(unquote(p.path, errors='strict'))
    except ValueError:
        return None
    if m:
        return m[1], int(m[2] or 1)
    return None


def episode_url(series_id, number):
    # 各语种的配音版有各自的编号。去掉标题和跟踪参数，避免同一集重复入队。
    return f'{SITE}/episode/x-{series_id}-ep-{number}'


def _allowed(url, kind):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if parsed.scheme != 'https' or not host or parsed.netloc.lower() != host:
            return False
        if kind == 'catalog':
            return host in HOSTS
        if kind == 'player':
            return host == urlsplit(PLAYER).hostname
        return host.endswith('.netshort.com')
    except ValueError:
        return False


class _Redirect(HTTPRedirectHandler):
    def __init__(self, kind):
        self.kind = kind

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl, self.kind):
            raise NetShortError('片源跳转到未知站点，已停止本集。')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, kind):
    if not _allowed(url, kind):
        raise NetShortError('片源没有提供可核对的视频地址。')
    label = {'catalog': 'NetShort 目录', 'player': '第三方片源', 'video': '视频传输'}[kind]
    # 独立的匿名请求。这里不读取 Chrome、扩展、Cookie 文件或其他平台的会话。
    request = Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity',
                                    'Accept': 'application/json' if kind == 'player' else '*/*'})
    opener = build_opener(_Redirect(kind))
    for attempt in range(2):
        try:
            return opener.open(request, timeout=18 if kind == 'catalog' else 30)
        except HTTPError as error:
            error.close()
            if error.code == 429:
                raise RateLimited(f'{label}暂时限流，请稍后重试。') from None
            if error.code in (401, 403):
                raise NetShortError(f'{label}未授权访问，请在原站确认。') from None
            if error.code == 404:
                raise NetShortError(f'{label}未找到这一集。') from None
            if attempt or error.code not in (408, 500, 502, 503, 504):
                raise NetShortError(f'{label}请求失败（HTTP {error.code}）。') from None
        except (OSError, HTTPException):
            if attempt:
                raise NetShortError(f'{label}连接失败，请检查网络后重试。') from None
        time.sleep(0.6)


def _read(url, kind):
    try:
        with _open(url, kind) as response:
            data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise NetShortError('片源数据过大，请稍后重试。')
        return data.decode('utf-8')
    except (OSError, HTTPException, UnicodeError):
        raise NetShortError('读取剧集数据失败，请稍后重试。') from None


def _page_objects(html):
    # Next.js 可能把同一个对象拆在两个脚本中。只解码字符串，不执行网页脚本。
    decoder = json.JSONDecoder()
    chunks = []
    for start in re.finditer(r'self\.__next_f\.push\(\[1,\s*', html):
        try:
            chunk, _ = decoder.raw_decode(html, start.end())
            if isinstance(chunk, str):
                chunks.append(chunk)
        except ValueError:
            continue
    data = ''.join(chunks)
    def field(key):
        for match in re.finditer(r'"' + key + r'"\s*:\s*(?=\{)', data):
            obj, _ = decoder.raw_decode(data, match.end())
            if isinstance(obj, dict):
                return obj
        return {}
    return field('shortPlayDetailVo'), field('initialCurrentEpisodeInfo')


def read_page(series_id, number):
    url = episode_url(series_id, number) if number > 1 else f'{SITE}/episode/x-{series_id}'
    try:
        detail, current = _page_objects(_read(url, 'catalog'))
    except (json.JSONDecodeError, RecursionError):
        raise NetShortError('NetShort 剧集页格式有变，暂时无法读取目录。') from None
    title = detail.get('shortPlayName')
    episodes = detail.get('videoEpisodeInfos')
    if (str(detail.get('shortPlayId')) != series_id or detail.get('isDelisted')
            or not isinstance(title, str) or not title.strip()
            or not isinstance(episodes, list) or not 1 <= len(episodes) <= 1000):
        raise NetShortError('NetShort 没有返回对应的剧集目录，请检查链接或地区可用性。')
    catalog = {}
    for item in episodes:
        index = item.get('episodeNo') if isinstance(item, dict) else None
        if type(index) is not int or not 1 <= index <= len(episodes) or index in catalog or not item.get('episodeId'):
            raise NetShortError('NetShort 分集编号缺失或重复，请稍后重新识别。')
        catalog[index] = item
    if number not in catalog:
        raise NetShortError('集号超出这部剧的范围，请检查分集链接。')
    if (current.get('episodeNo') != number
            or str(current.get('episodeId')) != str(catalog[number]['episodeId'])):
        raise NetShortError('NetShort 实际打开的集数与所选集数不符。')
    return title.strip(), catalog, current


def lookup_series(series_id, number):
    title, catalog, _ = read_page(series_id, number)
    return {'title': title, 'source': 'NetShort', 'total': len(catalog),
            'official_count': sum(item.get('isLock') is False for item in catalog.values()),
            'links': [episode_url(series_id, n) for n in sorted(catalog)]}


def _alternate(series_id, number):
    query = urlencode(dict(action='resolve_watch', id=series_id, ep=number, server=1))
    try:
        data = json.loads(_read(f'{PLAYER}?{query}', 'player'))
    except (json.JSONDecodeError, RecursionError):
        raise NetShortError('第三方片源暂时无法解析这一集。') from None
    if not isinstance(data, dict) or not data.get('ok'):
        raise NetShortError('第三方片源暂未提供本集，可稍后重试。')
    variants = data.get('qualities')
    if isinstance(variants, list):
        def height(item):
            match = re.search(r'[0-9]{3,4}', str(item.get('quality')))
            return int(match[0]) if match else 0
        for item in sorted((x for x in variants if isinstance(x, dict)), key=height, reverse=True):
            address = item.get('url')
            if isinstance(address, str) and _allowed(address, 'video'):
                return address
    address = data.get('videoUrl')
    if not isinstance(address, str) or not _allowed(address, 'video'):
        raise NetShortError('第三方片源没有返回可用的 NetShort 视频地址。')
    return address


def _verify(path, expected):
    from Universal import verify_video
    try:
        with path.open('rb') as f:
            if f.read(12)[4:8] != b'ftyp':
                raise NetShortError('本集返回的内容不是 MP4 视频。')
        media = verify_video(path, local_only=True)
    except NetShortError:
        raise
    except (ValueError, subprocess.SubprocessError):
        raise NetShortError('本集无法通过视频校验，请重试。') from None
    if not media.get('audio') or not media.get('width') or not media.get('height'):
        raise NetShortError('本集缺少画面或声音，请重试。')
    if not math.isfinite(media['duration']) or abs(media['duration'] - expected) > 1.5:
        raise NetShortError('本集时长与 NetShort 目录不符，已停止保存。')
    return media


def _transfer(address, path, expected, callback):
    with _open(address, 'video') as response:
        length = response.headers.get('Content-Length', '')
        if response.status != 200 or response.headers.get_content_type() in ('text/html', 'application/json'):
            raise NetShortError('片源没有返回完整视频。')
        started = reported = time.monotonic()
        size = 0
        with path.open('wb') as stream:
            while chunk := response.read(256 * 1024):
                stream.write(chunk)
                size += len(chunk)
                now = time.monotonic()
                if now - reported >= 0.3:
                    callback('progress', downloaded=size, speed=int(size / (now - started)))
                    reported = now
        if not size or (length.isdecimal() and int(length) != size):
            raise NetShortError('本集视频传输不完整，请重试。')
    callback('progress', downloaded=size)
    callback('stage', message='正在核对 NetShort 画面、音轨和时长…')
    return _verify(path, expected)


def download_one(url, output, callback):
    result = {'platform': PLATFORM, 'url': url, 'status': 'failed', 'files': []}
    try:
        parsed = parse_page(url)
        if not parsed:
            raise NetShortError('请粘贴 NetShort 的分集链接。')
        series_id, number = parsed
        path = output / f'第{number:02d}集.mp4'
        callback('stage', message=f'正在核对 NetShort 第 {number} 集…')
        _, catalog, current = read_page(series_id, number)
        try:
            duration = float(current.get('duration') or 0)
        except (TypeError, ValueError, OverflowError):
            duration = 0
        if not math.isfinite(duration) or duration <= 0:
            raise NetShortError('没有获得本集时长，无法核对完整性，请稍后重试。')

        # 仅复用同一剧集编号目录中的完整文件，普通单集目录可能包含其他剧的同名文件。
        previous = output.parent / path.name
        if (output.parent.name.endswith(f' [NetShort-{series_id}]')
                and not previous.is_symlink() and previous.is_file()):
            try:
                local = _verify(previous, duration)
            except (OSError, NetShortError):
                pass
            else:
                return {**result, 'status': 'success', 'files': [local], 'reused': True}

        direct = current.get('playVoucher')
        if (catalog[number].get('isLock') is False and current.get('isLock') is False
                and isinstance(direct, str) and _allowed(direct, 'video')):
            callback('stage', message='正在下载 NetShort 官网视频…')
            try:
                media = _transfer(direct, path, duration, callback)
                return {**result, 'status': 'success', 'files': [media], 'source': 'NetShort'}
            except RateLimited:
                raise
            except (NetShortError, HTTPException, TimeoutError, ConnectionError):
                path.unlink(missing_ok=True)

        callback('stage', message='正在匹配第三方片源 DramaFren…')
        address = _alternate(series_id, number)
        callback('stage', message='正在下载 DramaFren 分集…')
        media = _transfer(address, path, duration, callback)
        return {**result, 'status': 'success', 'files': [media], 'source': 'DramaFren'}
    except RateLimited as error:
        result.update(error=str(error), error_code='rate_limited')
    except NetShortError as error:
        result['error'] = str(error)
    except (HTTPException, TimeoutError, ConnectionError):
        result['error'] = '视频传输中断，请稍后重试本集。'
    except (OSError, ValueError):
        result['error'] = 'NetShort 视频保存失败，请检查网络和下载目录。'
    return result
