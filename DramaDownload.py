"""DramaBox、GoodShort、ShortMax 分集下载。队列只保留官网分集页。"""
from http.client import HTTPException
import json
import re
from urllib.parse import urlencode, urlsplit

from DramaCatalog import DB, GS, SM, parse_page
from DramaMedia import MediaError, RateLimited, allowed, playlist, read, remux, transfer, verify
from Storage import thumbnail

# 第三方只接收目录编号与集号/分集编号，不读取或转发账号会话。
PLAYERS = {
    DB: ('cdn-dramabox.dramafren.org', 'cdn-dramaboxv2.dramafren.org'),
    GS: ('cdn-goodshort.dramafren.org',),
    SM: ('cdn-shortmaxv3.dramafren.org', 'cdn-shortmaxv5.dramafren.org'),
}
VIDEO_HOSTS = {
    DB: ('.dramaboxdb.com', '.dramabox.com'),
    GS: ('.goodshort.com', *PLAYERS[GS]),
    SM: ('.shorttv.live', '.shortmax.com'),
}


def _source_request(catalog, ep):
    if catalog.site == DB:
        return dict(action='get_video', id=catalog.source_id, ep=ep.number, sv=1, lang='en')
    if catalog.site == GS:
        return dict(action='get_video_url', id=catalog.source_id, chap_id=ep.chapter, sv=1, lang=catalog.language)
    return dict(action='video_server', id=catalog.source_id, ep=ep.number, server='server1', stale=1)


def _from_player(site, ep, data):
    if not isinstance(data, dict):
        return None
    if site == GS:
        if data.get('status') != 'success':
            return None
        default = data.get('video_url')
    else:
        if data.get('ok') is not True:
            return None
        if site == SM:
            data = data.get('server')
            if not isinstance(data, dict):
                return None
        default = data.get('playUrl' if site == SM else 'videoUrl')
    choices = []
    for item in data.get('qualities') or []:
        if isinstance(item, dict):
            match = re.search(r'[0-9]{3,4}', str(item.get('quality')))
            choices.append((int(match[0]) if match else 0, item.get('url')))
    choices.append((0, default))
    for _, link in sorted(choices, key=lambda x: x[0], reverse=True):
        if not allowed(link, VIDEO_HOSTS[site]):
            continue
        if site == DB and not urlsplit(link).path.split('/')[-1].startswith(ep.media_id + '.'):
            continue
        return link
    return None


def alternate(catalog, ep):
    query = urlencode(_source_request(catalog, ep))
    last_error = None
    for host in PLAYERS[catalog.site]:
        try:
            raw = read(f'https://{host}/index.php?{query}', (host,), '第三方片源', timeout=60)
            link = _from_player(catalog.site, ep, json.loads(raw))
            if link:
                return link
            raise MediaError('第三方片源暂未提供与本集匹配的视频。')
        except RateLimited:
            raise
        except MediaError as error:
            last_error = error
        except (ValueError, TypeError, RecursionError):
            last_error = MediaError('第三方片源返回的分集信息无法识别。')
    raise last_error


def _local(path, catalog, expected):
    previous = path.parent.parent / path.name
    if (not previous.parent.name.endswith(f' [{catalog.key}]') or previous.is_symlink()
            or not previous.is_file()):
        return None
    try:
        media = verify(previous, expected)
    except (MediaError, OSError):
        return None
    # 复用文件时不会再经过 publish，仍需把本地预览交给两端的队列。
    try:
        if preview := thumbnail(previous):
            media['thumbnail'] = preview
    except OSError:
        pass
    return media


def _download(url, path, catalog, ep, callback):
    hosts = VIDEO_HOSTS[catalog.site]
    duration = ep.duration
    if catalog.site == DB:
        transfer([url], hosts, path, callback)
    else:
        segments, length = playlist(url, hosts)
        # ShortMax 没有独立的官网时长，使用完整 VOD 列表核对成片。
        if duration is None:
            duration = length
            if existing := _local(path, catalog, duration):
                return existing, True
        remux(segments, hosts, path, callback)
    callback('stage', message='正在核对画面、音轨和时长…')
    return verify(path, duration), False


def download_one(url, output, callback, expected_key=None, expected_number=None):
    page = parse_page(url)
    result = dict(platform=page.platform if page else '短剧', url=url, status='failed', files=[])
    try:
        if not page:
            raise MediaError('分集链接无效，请重新复制。')
        callback('stage', message=f'正在核对 {page.site} 分集目录…')
        catalog, ep = page.select(expected_key, expected_number)
        path = output / f'第{ep.number:02d}集.mp4'
        if ep.duration and (local := _local(path, catalog, ep.duration)):
            return {**result, 'status': 'success', 'files': [local], 'reused': True}

        if ep.official and allowed(ep.official, VIDEO_HOSTS[page.site]):
            callback('stage', message=f'正在下载 {page.site} 官网视频…')
            try:
                media, _ = _download(ep.official, path, catalog, ep, callback)
                return {**result, 'status': 'success', 'files': [media], 'source': page.site}
            except RateLimited:
                raise
            except (MediaError, HTTPException, TimeoutError, ConnectionError):
                path.unlink(missing_ok=True)

        callback('stage', message=f'正在匹配 DramaFren 第 {ep.number} 集…')
        video = alternate(catalog, ep)
        callback('stage', message=f'正在下载 {page.site} 第 {ep.number} 集…')
        media, reused = _download(video, path, catalog, ep, callback)
        result.update(status='success', files=[media], reused=reused, source='本地文件' if reused else 'DramaFren')
    except RateLimited as error:
        result.update(error=str(error), error_code='rate_limited')
    except MediaError as error:
        result['error'] = str(error)
    except (HTTPException, TimeoutError, ConnectionError):
        result['error'] = '视频传输中断，请稍后重试本集。'
    except (OSError, ValueError):
        result['error'] = '保存视频失败，请检查网络、下载目录或内置媒体组件。'
    return result
