"""获取 TikTok 短剧目录并生成连续的分集链接。"""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from Runtime import process_options
from TikTok import CRAWLER, cookie_header, crawler_environment, resolve_short_link
from Universal import URL_PATTERN, verify_video


EPISODE_PATH = re.compile(r'/shortdrama/episode/([0-9]{1,25})/([1-9][0-9]{0,3})/?')
SHORT_PATH = re.compile(r'/t/[a-zA-Z0-9_-]+/?')
SHORT_HOST_PATH = re.compile(r'/(?:t/)?[a-zA-Z0-9_-]+/?')
EPISODE_HOSTS = {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'shortdrama.tiktok.com'}
SHORT_HOSTS = {'vm.tiktok.com', 'vt.tiktok.com'}
EPISODE_LIST = 'https://www.tiktok.com/api/drama/episode/item_list/'
WEB_USER_AGENT = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                  'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36')


class TikTokLoginRequired(ValueError):
    pass


class TikTokRateLimited(ValueError):
    pass


def episode_url(series_id, episode):
    return f'https://www.tiktok.com/shortdrama/episode/{series_id}/{episode}'


def series_output_directory(output, url, title):
    series_id, _ = episode_from_text(url)
    return series_directory(output, series_id, title)


def matching_series_folders(output, series_id):
    suffix = f' [{series_id}]'
    if output.name.endswith(suffix):
        return [output] if output.is_dir() and not output.is_symlink() else []
    return sorted(path for path in output.iterdir()
                  if path.name.endswith(suffix) and path.is_dir() and not path.is_symlink())


def existing_episode(output, url):
    """只认带剧集 ID 的本地目录和对应集号，经媒体校验后复用文件。"""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    match = EPISODE_PATH.fullmatch(parsed.path)
    if parsed.scheme != 'https' or parsed.hostname not in EPISODE_HOSTS or parsed.netloc.lower() != parsed.hostname or not match:
        return None
    series_id, number = match.groups()
    names = (f'第{int(number):02d}集.mp4', f'第{number}集.mp4', f'TikTok短剧-{series_id}-第{number}集.mp4')
    for folder in matching_series_folders(output, series_id):
        for name in dict.fromkeys(names):
            path = folder / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                return verify_video(path, local_only=True)
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
    return None


def series_directory(output, series_id, title):
    suffix = f' [{series_id}]'
    # 使用剧集 ID 匹配旧文件夹，标题变化与单集重试共用同一位置。
    folders = matching_series_folders(output, series_id)
    if folders:
        return folders[0]

    label = re.sub(r'[\x00-\x1f<>:"/\\|?*]', ' ', title)
    label = ' '.join(label.split()).strip(' .')
    label = label.encode('utf-8', 'replace')[:120].decode('utf-8', 'ignore').rstrip(' .')
    if re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]', label.partition('.')[0].strip(), re.I):
        label = 'TikTok ' + label
    folder = output / ((label or 'TikTok短剧') + suffix)
    folder.mkdir(exist_ok=True)
    if folder.is_symlink():
        raise ValueError('剧集保存文件夹指向了其他位置。')
    return folder


def episode_from_text(text):
    candidates = set()
    for raw in URL_PATTERN.findall(text.replace('https\\://', 'https://')):
        try:
            parsed = urlsplit(raw.rstrip('!?,.;:)]}'))
        except ValueError:
            continue
        if parsed.scheme != 'https' or parsed.netloc.lower() != parsed.hostname:
            continue
        if parsed.hostname in EPISODE_HOSTS and (match := EPISODE_PATH.fullmatch(parsed.path)):
            candidates.add(episode_url(*match.groups()))
        elif ((parsed.hostname in SHORT_HOSTS and SHORT_HOST_PATH.fullmatch(parsed.path)) or
              (parsed.hostname in EPISODE_HOSTS and SHORT_PATH.fullmatch(parsed.path))):
            candidates.add(parsed.geturl())
    if len(candidates) != 1:
        raise ValueError('请粘贴一个 TikTok 短剧单集链接或分享文本。')
    url = candidates.pop()
    if not EPISODE_PATH.fullmatch(urlsplit(url).path):
        try:
            url = resolve_short_link(url)
        except (OSError, ValueError):
            raise ValueError('短链接无法解析，请在浏览器打开后复制完整的分集网址。') from None
    parsed = urlsplit(url)
    match = EPISODE_PATH.fullmatch(parsed.path)
    if parsed.hostname not in EPISODE_HOSTS or not match:
        raise ValueError('链接未指向 TikTok 原生短剧的单集。')
    series_id, episode = match.groups()
    return series_id, int(episode)


