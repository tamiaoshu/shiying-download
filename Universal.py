"""多网站下载接口：复用 yt-dlp 的站点解析、音画合并和真实进度。"""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import NetShort
import DramaCatalog
from urllib.parse import urlsplit, parse_qs, urlencode, urlunsplit
from urllib.request import getproxies
from Runtime import tool, site_cookie, quiet_options
from DramaGo import PLATFORM as DRAMAGO, episode_url as dramago_episode_url, parse_page as dramago_page

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).with_name('vendor')))
import yt_dlp
from yt_dlp.postprocessor import PostProcessor
from Xiaohongshu import normalize_url as normalize_xhs_url, ShiyingXiaoHongShuIE

URL_PATTERN = re.compile(r'https?://[^\s<>"，。；！？，、（）《》「」『』]+')


def matches(host, domain):
    return host == domain or host.endswith('.' + domain)


def netshort_from_text(text):
    matches = {}
    for raw in URL_PATTERN.findall(text.replace('https\\://', 'https://')):
        if parsed := NetShort.parse_page(raw.rstrip('!?,.;:)]}')):
            matches.setdefault(parsed[0], parsed)
    if len(matches) > 1:
        raise ValueError('一次请只粘贴一部 NetShort 短剧。')
    return next(iter(matches.values()), None)


def drama_from_text(text):
    pages = {}
    for raw in URL_PATTERN.findall(text.replace('https\\://', 'https://')):
        url = raw.rstrip('!?,.;:)]}')
        try:
            site = DramaCatalog.DOMAINS.get(urlsplit(url).hostname)
        except ValueError:
            continue
        if site:
            page = DramaCatalog.parse_page(url)
            if not page:
                raise ValueError(f'请粘贴 {site} 官网的剧集页或分集页链接。')
            pages.setdefault(page.series, page)
    if len(pages) > 1:
        raise ValueError('整剧下载一次只能识别一部剧。')
    return next(iter(pages.values()), None)


def links_from_text(text, douk):
    text = text.replace('https\\://', 'https://').replace('http\\://', 'http://')
    found, seen = [], set()
    # 内部地址只由红果剧集入口或技能显式生成，不把任意数字识别为整剧。
    for raw in re.findall(r'hongguo://[^\s<>"，。；！？，、（）]+', text):
        try:
            p = urlsplit(raw.rstrip('!?,.;:)]}'))
            q = parse_qs(p.query, keep_blank_values=True)
            valid_episode = not q or (set(q) == {'episode'} and len(q['episode']) == 1
                and re.fullmatch(r'[1-9]\d{0,3}', q['episode'][0]))
            if p.netloc == 'series' and not p.fragment and re.fullmatch(r'/\d{6,30}/?', p.path) and valid_episode:
                if raw not in seen:
                    found.append(('红果', raw)); seen.add(raw)
        except ValueError:
            continue
    for raw in URL_PATTERN.findall(text):
        url = raw.rstrip('!?,.;:)]}')
        try:
            parsed = urlsplit(url)
            host = (parsed.hostname or '').lower()
            if not host or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
                continue
            try:
                if not ipaddress.ip_address(host).is_global:
                    continue
            except ValueError:
                if host == 'localhost' or host.endswith(('.local', '.localhost')):
                    continue
        except ValueError:
            continue
        if matches(host, 'douyin.com') or matches(host, 'iesdouyin.com') or matches(host, 'tiktok.com'):
            if host in ('tiktok.com', 'www.tiktok.com', 'm.tiktok.com') and re.fullmatch(r'/shortdrama/episode/\d+/[1-9]\d*/?', parsed.path):
                url = urlunsplit(('https', 'www.tiktok.com', parsed.path, '', ''))
                if url not in seen:
                    found.append(('TikTok短剧', url))
                    seen.add(url)
                continue
            items = douk.links_from_text(url)
            if not items:
                continue
            platform, url = items[0]
        elif matches(host, 'netshort.com'):
            episode = NetShort.parse_page(url)
            if not episode:
                continue
            platform, url = NetShort.PLATFORM, NetShort.episode_url(*episode)
        elif host in DramaCatalog.DOMAINS:
            page = DramaCatalog.parse_page(url)
            if not page:
                continue
            platform, url = page.platform, page.clean_link(url)
        elif host == 'dramago.watch':
            episode = dramago_page(url)
            if not episode or type(episode[1]) is not int:
                continue
            platform, url = DRAMAGO, dramago_episode_url(*episode)
        elif host in ('xiaohongshu.com', 'www.xiaohongshu.com', 'xhslink.com', 'www.xhslink.com', 'xhslink.cn', 'www.xhslink.cn'):
            platform = '小红书'
            url = normalize_xhs_url(url)
            if not url:
                continue
        elif matches(host, 'youtube.com') or host == 'youtu.be':
            platform = 'YouTube'
            parts = parsed.path.strip('/').split('/')
            query = parse_qs(parsed.query)
            video = parts[0] if host == 'youtu.be' and parts else (query.get('v') or [''])[0]
            if not video and len(parts) >= 2 and parts[0] in ('shorts', 'embed', 'live'):
                video = parts[1]
            if not re.fullmatch(r'[\w-]{11}', video):
                continue
            url = 'https://www.youtube.com/watch?' + urlencode({'v': video})
        elif matches(host, 'bilibili.com') or host == 'b23.tv':
            platform = 'B站'
            if host != 'b23.tv' and not (re.search(r'/video/(BV[\w]+|av\d+)', parsed.path, re.I) or 'bvid' in parse_qs(parsed.query)):
                continue
            if host != 'b23.tv':
                keep = {k: v for k, v in parse_qs(parsed.query).items() if k in ('p', 'bvid')}
                url = urlunsplit(('https', parsed.netloc, parsed.path, urlencode(keep, doseq=True), ''))
        elif any(matches(host, domain) for domain in ('fqnovel.com', 'fanqienovel.com', 'snssdk.com')) and (
                any(k in parse_qs(parsed.query) for k in ('video_series_id', 'series_id', 'schemeParams'))
                or '/share' in parsed.path.lower() or re.search(r'/player/\d+', parsed.path)):
            platform = '红果'
        elif matches(host, 'kuaishou.com') or matches(host, 'kuaishou.cn'):
            platform = '快手'
            if host != 'v.kuaishou.com' and not (re.search(r'/(?:short-video|photo|f)/[\w-]+', parsed.path) or parse_qs(parsed.query).get('photoId')):
                continue
        elif host == 'weixin.qq.com' and re.fullmatch(r'/sph/[\w-]+/?', parsed.path):
            platform = '微信视频号'
            url = urlunsplit(('https', host, parsed.path, '', ''))
        elif host == 'channels.weixin.qq.com' and parsed.path.startswith('/web/pages/feed'):
            platform = '微信视频号'
        else:
            platform = next((label for domain, label in (
                ('vimeo.com', 'Vimeo'), ('dailymotion.com', 'Dailymotion'), ('weibo.com', '微博'),
                ('weibo.cn', '微博'), ('ixigua.com', '西瓜视频'), ('x.com', 'X'),
                ('twitter.com', 'X'), ('instagram.com', 'Instagram'), ('facebook.com', 'Facebook'),
                ('youku.com', '优酷'), ('qq.com', '腾讯视频'), ('mgtv.com', '芒果TV'),
                ('iqiyi.com', '爱奇艺')) if matches(host, domain)), host)
        if url not in seen:
            found.append((platform, url))
            seen.add(url)
    return found


