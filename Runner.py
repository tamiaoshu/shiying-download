#!/usr/bin/env python3
"""原生窗口与现有下载器之间的逐行事件接口。"""
import importlib.util
import json
from pathlib import Path
import signal
import sys
import tempfile

sys.dont_write_bytecode = True

spec = importlib.util.spec_from_file_location('douk_engine', Path(__file__).with_name('download.py'))
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)

from Universal import drama_from_text, links_from_text, netshort_from_text, download_one as download_website
import DramaCatalog
import DramaDownload
from DramaMedia import MediaError, RateLimited
import NetShort
from Channels import download_one as download_channels
from TikTok import download_one as download_tiktok
from TikTokSeries import existing_episode
from DramaGo import PLATFORM as DRAMAGO, download_one as download_dramago, lookup_series as lookup_dramago, parse_page as dramago_page
from Runtime import WINDOWS, set_site_session
from Storage import saved_output, publish, save_history


def emit(event, **data):
    print(json.dumps({'event': event, **data}, ensure_ascii=False), flush=True)


def cancel(signum, frame):
    raise KeyboardInterrupt


def local_tiktok_result(output, url):
    existing = existing_episode(output, url)
    if existing:
        return {'platform': 'TikTok短剧', 'url': url, 'status': 'success',
                'files': [existing], 'reused': True}
    return None


signal.signal(signal.SIGTERM, cancel)


