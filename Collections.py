"""识别公开的作品合集，返回逐条作品链接，媒体由现有队列下载。"""

from contextlib import nullcontext
import csv
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener

from Runtime import WINDOWS, process_options, site_cookie
from TikTokSeries import WEB_USER_AGENT


DOUYIN = '抖音'
TIKTOK = 'TikTok'
HOSTS = {
    DOUYIN: {'douyin.com', 'www.douyin.com', 'v.douyin.com', 'iesdouyin.com', 'www.iesdouyin.com'},
    TIKTOK: {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com'},
}
WORK_ID = r'[0-9]{10,25}'
HANDLE = r'[A-Za-z0-9_.-]{1,128}'
DY_WORK = re.compile(rf'/(?:share/)?(video|note)/({WORK_ID})/?')
DY_MIX = re.compile(rf'/collection/({WORK_ID})/?')
TT_WORK = re.compile(rf'/@({HANDLE})/(video|photo)/({WORK_ID})/?')
TT_LIST = re.compile(rf'/@({HANDLE})/(playlist|collection)/([^/?#]+)-({WORK_ID})/?')
URL_PATTERN = re.compile(r'https?://[^\s<>"，。；！？，、（）《》]+')
SSR = re.compile(rb'<script[^>]*\bid=["\']__UNIVERSAL_DATA_FOR_REHYDRATION__["\'][^>]*>(.*?)</script>', re.S)


class BrowserVideoRequired(ValueError):
    def __init__(self, url):
        super().__init__('TikTok 没有返回该作品的合集信息。可粘贴合集页链接，或用已登录的 Chrome 会话重试。')
        self.url = url


def trusted(parsed, platform):
    return parsed.scheme == 'https' and parsed.hostname in HOSTS[platform] and parsed.netloc.lower() == parsed.hostname


def make_opener(platform, use_browser):
    class OfficialRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, message, headers, newurl):
            if not trusted(urlsplit(newurl), platform):
                raise ValueError('官方短链接没有跳到对应平台的作品页。')
            return super().redirect_request(request, fp, code, message, headers, newurl)

    jar = CookieJar()
    if use_browser and platform == TIKTOK:
        try:
            for cookie in site_cookie('tiktok.com'):
                jar.set_cookie(cookie)
        except Exception:
            pass
    return build_opener(OfficialRedirect(), HTTPCookieProcessor(jar))


def fetch(opener, url, *, referer=None):
    headers = {'User-Agent': WEB_USER_AGENT, 'Accept': 'application/json, text/html, */*'}
    if referer:
        headers['Referer'] = referer
    with opener.open(Request(url, headers=headers), timeout=8) as response:
        return response.geturl(), response.read(6 * 1024 * 1024)


def collection_input(text, use_browser):
    candidates = {}
    for raw in URL_PATTERN.findall(text.replace('https\\://', 'https://')):
        try:
            p = urlsplit(raw.rstrip('!?,.;:)]}'))
            platform = next((name for name in HOSTS if trusted(p, name)), None)
            if platform:
                candidates[urlunsplit(('https', p.netloc, p.path, p.query, ''))] = platform
        except ValueError:
            continue
    if len(candidates) != 1:
        raise ValueError('请粘贴一条抖音或 TikTok 作品链接、合集页链接或分享文本。')
    url, platform = candidates.popitem()
    opener = make_opener(platform, use_browser)
    p = urlsplit(url)
    if p.hostname in {'v.douyin.com', 'vm.tiktok.com', 'vt.tiktok.com'} or (platform == TIKTOK and p.path.startswith('/t/')):
        url, _ = fetch(opener, url)
    path = urlsplit(url).path
    patterns = (DY_WORK, DY_MIX) if platform == DOUYIN else (TT_WORK, TT_LIST)
    if not any(pattern.fullmatch(path) for pattern in patterns):
        raise ValueError('请使用合集里的作品或合集页链接。短剧单集请在「短剧整剧」添加。')
    return platform, path, opener


