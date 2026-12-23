#!/usr/bin/env python3
"""调用本机 DouK 5.8 下载链接；敏感配置只在本机的临时目录中使用。"""
import argparse
from contextlib import closing
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, parse_qs, urlunsplit

APP = Path.home() / 'Applications/DouK-Downloader'
DEFAULT_OUTPUT = Path.home() / 'Downloads/黑喵下崽'
MEDIA = {'.mp4', '.mov', '.webm', '.jpg', '.jpeg', '.png', '.webp', '.gif'}
URL_PATTERN = re.compile(r'https?://[^\s<>"\u3000，。；！？，、（）《》「」『』]+')


def links_from_text(text):
    """仅接收两个平台的作品页和官方短链接，不将主页误作整号下载。"""
    found = []
    for raw in URL_PATTERN.findall(text):
        url = raw.rstrip('，。；！!？?、）)]}》」』：;')
        p = urlsplit(url)
        host = (p.hostname or '').lower()
        if p.username or p.password or p.port not in (None, 80, 443):
            continue
        platform = None
        if host in {'douyin.com', 'www.douyin.com', 'v.douyin.com', 'iesdouyin.com', 'www.iesdouyin.com'}:
            platform = '抖音'
            modal = parse_qs(p.query).get('modal_id', [''])[0]
            if modal.isdigit():
                url = 'https://www.douyin.com/video/' + modal
            elif host != 'v.douyin.com' and not re.search(r'/(?:video|note)/(\d+)', p.path):
                continue
        elif host in {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com'}:
            platform = 'TikTok'
            if host not in {'vm.tiktok.com', 'vt.tiktok.com'} and not re.search(r'/(?:video|photo)/\d+|^/t/[^/]+', p.path):
                continue
        if platform:
            # 分享追踪参数不影响下载，去掉它们可合并重复作品链接。
            p = urlsplit(url)
            url = urlunsplit((p.scheme, p.netloc, p.path, '', ''))
            item = (platform, url)
            if item not in found:
                found.append(item)
    return found


class DouKUnavailable(RuntimeError):
    """组件缺失或没有完成首次启动，不应归咎于网络或 Chrome 登录。"""


def douk_settings():
    binary = APP / 'DouK-Downloader'
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise DouKUnavailable('请先在 ~/Applications/DouK-Downloader 安装 DouK 5.8 并运行一次。')
    volume = APP / 'Volume'
    try:
        settings = json.loads((volume / 'settings.json').read_text(encoding='utf-8-sig'))
        uri = (volume / 'DouK-Downloader.db').as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            ready = db.execute("SELECT VALUE FROM config_data WHERE NAME='Disclaimer'").fetchone()
            db.execute("SELECT VALUE FROM option_data WHERE NAME='Language'")
        if not isinstance(settings, dict) or ready != (1,):
            raise ValueError
        return settings
    except (OSError, ValueError, sqlite3.Error):
        raise DouKUnavailable('DouK 配置不可用，请打开 DouK 5.8 完成首次设置后重试。') from None


def refresh_cookie():
    """仅从 Chrome Default 读取抖音 Cookie，不输出值，不读取其他站点。"""
    config = douk_settings()
    try:
        import browser_cookie3
    except ImportError:
        raise RuntimeError('当前 Python 缺少 browser_cookie3；请用本机 Hermes 的 Python 运行刷新命令。')
    profile = Path.home() / 'Library/Application Support/Google/Chrome/Default'
    cookie_file = profile / 'Cookies'
    if not cookie_file.exists():
        cookie_file = profile / 'Network/Cookies'
    try:
        jar = browser_cookie3.chrome(cookie_file=str(cookie_file), domain_name='.douyin.com')
    except Exception:
        raise RuntimeError('未能读取 Chrome 的抖音 Cookie；请检查本机登录状态或钥匙串授权。') from None
    cookies = {c.name: c.value for c in jar if c.domain == 'douyin.com' or c.domain.endswith('.douyin.com')}
    if not any(cookies.get(k) for k in ('sessionid', 'sessionid_ss', 'sid_guard')):
        raise RuntimeError('Chrome 中没有可用的抖音登录 Cookie，请先在 Chrome 登录抖音。')
    path = APP / 'Volume/settings.json'
    config['cookie'] = '; '.join(k + '=' + v for k, v in cookies.items())
    # 原子替换；临时文件同样仅允许当前用户读写。
    fd, temp = tempfile.mkstemp(prefix='.settings-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(config, f, ensure_ascii=False, indent=4)
            f.write('\n')
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return len(cookies)


def prepare_runtime(folder, output):
    """隔离配置及下载记录，保留主程序的设置和历史记录。"""
    settings = douk_settings()
    for item in APP.iterdir():
        if item.name == 'Volume':
            continue
        target = folder / item.name
        if item.name == 'DouK-Downloader':
            try:
                os.link(item, target)
            except OSError:
                shutil.copy2(item, target)
        else:
            target.symlink_to(item, target_is_directory=item.is_dir())
    volume = folder / 'Volume'
    volume.mkdir(mode=0o700)
    # DouK 会清理文件夹名称开头的点；固定子目录确保成片留在任务目录内。
    settings.update(root=str(output), folder_name='media',
                    run_command='', storage_format='', max_retry=2,
                    download=True, folder_mode=False)
    fd = os.open(volume / 'settings.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(settings, f, ensure_ascii=False)
    src = sqlite3.connect((APP / 'Volume/DouK-Downloader.db').as_uri() + '?mode=ro', uri=True)
    dest = sqlite3.connect(volume / 'DouK-Downloader.db')
    try:
        src.backup(dest)
        dest.execute("UPDATE config_data SET VALUE=0 WHERE NAME IN ('Logger','Record')")
        dest.execute("UPDATE option_data SET VALUE='zh_CN' WHERE NAME='Language'")
        dest.commit()
    finally:
        dest.close()
        src.close()


def inspect_media(path):
    item = {'path': str(path), 'bytes': path.stat().st_size}
    if not item['bytes']:
        raise RuntimeError('下载文件为空。')
    if path.suffix.lower() in {'.mp4', '.mov', '.webm'}:
        probe = shutil.which('ffprobe') or '/opt/homebrew/bin/ffprobe'
        if not Path(probe).exists():
            raise RuntimeError('缺少 ffprobe，无法验证视频文件。')
        r = subprocess.run([probe, '-v', 'error', '-show_entries',
                            'format=duration:stream=codec_type,codec_name,width,height',
                            '-of', 'json', str(path)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise RuntimeError('视频文件检查失败。')
        data = json.loads(r.stdout)
        videos = [s for s in data.get('streams', []) if s.get('codec_type') == 'video']
        duration = float(data.get('format', {}).get('duration', 0))
        if not videos or duration <= 0:
            raise RuntimeError('文件没有有效的视频画面或时长。')
        item.update(width=videos[0].get('width'), height=videos[0].get('height'),
                    duration=duration, audio=any(s.get('codec_type') == 'audio' for s in data['streams']))
    return item


def download_one(platform, url, output, timeout):
    output.mkdir(parents=True, exist_ok=True)
    result = {'platform': platform, 'url': url, 'status': 'failed', 'files': []}
    before = {str(p): (p.stat().st_size, p.stat().st_mtime_ns)
              for p in output.rglob('*') if p.is_file()}
    with tempfile.TemporaryDirectory(prefix='douk-skill-') as tmp:
        runtime = Path(tmp)
        try:
            prepare_runtime(runtime, output)
        except DouKUnavailable as error:
            return {**result, 'error_code': 'douk_unavailable', 'error': str(error)}
        # 两个平台均只走官方内置下载模式，不调用第三方解析服务。
        menu = '2' if platform == '抖音' else '13'
        inputs = '5\n' + menu + '\n1\n' + url + '\nq\n'
        try:
            proc = subprocess.run([str(runtime / 'DouK-Downloader')], cwd=runtime,
                                  input=inputs, capture_output=True, text=True,
                                  timeout=timeout, errors='replace',
                                  env={**os.environ, 'NO_COLOR': '1', 'TERM': 'dumb'})
        except subprocess.TimeoutExpired:
            result['error'] = '下载超时；请检查网络或代理。'
            return result
        text = proc.stdout + proc.stderr
        changed = [p for p in output.rglob('*') if p.is_file() and p.suffix.lower() in MEDIA
                   and before.get(str(p)) != (p.stat().st_size, p.stat().st_mtime_ns)]
        try:
            result['files'] = [inspect_media(p) for p in sorted(changed)]
        except (RuntimeError, ValueError, subprocess.TimeoutExpired):
            result['error'] = '下载文件未通过媒体检查。'
            return result
        if result['files'] and proc.returncode == 0 and '文件下载成功' in text:
            result['status'] = 'success'
        elif 'Cookie' in text and ('更新 Cookie' in text or '获取作品数据失败' in text):
            result['error'] = '未取得视频信息；请刷新该平台 Cookie 后重试，仍失败时检查签名或风控。'
            result['cookie_hint'] = True
        elif '提取作品 ID 失败' in text:
            result['error'] = '无法识别作品；请提供视频页面链接或完整官方短链接。'
        elif '跳过' in text:
            result['error'] = '本次未产生新文件，可能已有同名文件；请使用新的输出目录重试。'
        else:
            # 原始程序输出可能包含签名或会话信息，不直接打印或写入报告。
            result['error'] = '未完成下载；请检查链接可访问性、登录状态和网络代理。'
    return result


def main():
    """命令行与原生工具复用同一分流、校验、保存目录和下载记录。"""
    parser = argparse.ArgumentParser(description='通过黑喵下崽保存多平台视频到本地。')
    parser.add_argument('texts', nargs='*', help='作品链接或完整分享文本')
    parser.add_argument('--output', type=Path, help='本次保存目录；默认使用黑喵下崽设置')
    parser.add_argument('--refresh-douyin-cookie', action='store_true', help='仅刷新本机 Chrome 的抖音登录')
    parser.add_argument('--timeout', type=int, default=600, help='抖音单链接超时秒数，其他平台采用各自的合理上限')
    parser.add_argument('--hongguo-series', help='红果剧集编号')
    parser.add_argument('--episode', type=int, help='指定红果单集编号')
    parser.add_argument('--all-episodes', action='store_true', help='明确下载指定红果剧集的全部分集')
    args = parser.parse_args()
    if args.refresh_douyin_cookie:
        count = refresh_cookie()
        print(json.dumps({'status': 'cookie_refreshed', 'platform': '抖音', 'count': count}, ensure_ascii=False), flush=True)
        if not args.texts and not args.hongguo_series:
            return 0
    texts = list(args.texts)
    if args.hongguo_series:
        if not re.fullmatch(r'[0-9]{6,30}', args.hongguo_series):
            parser.error('红果剧集编号必须为 6–30 位数字。')
        if args.all_episodes == (args.episode is not None):
            parser.error('请指定 --episode 集号，或明确使用 --all-episodes。')
        if args.episode is not None and not 1 <= args.episode <= 9999:
            parser.error('集号必须为 1–9999。')
        texts.append('hongguo://series/' + args.hongguo_series + ('' if args.all_episodes else '?episode=' + str(args.episode)))
    elif args.episode is not None or args.all_episodes:
        parser.error('请同时指定 --hongguo-series。')
    if not texts:
        parser.error('请提供作品链接或完整分享文本。')
    bundle = '黑喵下崽.app/Contents/Resources/Runner.py'
    runner = Path.home() / 'Applications' / bundle
    if not runner.is_file():
        runner = Path('/Applications') / bundle
    if not runner.is_file():
        runner = Path.home() / 'Applications/拾影下载.app/Contents/Resources/Runner.py'
    if not runner.is_file():
        raise RuntimeError('未找到黑喵下崽，请先安装本机应用。')
    request = {'text': '\n'.join(texts), 'timeout': max(1, args.timeout)}
    if args.output:
        request['output'] = str(args.output.expanduser().resolve())
    # 只传 JSON 标准输入，不将分享文本拼成命令；Cookie 不出现在参数中。
    child = subprocess.Popen([sys.executable, '-u', str(runner)], stdin=subprocess.PIPE,
                             env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    try:
        child.communicate((json.dumps(request, ensure_ascii=False) + '\n').encode())
        return child.returncode
    except KeyboardInterrupt:
        child.terminate()
        child.wait(timeout=10)
        return 130


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, OSError, sqlite3.Error, ValueError) as exc:
        # 不输出异常原文，避免第三方异常将密钥或 Cookie 带入对话。
        if isinstance(exc, RuntimeError):
            message = str(exc)
        else:
            message = '本机环境或配置读取失败，请检查程序、目录权限和 Chrome 登录状态。'
        print(json.dumps({'status': 'error', 'error': message}, ensure_ascii=False))
        sys.exit(1)