def lookup_series(text, *, use_browser):
    series_id, episode = episode_from_text(text)
    try:
        drama = read_public_metadata(series_id, episode)
    except TikTokRateLimited:
        raise
    except (OSError, ValueError):
        drama = lookup_crawler_metadata(series_id, episode, use_browser=use_browser)

    count = drama['episode_count']
    if episode > count:
        raise ValueError('链接中的集号超过了 TikTok 返回的总集数。')
    title = drama.get('name')
    return {'title': title.strip() if isinstance(title, str) and title.strip() else 'TikTok 短剧',
            'total': count, 'links': [episode_url(series_id, number) for number in range(1, count + 1)]}


def read_public_metadata(series_id, episode):
    # 分集列表直接提供剧集编号和总集数，无需先解析媒体地址或读取登录会话。
    query = urlencode({'dramaID': series_id, 'cursor': episode - 1, 'count': 1,
                       'aid': '1988', 'language': 'en', 'region': '', 'storeRegion': ''})
    request = Request(f'{EPISODE_LIST}?{query}', headers={
        'Accept': 'application/json, text/plain, */*',
        'Referer': episode_url(series_id, episode),
        'User-Agent': WEB_USER_AGENT,
    })
    for attempt in range(2):
        try:
            with urlopen(request, timeout=7) as response:
                address = urlsplit(response.geturl())
                if address.scheme != 'https' or address.netloc != 'www.tiktok.com' or address.path != urlsplit(EPISODE_LIST).path:
                    raise ValueError('TikTok 分集列表已跳转。')
                data = json.loads(response.read(512 * 1024))
            break
        except HTTPError as error:
            if error.code == 429:
                raise TikTokRateLimited('TikTok 或代理线路返回了限流，请稍后重试。') from None
            if attempt or error.code not in (408, 500, 502, 503, 504):
                raise
        except OSError:
            if attempt:
                raise
        time.sleep(1)

    try:
        if data.get('statusCode', data.get('status_code')) != 0:
            raise ValueError
        info = data['itemList'][0]['dramaInfo']
        count = info['numVideos']
        number = info['DramaVideoData']['EpisodeNumber']
        if info['dramaID'] != series_id or type(number) is not int or number != episode:
            raise ValueError
        if type(count) is not int or not episode <= count <= 1000:
            raise ValueError
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise ValueError('TikTok 未返回可核对的分集目录。') from None
    return {'episode_count': count, 'name': info.get('dramaName')}


def lookup_crawler_metadata(series_id, episode, *, use_browser):
    if not CRAWLER.is_file():
        raise ValueError('缺少 TikTok 短剧组件，请重新安装拾影下载。')

    with tempfile.TemporaryDirectory(prefix='shiying-tiktok-series-') as temp:
        args = [str(CRAWLER), '-json']
        if use_browser:
            try:
                cookie = cookie_header()
            except Exception:
                cookie = ''
            if cookie:
                cookie_file = Path(temp) / 'cookies.txt'
                with open(cookie_file, 'x', opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
                    stream.write(cookie)
                args.extend(['-cookies-file', str(cookie_file)])

        try:
            drama = read_metadata(args, temp, series_id, episode)
        except (TikTokLoginRequired, TikTokRateLimited):
            raise
        except ValueError as first_error:
            if episode == 1:
                raise
            # 所选分集暂不可用时，仍可从同一部剧的第 1 集读取总集数。
            try:
                drama = read_metadata(args, temp, series_id, 1)
            except (TikTokLoginRequired, TikTokRateLimited):
                raise
            except ValueError:
                raise first_error from None

    return drama


def read_metadata(args, temp, series_id, episode):
    url = episode_url(series_id, episode)
    try:
        result = subprocess.run(
            [*args, url], stdin=subprocess.DEVNULL, env=crawler_environment(url),
            cwd=temp, capture_output=True, timeout=18, **process_options(),
        )
    except subprocess.TimeoutExpired:
        raise ValueError('识别短剧超时，请检查网络后重试。') from None

    if result.returncode:
        error = result.stderr.lower()
        if b'429' in error and any(term in error for term in (b'http', b'status', b'proxy')):
            raise TikTokRateLimited('TikTok 或代理线路返回了限流，请稍后重试。')
        if any(term in error for term in (b'cookie', b'mstoken', b'login', b'empty signed response')):
            raise TikTokLoginRequired('TikTok 需要有效会话。请在 Chrome 确认该集可播放，在下载设置启用浏览器登录后重试。')
        if any(term in error for term in (b'eof', b'connection reset', b'connection refused', b'tls handshake')):
            raise ValueError('TikTok 连接中断，请检查当前代理线路，或粘贴同剧的 DramaGo 公开片源链接。')
        raise ValueError('TikTok 未返回剧集信息，请确认这集可以播放后重试。')

    try:
        drama = json.loads(result.stdout)['short_drama']
        count = drama['episode_count']
        if (drama['id'] != series_id or drama['episode'] != episode or
                type(count) is not int or not episode <= count <= 1000):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError('TikTok 未返回可核对的总集数，请稍后重试。') from None
    return drama
