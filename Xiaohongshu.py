"""小红书公开分享页适配；传输、重试和媒体检查仍由现有 yt-dlp 流程负责。"""
import re
from urllib.parse import urlsplit, urlunsplit

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import ExtractorError, float_or_none, int_or_none, js_to_json, url_or_none


MOBILE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) '
             'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1')
NOTE_PATH = re.compile(r'/(?:explore|discovery/item|user/profile/[\da-f]{24})/([\da-f]{24})/?$')


def normalize_url(url):
    """只接受单篇笔记；必须保留 xsec_token 等分享参数。"""
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower()
    if parsed.username or parsed.password or parsed.port not in (None, 80, 443):
        return None
    if host in ('xhslink.com', 'www.xhslink.com', 'xhslink.cn', 'www.xhslink.cn'):
        if re.fullmatch(r'/(?:[A-Za-z]/)?[A-Za-z0-9]+/?', parsed.path):
            return urlunsplit(('https', host, parsed.path, parsed.query, ''))
    elif host in ('xiaohongshu.com', 'www.xiaohongshu.com'):
        match = NOTE_PATH.fullmatch(parsed.path)
        if match:
            return urlunsplit(('https', 'www.xiaohongshu.com',
                               '/discovery/item/' + match[1], parsed.query, ''))
    return None


def note_from_state(state, note_id):
    # 新移动分享页与桌面页的数据路径不同，均只提取当前笔记。
    mobile = state.get('noteData', {}).get('data', {}).get('noteData')
    if isinstance(mobile, dict) and mobile.get('noteId'):
        if note_id and mobile['noteId'] != note_id:
            raise ExtractorError('小红书返回的笔记与链接不一致。', expected=True)
        return mobile
    return state.get('note', {}).get('noteDetailMap', {}).get(note_id, {}).get('note') or {}


class ShiyingXiaoHongShuIE(InfoExtractor):
    _VALID_URL = r'https?://(?:(?:www\.)?xiaohongshu\.com/(?:explore|discovery/item)/|(?:www\.)?xhslink\.(?:cn|com)/(?:[A-Za-z]/)?)(?P<id>[A-Za-z0-9]+)'
    IE_DESC = '黑喵小红书公开分享页'

    def _real_extract(self, url):
        display_id = self._match_id(url)
        headers = {'User-Agent': MOBILE_UA, 'Referer': 'https://www.xiaohongshu.com/'}
        webpage, response = self._download_webpage_handle(url, display_id, headers=headers)
        if '/login' in urlsplit(response.url).path:
            raise ExtractorError('小红书要求登录或验证，请在浏览器确认该笔记可播放后重新复制分享链接。', expected=True)
        match = NOTE_PATH.fullmatch(urlsplit(response.url).path)
        note_id = match[1] if match else (display_id if len(display_id) == 24 else None)
        state = self._search_json(r'window\.__INITIAL_STATE__\s*=', webpage,
                                  '笔记信息', display_id, transform_source=js_to_json)
        note = note_from_state(state, note_id)
        if not note:
            raise ExtractorError('小红书未返回笔记信息，请重新复制分享链接；若页面要求验证，请先完成验证。', expected=True)
        if note.get('type') != 'video':
            raise ExtractorError('这是一篇小红书图文笔记，请提供视频笔记链接。', expected=True)
        note_id = note.get('noteId') or note_id
        video = note.get('video') or {}
        formats = []
        for codec, streams in (video.get('media', {}).get('stream') or {}).items():
            for stream in streams:
                for index, address in enumerate([stream.get('masterUrl'), *(stream.get('backupUrls') or [])]):
                    if not url_or_none(address):
                        continue
                    formats.append({
                        'format_id': f'{codec}-{stream.get("qualityType", "video")}-{index}',
                        'url': address, 'ext': 'mp4',
                        'width': int_or_none(stream.get('width')), 'height': int_or_none(stream.get('height')),
                        'fps': int_or_none(stream.get('fps')), 'vcodec': stream.get('videoCodec'),
                        'acodec': stream.get('audioCodec'), 'filesize': int_or_none(stream.get('size')),
                        'tbr': float_or_none(stream.get('avgBitrate'), scale=1000),
                    })
        if not formats:
            raise ExtractorError('小红书未返回可下载的视频地址，请确认笔记可播放并重新复制分享链接。', expected=True)
        return {
            'id': note_id, 'title': note.get('title') or note_id,
            'description': note.get('desc'), 'uploader': (note.get('user') or {}).get('nickName'),
            'formats': formats, 'http_headers': headers,
            'duration': float_or_none(video.get('capa', {}).get('duration')),
        }