def collection_storage_key(value):
    return isinstance(value, str) and re.fullmatch(rf'(?:Douyin-Mix|TikTok-Playlist|TikTok-Collection)-{WORK_ID}', value)


def result(key, title, platform, works, seed=None):
    links = list(dict.fromkeys(works.values()))
    if not links or (seed and seed not in works):
        raise ValueError('平台返回的合集目录不包含这条作品，请试试直接粘贴合集页链接。')
    return {'key': key, 'title': (title.strip() or f'{platform} 合集')[:256],
            'platform': platform, 'links': links}


def douyin_catalog(folder, expected_id=None, seed=None):
    files = []
    for p in folder.rglob('*.csv'):
        match = re.fullmatch(rf'MID_?({WORK_ID})_(.+)_合集作品', p.stem, re.I)
        if match:
            files.append((p, match))
    if len(files) != 1:
        raise ValueError('抖音未返回可识别的合集。请确认该作品属于公开合集，或更新抖音登录后重试。')
    path, match = files[0]
    mix_id, title = match.groups()
    if expected_id and mix_id != expected_id:
        raise ValueError('抖音返回的合集编号与输入链接不一致。')
    works = {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            identity = row.get('作品ID', '')
            if re.fullmatch(WORK_ID, identity):
                kind = 'note' if '图集' in row.get('作品类型', '') else 'video'
                works.setdefault(identity, f'https://www.douyin.com/{kind}/{identity}')
    return result('Douyin-Mix-' + mix_id, title, DOUYIN, works, seed)


def lookup_douyin(path, engine):
    expected = DY_MIX.fullmatch(path)
    seed = DY_WORK.fullmatch(path)
    url = 'https://www.douyin.com' + path.removeprefix('/share')
    with tempfile.TemporaryDirectory(prefix='shiying-douyin-mix-') as tmp:
        root = Path(tmp)
        output = root / 'catalog'
        output.mkdir()
        with (engine.private_runtime() if WINDOWS else nullcontext(root / 'runtime')) as runtime:
            runtime.mkdir(exist_ok=True)
            try:
                executable = engine.prepare_runtime(runtime, output) or runtime / 'DouK-Downloader'
                config = runtime / 'Volume/settings.json'
                settings = json.loads(config.read_text(encoding='utf-8-sig'))
                settings.update(download=False, storage_format='csv', max_pages=0,
                                mix_urls=[{'url': url, 'mark': ''}])
                config.write_text(json.dumps(settings, ensure_ascii=False), encoding='utf-8')
                completed = subprocess.run(
                    [str(executable)], cwd=runtime, input=b'5\n5\n1\nq\n',
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90,
                    env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'NO_COLOR': '1', 'TERM': 'dumb'},
                    **process_options(),
                )
            except subprocess.TimeoutExpired:
                raise ValueError('抖音合集识别超时，请稍后重试。') from None
            except RuntimeError as error:
                raise ValueError(str(error)) from None
        log = completed.stdout.decode('utf-8', 'replace')
        if not completed.returncode and re.search(r'程序共处理\s*1\s*个合集，成功\s*1\s*个', log):
            return douyin_catalog(output, expected[1] if expected else None, seed[2] if seed else None)
        if '更新 Cookie' in log or '抖音 Cookie 未登录' in log:
            guidance = ('请在下载设置打开「登录抖音」，登录后重试。' if WINDOWS else
                        '请在下载设置更新抖音登录后重试。')
            raise ValueError('抖音没有返回可读取的合集数据。' + guidance)
        if '获取合集 ID 失败' in log or '获取作品 ID 或合集 ID 失败' in log:
            raise ValueError('抖音没有提供这条作品所属的合集，请试试直接粘贴合集页链接。')
        raise ValueError('抖音没有返回完整合集。请确认合集页可以打开后重试。')


