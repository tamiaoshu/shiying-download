"""Mac 抖音下载，按组件和登录状态选择下载方式。只使用官网返回的原始播放地址。"""
from http.client import HTTPException
import json
import math
import re
import subprocess
from urllib.parse import urlsplit

from Collections import DOUYIN, DY_WORK, HOSTS
from DramaMedia import MediaError, RateLimited, allowed, check_length, open_url, transfer
from Universal import verify_video
from Xiaohongshu import MOBILE_UA


VIDEO_HOSTS = ('aweme.snssdk.com', '.douyinvod.com')
NEED_DOUK = '此链接需要 DouK。请在 ~/Applications/DouK-Downloader 安装并首次运行 DouK 5.8。'
NO_VIDEO = '抖音公开分享页未提供这条视频。请确认链接可公开播放，或安装并初始化 DouK 后重试。'


class Restricted(MediaError):
    """官网明确限制访问或下载时，不再尝试另一条路径。"""


def parse_page(html, work_id):
    match = re.search(r'window\._ROUTER_DATA\s*=\s*', html)
    if not match:
        raise MediaError(NO_VIDEO)
    try:
        data, _ = json.JSONDecoder().raw_decode(html, match.end())
        for entry in data['loaderData'].values():
            if not isinstance(entry, dict):
                continue
            info = entry.get('videoInfoRes') or {}
            for item in info.get('item_list') or []:
                if str(item.get('aweme_id')) != work_id:
                    continue
                status = item.get('status') or {}
                if (item.get('is_private') or item.get('prevent_download') or item.get('is_prohibited')
                        or status.get('is_delete') or status.get('is_private')
                        or status.get('allow_download') is False):
                    raise Restricted('该作品不允许公开下载。')
                if item.get('images'):
                    raise MediaError('抖音图集需要 DouK。请先安装并完成首次设置。')
                video = item['video']
                duration = float(video['duration']) / 1000
                if not math.isfinite(duration) or duration <= 0:
                    raise MediaError(NO_VIDEO)
                for link in video['play_addr']['url_list']:
                    if allowed(link, VIDEO_HOSTS):
                        return link, duration, str(item.get('desc') or '')
    except MediaError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, RecursionError):
        pass
    raise MediaError(NO_VIDEO)


def resolve(url):
    if not allowed(url, HOSTS[DOUYIN]):
        raise MediaError('请提供抖音官方 HTTPS 分享链接。')
    parsed = urlsplit(url)
    expected = None
    if parsed.hostname == 'v.douyin.com':
        if not re.fullmatch(r'/[A-Za-z0-9_-]{1,128}/?', parsed.path):
            raise MediaError('请提供完整的抖音短链接。')
    else:
        work = DY_WORK.fullmatch(parsed.path)
        if not work or work[1] != 'video':
            raise MediaError(NEED_DOUK)
        expected = work[2]
        url = f'https://www.iesdouyin.com/share/video/{expected}/'
    # 短链每一跳都限制在抖音官网。直接链接还要校验跳转前后的作品编号。
    with open_url(url, HOSTS[DOUYIN], '抖音分享页', user_agent=MOBILE_UA, timeout=15) as response:
        work = DY_WORK.fullmatch(urlsplit(response.geturl()).path)
        if not work or (expected and work[2] != expected):
            raise MediaError('抖音短链接未指向原作品，请重新复制。')
        if work[1] != 'video':
            raise MediaError(NEED_DOUK)
        raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise MediaError(NO_VIDEO)
        check_length(response, len(raw), '抖音分享页')
    return work[2], parse_page(raw.decode('utf-8-sig'), work[2])


def valid_duration(actual, expected, stream):
    # playwm 分享视频可包含约 3 秒的官方片尾，网页标注时长只计算正文。
    delta = actual - expected
    return (math.isfinite(actual) and actual > 0 and
            (abs(delta) <= 1.5 or (urlsplit(stream).path == '/aweme/v1/playwm/' and abs(delta - 3) <= 0.5)))


def download_public(url, output, callback):
    result = dict(platform=DOUYIN, url=url, status='failed', files=[])
    transferring = False
    try:
        callback('stage', message='正在读取抖音公开分享页…')
        work_id, (stream, duration, title) = resolve(url)
        label = ' '.join(re.sub(r'[\x00-\x1f<>:"/\\|?*]', ' ', title).split()).strip(' .')
        if len(label.encode('utf-8', 'replace')) > 140:
            label = re.split(r'(?<=[。！？])|\s+#', label, maxsplit=1)[0]
            label = label.encode('utf-8', 'replace')[:140].decode('utf-8', 'ignore').rstrip(' .')
        target = output / f'{label or "抖音"} [{work_id}].mp4'
        callback('stage', message='正在下载抖音公开视频…')
        transferring = True
        transfer([stream], VIDEO_HOSTS, target, callback)
        callback('stage', message='正在校验视频…')
        with target.open('rb') as file:
            if file.read(12)[4:8] != b'ftyp':
                raise MediaError('抖音未返回有效的 MP4 视频。')
        media = verify_video(target, local_only=True)
        if (not media.get('width') or not media.get('height') or
                not valid_duration(media['duration'], duration, stream)):
            raise MediaError('抖音视频画面或时长不完整，请重试。')
        result.update(status='success', files=[media])
    except Restricted as error:
        result.update(error_code='restricted', error=str(error))
    except RateLimited as error:
        result.update(error_code='rate_limited', error=str(error))
    except MediaError as error:
        result['error'] = str(error)
    except (OSError, HTTPException, ValueError, subprocess.SubprocessError):
        result['error'] = '抖音公开视频传输或校验失败，请重试。'
    if transferring and result['status'] == 'failed':
        result.setdefault('error_code', 'transfer_failed')
    return result


def download_one(url, output, callback, engine, timeout):
    """登录过优先用 DouK。没有登录时，公开单条作品无需访问 Chrome 钥匙串。"""
    try:
        signed_in = bool(engine.douk_settings().get('cookie'))
    except engine.DouKUnavailable:
        return download_public(url, output, callback)

    work = DY_WORK.fullmatch(urlsplit(url).path)
    is_note = bool(work and work[1] == 'note')
    if not signed_in and not is_note:
        public = download_public(url, output, callback)
        if public['status'] == 'success' or public.get('error_code'):
            return public

    callback('stage', message='正在通过 DouK 获取作品信息…')
    result = engine.download_one(DOUYIN, url, output, timeout)
    if (signed_in and not is_note and result.get('cookie_hint') and
            result.get('status') == 'failed' and not result.get('files')):
        public = download_public(url, output, callback)
        if public['status'] == 'success' or public.get('error_code'):
            return public
    return result
