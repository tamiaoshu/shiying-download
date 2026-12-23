"""短剧共用的匿名 HTTPS、分段传输与本地媒体校验。"""
from functools import lru_cache
import json
import math
import os
import re
import ssl
import subprocess
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from Runtime import WINDOWS, quiet_options, tool

USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36'


class MediaError(ValueError):
    """只向界面返回固定文案，不透传服务器正文或临时播放网址。"""


class RateLimited(MediaError):
    pass


def allowed(url, hosts):
    # 无前缀表示精确主机名，前导点限定为该域名的子域。
    if not isinstance(url, str) or not url.isascii() or re.search(r'[\x00-\x20\\\x7f]', url):
        return False
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        return bool(parsed.scheme == 'https' and host and parsed.netloc.lower() == host
                    and re.fullmatch(r'[a-z0-9.-]+', host)
                    and any(host.endswith(h) if h.startswith('.') else host == h for h in hosts))
    except ValueError:
        return False


class Redirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl, self.hosts):
            raise MediaError('片源跳转到未知站点，已停止本集。')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@lru_cache(maxsize=1)
def _windows_tls():
    # 部分 Windows 系统尚未下载完整的根证书。保留系统信任和显式配置，
    # 仅在此下载器内补充随包的公共根证书，不改系统证书库。
    context = ssl.create_default_context()
    if not os.environ.get('SSL_CERT_FILE'):
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    context.set_alpn_protocols(['http/1.1'])
    return context


def open_url(url, hosts, label, *, payload=None, timeout=30, user_agent=USER_AGENT):
    if not allowed(url, hosts):
        raise MediaError(f'{label}地址不受支持。')
    headers = {'User-Agent': user_agent, 'Accept-Encoding': 'identity'}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    # 不加载浏览器、Cookie 文件或应用内登录状态。
    request = Request(url, data=data, headers=headers)
    https = HTTPSHandler(context=_windows_tls()) if WINDOWS else HTTPSHandler()
    opener = build_opener(Redirect(hosts), https)
    for attempt in range(3):
        try:
            return opener.open(request, timeout=timeout)
        except HTTPError as error:
            error.close()
            if error.code == 429:
                raise RateLimited(f'{label}暂时限流，请稍后重试。') from None
            if error.code in (401, 403):
                raise MediaError(f'{label}拒绝访问，请在原站确认。') from None
            if error.code == 404:
                raise MediaError(f'{label}未找到这一集。') from None
            if attempt == 2 or error.code not in (408, 500, 502, 503, 504):
                raise MediaError(f'{label}请求失败（HTTP {error.code}）。') from None
        except (OSError, HTTPException) as error:
            if isinstance(getattr(error, 'reason', error), ssl.SSLCertVerificationError):
                raise MediaError(f'{label}证书验证失败，请检查系统时间和网络代理。') from None
            if attempt == 2:
                raise MediaError(f'{label}连接失败，请检查网络后重试。') from None
        time.sleep(0.5 * (attempt + 1))


def read(url, hosts, label, *, payload=None, timeout=25, limit=4_000_000):
    try:
        with open_url(url, hosts, label, payload=payload, timeout=timeout) as response:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise MediaError(f'{label}数据过大，已停止。')
            check_length(response, len(data), label)
            return data.decode('utf-8-sig')
    except (OSError, HTTPException, UnicodeError):
        raise MediaError(f'{label}读取失败，请重试。') from None


def check_length(response, size, label):
    length = response.headers.get('Content-Length', '')
    if (response.status != 200 or not size or
            (length and (not length.isdecimal() or len(length) > 15 or int(length) != size))):
        raise MediaError(f'{label}传输不完整，请重试。')


def verify(path, expected):
    from Universal import verify_video
    try:
        with path.open('rb') as f:
            if f.read(12)[4:8] != b'ftyp':
                raise MediaError('本集返回的内容不是 MP4 视频。')
        media = verify_video(path, local_only=True)
    except MediaError:
        raise
    except (ValueError, subprocess.SubprocessError):
        raise MediaError('本集无法通过视频校验，请重试。') from None
    if not media.get('audio') or not media.get('width') or not media.get('height'):
        raise MediaError('本集缺少画面或声音，请重试。')
    if (not math.isfinite(expected) or expected <= 0 or not math.isfinite(media['duration'])
            or abs(media['duration'] - expected) > 1.5):
        raise MediaError('本集时长与目录或播放列表不符，已停止保存。')
    return media


def transfer(urls, hosts, path, callback):
    """按顺序写入单个 MP4 或分片。进度始终按当集已收到的总字节数汇报。"""
    started = reported = time.monotonic()
    total = 0
    with path.open('wb') as stream:
        for url in urls:
            size = 0
            with open_url(url, hosts, '视频传输', timeout=60) as response:
                if response.headers.get_content_type() in ('text/html', 'application/json'):
                    raise MediaError('片源没有返回完整视频。')
                while chunk := response.read(256 * 1024):
                    stream.write(chunk)
                    size += len(chunk)
                    now = time.monotonic()
                    if now - reported >= 0.3:
                        callback('progress', downloaded=total + size, speed=int((total + size) / (now - started)))
                        reported = now
                check_length(response, size, '本集视频')
            total += size
    callback('progress', downloaded=total)


def playlist(url, hosts):
    """只处理两站实际提供的未加密 VOD。逐个核对分片，FFmpeg 不接触网络。"""
    text = read(url, hosts, '分集播放列表', timeout=60, limit=1_000_000)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or lines[0] != '#EXTM3U' or lines[-1] != '#EXT-X-ENDLIST':
        raise MediaError('未收到完整的分集播放列表。')
    parts, seconds, pending = [], 0.0, None
    for line in lines[1:]:
        if line.startswith('#EXTINF:'):
            raw = line.partition(':')[2].split(',')[0]
            if pending is not None or not re.fullmatch(r'[0-9]{1,4}(?:\.[0-9]+)?', raw) or float(raw) <= 0:
                raise MediaError('播放列表缺少有效的分片时长。')
            pending = float(raw)
        elif line.startswith(('#EXT-X-KEY:', '#EXT-X-SESSION-KEY:')):
            if line != '#EXT-X-KEY:METHOD=NONE':
                raise MediaError('本集为加密视频，当前无法下载。')
        elif line.startswith(('#EXT-X-BYTERANGE:', '#EXT-X-MAP:', '#EXT-X-GAP', '#EXT-X-STREAM-INF:')):
            raise MediaError('当前不支持这种分段视频格式。')
        elif not line.startswith('#'):
            segment = urljoin(url, line)
            if pending is None or not allowed(segment, hosts) or len(parts) >= 2000:
                raise MediaError('播放列表包含无效的分片地址。')
            parts.append(segment)
            seconds += pending
            pending = None
    if not parts or pending is not None:
        raise MediaError('未收到完整的视频分片列表。')
    return parts, seconds


def remux(parts, hosts, path, callback):
    ts = path.with_suffix('.ts')
    try:
        transfer(parts, hosts, ts, callback)
        callback('stage', message='正在合并视频分片…')
        result = subprocess.run(
            [tool('ffmpeg'), '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
             '-f', 'mpegts', '-i', str(ts), '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy',
             '-movflags', '+faststart', '-n', str(path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=120, **quiet_options())
        if result.returncode:
            raise MediaError('视频分片合并失败，请重试本集。')
    except subprocess.TimeoutExpired:
        raise MediaError('合并分片超时，请重试本集。') from None
    finally:
        ts.unlink(missing_ok=True)