def tiktok_video_playlist(opener, url, seed):
    _, page = fetch(opener, url)
    match = SSR.search(page)
    if match:
        try:
            scope = json.loads(match[1])['__DEFAULT_SCOPE__']['webapp.video-detail']
            item = scope['itemInfo']['itemStruct']
            if str(item['id']) == seed:
                mix = item.get('mixInfo') or {}
                identity = str(item.get('playlistId') or mix.get('mixId') or '')
                if re.fullmatch(WORK_ID, identity):
                    return identity, str(mix.get('mixName') or '')
                raise ValueError('这条 TikTok 作品没有公开的创作者合集。')
        except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
            pass
    raise BrowserVideoRequired(url)


def lookup_tiktok(path, opener, browser_playlist=None):
    direct = TT_LIST.fullmatch(path)
    if direct:
        author, kind, title, identity = direct.groups()
        title = unquote(title).replace('-', ' ')
        seed = None
    else:
        author, _, seed = TT_WORK.fullmatch(path).groups()
        if isinstance(browser_playlist, str) and re.fullmatch(WORK_ID, browser_playlist):
            identity, title = browser_playlist, ''
        else:
            identity, title = tiktok_video_playlist(opener, 'https://www.tiktok.com' + path, seed)
        kind = 'playlist'
    referer = 'https://www.tiktok.com' + path
    prefix = 'TikTok-Playlist-' if kind == 'playlist' else 'TikTok-Collection-'
    endpoint = 'mix' if kind == 'playlist' else 'collection'
    id_key = 'mixId' if kind == 'playlist' else 'collectionId'
    cursor = 0
    seen = {cursor}
    works = {}
    creator = None
    for _ in range(50):
        query = {'aid': '1988', id_key: identity, 'count': '30', 'cursor': str(cursor), 'language': 'en'}
        if kind == 'collection':
            query['sourceType'] = '113'
        _, body = fetch(opener, f'https://www.tiktok.com/api/{endpoint}/item_list/?' + urlencode(query), referer=referer)
        try:
            data = json.loads(body)
            items = data.get('itemList')
            if data.get('statusCode', data.get('status_code')) != 0 or not isinstance(items, list):
                raise ValueError
        except (ValueError, AttributeError):
            raise ValueError('TikTok 暂未返回合集目录，请确认合集公开且当前网络可访问。') from None
        for item in items:
            if not isinstance(item, dict):
                continue
            video_id = str(item.get('id', ''))
            profile = item.get('author') or {}
            owner = profile.get('uniqueId') or author
            if re.fullmatch(WORK_ID, video_id) and re.fullmatch(HANDLE, owner):
                kind_path = 'photo' if item.get('imagePost') else 'video'
                works.setdefault(video_id, f'https://www.tiktok.com/@{owner}/{kind_path}/{video_id}')
                if owner.lower() == author.lower() and profile.get('secUid'):
                    creator = profile['secUid']
        if not data.get('hasMore'):
            if not title and creator:
                try:
                    lookup = urlencode({'aid': '1988', 'secUid': creator, 'cursor': '0', 'count': '20'})
                    _, body = fetch(opener, 'https://www.tiktok.com/api/user/playlist/?' + lookup, referer=referer)
                    title = next((item.get('mixName', '') for item in json.loads(body).get('playList', [])
                                  if str(item.get('mixId')) == identity), '')
                except (OSError, ValueError, TypeError, AttributeError):
                    pass
            return result(prefix + identity, title or f'@{author} 的 TikTok 合集', TIKTOK, works, seed)
        try:
            cursor = int(data['cursor'])
        except (KeyError, TypeError, ValueError):
            break
        if cursor in seen:
            break
        seen.add(cursor)
    raise ValueError('TikTok 合集目录没有完整返回，请稍后重试。')


def lookup_collection(text, *, engine, use_browser, browser_playlist=None):
    try:
        platform, path, opener = collection_input(text, use_browser)
        return lookup_douyin(path, engine) if platform == DOUYIN else lookup_tiktok(path, opener, browser_playlist)
    except HTTPError as error:
        message = ('平台暂时限制了合集查询，请稍后再试。' if error.code == 429 else
                   '平台暂未允许读取合集，请确认链接可正常访问。')
        raise ValueError(message) from None
    except OSError:
        raise ValueError('合集识别未完成，请检查网络和本机下载组件后重试。') from None
