"""NetShort 单集与整剧。只保存稳定的分集页，下载时再匹配当集视频。"""
import json
import math
import re
from http.client import HTTPException
from urllib.parse import unquote, urlencode, urlsplit
import DramaMedia as media_io
from DramaMedia import MediaError as NetShortError, RateLimited, verify as _verify

PLATFORM = 'NetShort 短剧'
SITE = 'https://netshort.com'
PLAYER = 'https://cdn-netshort.dramafren.org/index.php'
HOSTS = {'netshort.com', 'www.netshort.com', 'web.netshort.com'}
PATH = re.compile(r'/(?:[a-z]{2}(?:-[a-zA-Z]{2,4})?/)?(?:episode|full-episodes|hotseries)/'
                  r'(?:[^/]+-)?([0-9]{15,20})(?:-ep-([1-9][0-9]{0,3}))?/?')
_HOSTS = {'catalog': HOSTS, 'player': (urlsplit(PLAYER).hostname,), 'video': ('.netshort.com',)}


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
    return media_io.allowed(url, _HOSTS[kind])


def _read(url, kind):
    return media_io.read(url, _HOSTS[kind], 'NetShort 目录' if kind == 'catalog' else '第三方片源')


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


def _transfer(address, path, expected, callback):
    media_io.transfer([address], _HOSTS['video'], path, callback)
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