class QuietLogger:
    def __init__(self):
        self.errors = []
    def debug(self, message): pass
    def info(self, message): pass
    def warning(self, message): pass
    def error(self, message): self.errors.append(str(message))


def verify_video(path, *, local_only=False):
    protocols = ['-protocol_whitelist', 'file'] if local_only else []
    probe = subprocess.run([tool('ffprobe'), '-v', 'error', *protocols, '-show_entries',
                            'format=duration:stream=codec_type,width,height', '-of', 'json', str(path)],
                           capture_output=True, text=True, timeout=60, **quiet_options())
    if probe.returncode:
        raise ValueError('媒体校验失败')
    data = json.loads(probe.stdout)
    video = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), None)
    duration = float(data.get('format', {}).get('duration') or 0)
    if not video or duration <= 0 or path.stat().st_size == 0:
        raise ValueError('文件没有有效视频')
    return {'path': str(path), 'bytes': path.stat().st_size, 'width': video.get('width'),
            'height': video.get('height'), 'duration': duration,
            'audio': any(s.get('codec_type') == 'audio' for s in data.get('streams', []))}


def import_site_cookie(ydl, platform):
    # 只读取用户明确允许的两个站点，Cookie 留在内存中，不写入应用或下载目录。
    domain = {'B站': 'bilibili.com', 'YouTube': 'youtube.com'}[platform]
    jar = site_cookie(domain)
    count = 0
    for cookie in jar:
        if matches(cookie.domain.lstrip('.'), domain):
            ydl.cookiejar.set_cookie(cookie)
            count += 1
    return count