def main():
    request = json.loads(sys.stdin.readline())
    if request.get('mode') == 'check_local_tiktok':
        output = Path(request.get('output') or saved_output()).expanduser().resolve()
        matches = []
        if output.is_dir():
            for url in dict.fromkeys(request.get('text', '').splitlines()):
                if (result := local_tiktok_result(output, url)):
                    matches.append(result)
        emit('local_tiktok', matches=matches)
        return 0
    set_site_session(request.get('site_session'))
    if request.get('mode') == 'video_collection':
        from Collections import BrowserVideoRequired, lookup_collection
        try:
            collection = lookup_collection(request.get('text', ''), engine=engine,
                                           use_browser=request.get('use_browser') == 'true',
                                           browser_playlist=request.get('browser_playlist'))
        except BrowserVideoRequired as error:
            emit('video_collection', browser_video=error.url)
            return 0
        except ValueError as error:
            emit('error', message=str(error))
            return 1
        emit('video_collection', collection=collection)
        return 0
    if request.get('mode') == 'tiktok_series_search':
        from TikTokSearch import search_series
        try:
            matches = search_series(request.get('text', ''), request.get('known', []))
        except ValueError as error:
            emit('error', message=str(error))
            return 1
        emit('tiktok_series_search', **matches)
        return 0
    if request.get('mode') == 'tiktok_series':
        from TikTokSeries import lookup_series
        try:
            text = request.get('text', '').strip()
            public_source = dramago_page(text)
            netshort = netshort_from_text(text)
            page = drama_from_text(text)
            if page and (netshort or public_source):
                raise ValueError('整剧下载一次只能识别一部剧。')
            if page:
                series = page.select()[0].preview()
            elif netshort:
                series = NetShort.lookup_series(*netshort)
            elif public_source:
                series = lookup_dramago(public_source[0])
            elif 'netshort.com/' in text.lower():
                raise ValueError('请粘贴 NetShort 官网的分集页或全集目录链接。')
            else:
                series = lookup_series(text, use_browser=request.get('use_browser') == 'true')
        except ValueError as error:
            emit('error', message=str(error))
            return 1
        emit('tiktok_series', **series)
        return 0
    if request.get('mode') == 'refresh':
        try:
            engine.refresh_cookie()
        except FileNotFoundError:
            emit('error', message='没有找到抖音下载组件配置，请先安装并初始化 DouK。')
            return 1
        except Exception as error:
            message = '无法更新抖音登录，请检查 Chrome 默认个人资料的登录和访问授权。'
            if not WINDOWS and isinstance(error, engine.DouKUnavailable):
                message = str(error)
            emit('error', message=message)
            return 1
        emit('refreshed', message='抖音登录状态已从 Chrome 更新。')
        return 0
    if request.get('mode') == 'refresh_tiktok':
        from Runtime import site_cookie
        try:
            cookies = site_cookie('tiktok.com')
        except Exception:
            emit('error', message='无法读取 TikTok 登录状态，请检查浏览器授权或导入的文件。')
            return 1
        names = {c.name for c in cookies if c.value}
        if any(k in names for k in ('sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard')):
            emit('refreshed', message='已检测到 TikTok 账号登录。')
            return 0
        if any(k in names for k in ('msToken', 'ttwid')):
            emit('refreshed', message='已读取 TikTok 网页会话，尚未检测到账号登录。')
            return 0
        emit('error', message='未检测到 TikTok 会话，请先登录，或检查导入的文件。')
        return 1
    links = links_from_text(request.get('text', ''), engine)
    if request.get('mode') == 'resolve':
        items, warning = DramaCatalog.resolve_links(links)
        emit('resolved', links=items, message=warning)
        return 0
    if not links:
        emit('error', message='没有找到视频链接。请粘贴小红书、红果、TikTok、抖音、快手、B站或 YouTube 的作品链接或分享文本。')
        return 1
    output = Path(request.get('output') or saved_output()).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    series_title = request.get('series_title')
    if isinstance(series_title, str) and len(links) == 1:
        from TikTokSeries import series_directory, series_output_directory
        platform, url = links[0]
        collection_key = request.get('collection_key')
        if collection_key and platform in ('抖音', 'TikTok'):
            from Collections import collection_storage_key
            if collection_storage_key(collection_key):
                output = series_directory(output, collection_key, series_title)
        elif platform == 'TikTok短剧':
            output = series_output_directory(output, url, series_title)
        elif platform == DRAMAGO:
            output = series_directory(output, 'DramaGo-' + dramago_page(url)[0], series_title)
        elif platform == NetShort.PLATFORM:
            output = series_directory(output, 'NetShort-' + NetShort.parse_page(url)[0], series_title or 'NetShort 短剧')
        elif platform in DramaCatalog.PLATFORMS:
            try:
                catalog, _ = DramaCatalog.parse_page(url).select(request.get('drama_key'), request.get('drama_number'))
                output = series_directory(output, catalog.key, series_title or catalog.title)
            except MediaError as error:
                result = dict(platform=platform, url=url, status='failed', files=[], error=str(error))
                if isinstance(error, RateLimited):
                    result['error_code'] = 'rate_limited'
                emit('result', index=0, result=result)
                return 1
    emit('prepared', count=len(links), output=str(output), links=[{'platform': p, 'url': u} for p, u in links])
    results = []
    try:
        for index, (platform, url) in enumerate(links):
            emit('started', index=index, platform=platform)
            if platform == 'TikTok短剧' and (result := local_tiktok_result(output, url)):
                results.append(result)
                emit('result', index=index, result=result)
                continue
            # 隐藏的处理中目录保证同名文件、批次和不同平台相互隔离。
            with tempfile.TemporaryDirectory(prefix='.拾影-处理中-', dir=output) as tmp:
                target = Path(tmp)
                callback = lambda event, **data: emit(event, index=index, **data)
                if platform in ('TikTok', 'TikTok短剧'):
                    result = download_tiktok(platform, url, target, callback, engine=engine,
                                             use_browser=request.get('use_browser', 'true') == 'true')
                elif platform == DRAMAGO:
                    result = download_dramago(url, target, callback)
                elif platform == NetShort.PLATFORM:
                    result = NetShort.download_one(url, target, callback)
                elif platform in DramaCatalog.PLATFORMS:
                    result = DramaDownload.download_one(url, target, callback, request.get('drama_key'),
                                                        request.get('drama_number'))
                elif platform == '抖音':
                    timeout = max(1, int(request.get('timeout', 600)))
                    if WINDOWS:
                        result = engine.download_one(platform, url, target, timeout)
                    else:
                        from Douyin import download_one as download_douyin
                        result = download_douyin(url, target, callback, engine, timeout)
                elif platform == '红果':
                    from Hongguo import download_one as download_hongguo
                    result = download_hongguo(platform, url, target, callback)
                else:
                    downloader = download_channels if platform in ('快手', '微信视频号') else download_website
                    result = downloader(platform, url, target, callback,
                                        use_browser=request.get('use_browser', 'true') == 'true')
                if platform == '抖音' and result.get('cookie_hint') and result['status'] != 'success' and (
                        WINDOWS or request.get('use_browser', 'true') == 'true'):
                    emit('refreshing', index=index)
                    try:
                        engine.refresh_cookie()
                        result = engine.download_one(platform, url, target, max(1, int(request.get('timeout', 600))))
                    except Exception:
                        result['error'] = '请先在 Chrome 登录抖音，再点“更新抖音登录”重试。'
                if not (result.get('reused') and (platform == NetShort.PLATFORM or platform in DramaCatalog.PLATFORMS)):
                    result = publish(result, target, output)
                results.append(result)
                emit('result', index=index, result=result)
                if result.get('status') == 'cancelled':
                    save_history(results, output, cancelled=True)
                    emit('cancelled', message='已停止下载，已完成的文件仍保留。')
                    return 130
    except KeyboardInterrupt:
        save_history(results, output, cancelled=True)
        raise
    manifest = save_history(results, output)
    emit('done', success=sum(r['status'] == 'success' for r in results), total=len(results), output=str(output), manifest=manifest)
    return 0 if all(r['status'] == 'success' for r in results) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        emit('cancelled', message='已停止下载，已完成的文件仍保留。')
        sys.exit(130)
    except PermissionError:
        emit('error', message='没有文件访问权限。请在下载设置中重新选择可写目录，或在系统设置中允许访问该文件夹。')
        sys.exit(1)
    except Exception:
        emit('error', message='下载未完成。请检查保存目录、网络连接和本机登录状态后重试。')
        sys.exit(1)