def error_message(message):
    # 仅透传固定的适配提示，原始响应和带令牌的链接仍不进入界面日志。
    for hint in (
        '小红书返回的笔记与链接不一致。',
        '小红书要求登录或验证，请在浏览器确认该笔记可播放后重新复制分享链接。',
        '小红书未返回笔记信息，请重新复制分享链接；若页面要求验证，请先完成验证。',
        '这是一篇小红书图文笔记，请提供视频笔记链接。',
        '小红书未返回可下载的视频地址，请确认笔记可播放并重新复制分享链接。',
    ):
        if hint in message:
            return hint
    lower = message.lower()
    if 'unsupported url' in lower or 'no video formats found' in lower:
        return '这个网址暂不支持下载，或页面中没有可下载的视频。'
    if any(t in lower for t in ('sign in', 'login', 'cookies', 'not a bot', 'confirm your age', 'log in')):
        return '网站要求登录或验证，请先在 Chrome 中打开该视频并完成验证，再重试。'
    if any(t in lower for t in ('drm', 'premium', 'paid', 'members-only', 'subscription')):
        return '该视频需要会员权限或使用了加密保护，当前无法下载。'
    if any(t in lower for t in ('403', '412', '-352', '429', 'geo', 'not available in your country')):
        return '网站限制了当前请求，请确认 Chrome 可播放该视频，或稍后重试。'
    if any(t in lower for t in ('timed out', 'connection', 'proxy', 'resolve')):
        return '网络连接失败，请检查本机网络和代理后重试。'
    return '下载未完成，请确认链接可播放、网络连接正常后重试。'


def download_one(platform, url, output, callback, use_browser=True):
    output.mkdir(parents=True, exist_ok=True)
    result = {'platform': platform, 'url': url, 'status': 'failed', 'files': []}
    logger = QuietLogger()
    saved = []
    last_update = [0.0]
    completed = {}
    last_stage = ['']

    def stage(message):
        if last_stage[0] != message:
            last_stage[0] = message
            callback('stage', message=message)

    def progress(data):
        now = time.monotonic()
        if data.get('status') == 'downloading' and now - last_update[0] >= 0.4:
            last_update[0] = now
            done = data.get('downloaded_bytes', 0)
            total = data.get('total_bytes') or data.get('total_bytes_estimate')
            callback('progress', downloaded=sum(completed.values()) + done,
                     speed=data.get('speed'))
        elif data.get('status') == 'finished':
            completed[data.get('filename', '')] = data.get('downloaded_bytes') or data.get('total_bytes') or 0
            stage('正在合并音画并检查文件…')

    class CollectFile(PostProcessor):
        def run(self, info):
            path = info.get('filepath') or self._downloader.prepare_filename(info)
            saved.append(Path(path))
            return [], info

    def filter_video(info, *, incomplete=False):
        if info.get('is_live') or info.get('live_status') in ('is_live', 'is_upcoming'):
            return '暂不支持下载正在直播或尚未开始的视频'
        return None

    options = {
        'quiet': True, 'no_warnings': True, 'logger': logger, 'noprogress': True,
        'noplaylist': True, 'playlist_items': '1', 'skip_unavailable_fragments': False,
        'socket_timeout': 15, 'retries': 2, 'fragment_retries': 2, 'extractor_retries': 1,
        'outtmpl': str(output / '%(title).150B [%(id)s].%(ext)s'),
        'format': 'bv*+ba/b', 'merge_output_format': 'mp4',
        'format_sort': ['res', 'vcodec:h264', 'acodec:aac'],
        'ffmpeg_location': str(Path(tool('ffmpeg')).parent),
        'js_runtimes': {'node': {'path': tool('node')}},
        'cachedir': False, 'overwrites': False, 'restrictfilenames': False,
        'progress_hooks': [progress], 'match_filter': filter_video,
        'postprocessor_hooks': [lambda data: stage('正在合并音画并检查文件…')],
        'proxy': '' if platform == 'B站' else (getproxies().get('https') or getproxies().get('http') or ''),
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            if platform == '小红书':
                ydl.add_info_extractor(ShiyingXiaoHongShuIE(ydl))
            ydl.add_post_processor(CollectFile(ydl), when='after_move')
            if use_browser and platform in ('B站', 'YouTube'):
                callback('stage', message='正在读取 Chrome 登录状态…')
                try:
                    import_site_cookie(ydl, platform)
                except Exception:
                    # 无 Cookie 时仍尝试公开链接，不扩大到其他浏览器或站点。
                    callback('stage', message='未读取到 Chrome 登录，正在尝试公开访问…')
            callback('stage', message='正在获取视频信息…')
            info = ydl.extract_info(url, download=False,
                                    ie_key=ShiyingXiaoHongShuIE.ie_key() if platform == '小红书' else None)
            if not info:
                raise ValueError('没有取得视频信息')
            if info.get('_type') in ('playlist', 'multi_video'):
                result['error'] = '请粘贴单个视频的网址；B站多分P视频请带上对应的 p 参数。'
                return result
            if filter_video(info):
                result['error'] = '暂不支持下载正在直播或尚未开始的视频。'
                return result
            callback('stage', message='正在下载视频与声音…')
            ydl.process_info(info)
        result['files'] = [verify_video(p) for p in dict.fromkeys(saved) if p.is_file()]
        if result['files']:
            result['status'] = 'success'
        else:
            result['error'] = '没有生成完整视频文件，请稍后重试。'
    except Exception as exc:
        # 只把分类后的说明交给界面，原始响应和 Cookie 不写入日志。
        result['error'] = error_message(str(exc) + ' '.join(logger.errors))
    return result
