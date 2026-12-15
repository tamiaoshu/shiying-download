import json
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import TikTok
import TikTokSeries
from TikTokSeries import episode_from_text, episode_url, lookup_series, read_public_metadata, series_output_directory


SERIES = '1234567890123456789'


class TikTokSeriesTests(unittest.TestCase):
    def test_download_error_separates_media_session_and_browser_permission(self):
        errors = (
            ('cookie loaded\nerror: tiktok returned short drama metadata but no downloadable media profiles', '访问'),
            ('tiktok requires a valid mstoken cookie for short drama playback', '会话'),
            ('read cookies from the chrome browser: /private/example: operation not permitted', '浏览器权限'),
        )
        for message, expected in errors:
            with self.subTest(expected=expected):
                self.assertEqual(TikTok.crawler_error(message)[0], expected)

    def test_windows_crawler_shares_directory_proxy_and_respects_exclusions(self):
        url = episode_url(SERIES, 13)
        local_proxy = 'http://127.0.0.1:7890'
        with (patch.object(TikTok, 'WINDOWS', True),
              patch.dict(TikTok.os.environ, {}, clear=True),
              patch.object(TikTok, 'getproxies', return_value={'https': local_proxy}) as routes,
              patch.object(TikTok, 'proxy_bypass', return_value=False) as bypass):
            self.assertEqual(TikTok.crawler_environment(url)['HTTPS_PROXY'], local_proxy)
            self.assertNotIn('HTTPS_PROXY', TikTok.os.environ)
            bypass.assert_called_with('www.tiktok.com')
            bypass.return_value = True
            self.assertNotIn('HTTPS_PROXY', TikTok.crawler_environment(url))
            bypass.return_value = False
            for invalid in ('file:///temp', 'http://example.com:abc', 'http://user@localhost:80', ''):
                routes.return_value = {'https': invalid}
                self.assertNotIn('HTTPS_PROXY', TikTok.crawler_environment(url))
            routes.return_value = {'https': local_proxy}
            with patch.dict(TikTok.os.environ, {'HTTPS_PROXY': 'http://localhost:8181'}):
                self.assertEqual(TikTok.crawler_environment(url)['HTTPS_PROXY'], 'http://localhost:8181')
            with patch.object(TikTok, 'WINDOWS', False):
                self.assertNotIn('HTTPS_PROXY', TikTok.crawler_environment(url))

    def test_tiktok_failure_stage_and_user_safe_message(self):
        samples = [
            ('fetch Short Drama episode: proxyconnect tcp: connectex: actively refused it.', '代理', '分集信息'),
            ('resolve Short Drama playback metadata: HTTP 403 Forbidden', '拒绝', '播放信息'),
            ('all TikTok media URLs failed: download video: HTTP 403 Forbidden', '拒绝', '视频传输'),
            ('resolve Short Drama playback metadata: TikTok item detail returned status 10000', '响应', '10000'),
            ('fetch Short Drama episode: tcp: connectex: timeout', '连接', '分集信息'),
            ('lookup test: no such host', '域名', 'DNS'),
            ('resolve Short Drama playback metadata: invalid character', '响应', '播放信息'),
            ('refuse disallowed media URL', '地址', '视频地址'),
            ('create temporary download: Access is denied.', '写入', '保存目录'),
            ('error: HTTP 429 Too Many Requests', '限流', '限流'),
            ('tls: failed to verify certificate: x509: certificate expired', '证书', '证书'),
        ]
        for msg, expected, hint in samples:
            with self.subTest(message=msg):
                code, suggestion = TikTok.crawler_error(msg + ' https://test.invalid/?code=429&private=abc')
                self.assertEqual(code, expected)
                self.assertIn(hint, suggestion)
                self.assertNotIn('test.invalid', suggestion)
                self.assertNotIn('private', suggestion)

    def test_windows_proxy_failure_does_not_trigger_browser_access_or_fake_success(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(TikTok, 'WINDOWS', True),
              patch.object(TikTok, 'CRAWLER', Path(__file__)),
              patch.object(TikTok, 'run_download', return_value=('代理', '代理连接失败')) as run,
              patch.object(TikTok, 'cookie_header') as session):
            result = TikTok.download_one('TikTok短剧', episode_url(SERIES, 13), Path(tmp),
                                         MagicMock(), engine=None, use_browser=False)
            self.assertEqual(result['error_code'], 'tiktok_blocked')
            self.assertEqual(result['files'], [])
            self.assertEqual(run.call_count, 1)
            session.assert_not_called()

    def test_reports_specific_browser_retry_failure_and_preserves_success(self):
        missing = TikTok.crawler_error('tiktok requires a valid mstoken cookie')
        denied = TikTok.crawler_error('read cookies from the chrome browser: operation not permitted')
        for retry_failure in (denied, None):
            with self.subTest(retry_failure=retry_failure), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                url = episode_url(SERIES, 1)
                media = {'duration': 38.0}
                with (patch.object(TikTok, 'WINDOWS', False),
                      patch.object(TikTok, 'CRAWLER', Path(__file__)),
                      patch.object(TikTok, 'cookie_header', return_value=''),
                      patch.object(TikTok, 'run_download', side_effect=(missing, retry_failure)) as run,
                      patch('Universal.verify_video', return_value=media) as verify):
                    result = TikTok.download_one('TikTok短剧', url, folder, MagicMock(), engine=None)
                    self.assertEqual(run.call_count, 2)
                    if retry_failure:
                        self.assertEqual((result['status'], result['error'], result['files']),
                                         ('failed', denied[1], []))
                        verify.assert_not_called()
                    else:
                        self.assertEqual((result['status'], result['files']), ('success', [media]))
                        verify.assert_called_once_with(folder / f'TikTok短剧-{SERIES}-第1集.mp4')

    def test_concurrent_episodes_share_one_directory_and_retry_reuses_it(self):
        with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=3) as pool:
            root = Path(temp)
            outputs = list(pool.map(lambda n: series_output_directory(root, episode_url(SERIES, n), '剧名: 第一/季'),
                                    range(1, 4)))
            expected = root / f'剧名 第一 季 [{SERIES}]'
            self.assertEqual(outputs, [expected] * 3)
            self.assertEqual(list(root.iterdir()), [expected])
            self.assertEqual(series_output_directory(root, episode_url(SERIES, 2), '新剧名'), expected)
            self.assertNotEqual(series_output_directory(root, episode_url('42', 1), '剧名: 第一/季'), expected)

    def test_full_link_and_official_share_link(self):
        text = f'分享短剧：{episode_url(SERIES, 7)}?share_id=example'
        self.assertEqual(episode_from_text(text), (SERIES, 7))
        short_url = 'https://shortdrama.tiktok.com/t/Example/'
        with patch('TikTokSeries.resolve_short_link', return_value=episode_url(SERIES, 7)) as resolve:
            self.assertEqual(episode_from_text(short_url), (SERIES, 7))
            resolve.assert_called_once_with(short_url)

    def test_reject_non_episode_and_multiple_inputs(self):
        for text in ('https://www.tiktok.com/@user/video/123',
                     'https://tiktok.com.example/shortdrama/episode/123/1',
                     f'{episode_url(SERIES, 1)} {episode_url(SERIES, 2)}'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, '请粘贴一个'):
                episode_from_text(text)

    def test_reuses_exact_episode_from_local_series_without_network(self):
        url = episode_url(SERIES, 5)
        filenames = ('第05集.mp4', '第5集.mp4', f'TikTok短剧-{SERIES}-第5集.mp4')
        for name in filenames:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp).resolve()
                series = output / f'之前保存的剧名 [{SERIES}]'
                series.mkdir()
                path = series / name
                path.write_bytes(b'local video')
                media = {'path': str(path), 'duration': 38.0}
                with (patch('TikTokSeries.verify_video', return_value=media) as verify,
                      patch('TikTokSeries.resolve_short_link') as resolve,
                      patch('TikTokSeries.urlopen') as network,
                      patch('TikTokSeries.cookie_header') as session):
                    self.assertEqual(TikTokSeries.existing_episode(output, url), media)
                    verify.assert_called_once_with(path, local_only=True)
                    resolve.assert_not_called()
                    network.assert_not_called()
                    session.assert_not_called()

    def test_foreign_or_missing_episode_and_corrupt_media_are_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp).resolve()
            other_series = output / '另一部剧 [42]'
            other_series.mkdir()
            (other_series / '第05集.mp4').write_bytes(b'another episode')
            series = output / f'本剧 [{SERIES}]'
            series.mkdir()
            wrong_episode = series / '第06集.mp4'
            wrong_episode.write_bytes(b'wrong episode')
            with (patch('TikTokSeries.verify_video', side_effect=ValueError('文件损坏')) as verify,
                  patch('TikTokSeries.resolve_short_link') as resolve):
                self.assertIsNone(TikTokSeries.existing_episode(output, episode_url(SERIES, 5)))
                self.assertIsNone(TikTokSeries.existing_episode(output, 'https://tiktok.com.example/shortdrama/episode/42/5'))
                self.assertIsNone(TikTokSeries.existing_episode(output, 'https://vm.tiktok.com/Example/'))
                verify.assert_not_called()
                resolve.assert_not_called()

                corrupt = series / '第05集.mp4'
                corrupt.write_bytes(b'broken mp4')
                self.assertIsNone(TikTokSeries.existing_episode(output, episode_url(SERIES, 5)))
                verify.assert_called_once_with(corrupt, local_only=True)
                self.assertEqual(corrupt.read_bytes(), b'broken mp4')

    def test_symlinked_series_and_episode_are_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            output = root / '下载'
            output.mkdir()
            foreign = root / '外部'
            foreign.mkdir()
            episode = foreign / '第05集.mp4'
            episode.write_bytes(b'foreign video')
            symlink = output / f'链接目录 [{SERIES}]'
            series = output / f'真正目录 [{SERIES}]'
            series.mkdir()
            try:
                symlink.symlink_to(foreign, target_is_directory=True)
                (series / episode.name).symlink_to(episode)
            except OSError:
                self.skipTest('无法在当前环境创建符号链接')
            with patch('TikTokSeries.verify_video') as verify:
                self.assertIsNone(TikTokSeries.existing_episode(output, episode_url(SERIES, 5)))
                verify.assert_not_called()

    def test_runner_reuses_existing_episode_without_downloading_or_republishing(self):
        import Runner

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp).resolve()
            series = output / f'之前保存的剧名 [{SERIES}]'
            series.mkdir()
            path = series / '第05集.mp4'
            path.write_bytes(b'local video')
            request = {'mode': 'download', 'text': episode_url(SERIES, 5),
                       'output': str(output), 'series_title': '新剧名'}
            media = {'path': str(path), 'duration': 38.0}
            with (patch('sys.stdin', StringIO(json.dumps(request))),
                  patch.object(Runner, 'emit') as emit,
                  patch.object(Runner, 'save_history', return_value='test-history') as history,
                  patch.object(Runner, 'download_tiktok', side_effect=AssertionError('禁止网络下载')) as download,
                  patch.object(Runner, 'publish', side_effect=AssertionError('不能改动现有文件')) as publish,
                  patch('TikTokSeries.verify_video', return_value=media)):
                self.assertEqual(Runner.main(), 0)
                download.assert_not_called()
                publish.assert_not_called()
                payloads = [call.kwargs['result'] for call in emit.call_args_list if call.args == ('result',)]
                self.assertEqual(len(payloads), 1)
                self.assertEqual(payloads[0]['status'], 'success')
                self.assertIs(payloads[0]['reused'], True)
                self.assertEqual(payloads[0]['files'], [media])
                history.assert_called_once()
            self.assertEqual(list(series.iterdir()), [path])
            self.assertEqual(path.read_bytes(), b'local video')

    def test_runner_checks_only_local_files_for_failed_episodes(self):
        import Runner

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp).resolve()
            series = output / f'旧剧名 [{SERIES}]'
            series.mkdir()
            path = series / '第05集.mp4'
            path.write_bytes(b'local video')
            url = episode_url(SERIES, 5)
            media = {'path': str(path), 'duration': 38.0}
            request = {'mode': 'check_local_tiktok', 'output': str(output),
                       'text': '\n'.join([url, episode_url(SERIES, 6), url])}
            with (patch('sys.stdin', StringIO(json.dumps(request))),
                  patch.object(Runner, 'emit') as emit,
                  patch.object(Runner, 'set_site_session', side_effect=AssertionError('本地核对不使用会话')),
                  patch.object(Runner, 'download_tiktok', side_effect=AssertionError('禁止网络下载')),
                  patch.object(Runner, 'save_history', side_effect=AssertionError('本地核对不写下载历史')),
                  patch('TikTokSeries.verify_video', return_value=media) as verify):
                self.assertEqual(Runner.main(), 0)
                emit.assert_called_once_with('local_tiktok', matches=[
                    {'platform': 'TikTok短剧', 'url': url, 'status': 'success',
                     'files': [media], 'reused': True},
                ])
                verify.assert_called_once_with(path, local_only=True)

    def test_verified_count_and_preexisting_download_route(self):
        from Universal import links_from_text

        metadata = {'id': SERIES, 'episode': 5, 'episode_count': 30, 'name': '示例短剧'}
        with tempfile.TemporaryDirectory() as temp:
            component = Path(temp) / 'crawler'
            component.touch()
            reply = subprocess.CompletedProcess([], 0, json.dumps({'short_drama': metadata}).encode(), b'')
            with (patch('TikTokSeries.read_public_metadata', side_effect=OSError),
                  patch('TikTokSeries.CRAWLER', component),
                  patch('TikTokSeries.subprocess.run', return_value=reply) as run):
                series = lookup_series(episode_url(SERIES, 5), use_browser=False)
                self.assertEqual(run.call_args.args[0], [str(component), '-json', episode_url(SERIES, 5)])
                self.assertEqual(series['title'], '示例短剧')
                self.assertEqual(series['total'], 30)
                jobs = links_from_text('\n'.join(series['links']), None)
                self.assertEqual(jobs, [('TikTok短剧', episode_url(SERIES, n)) for n in range(1, 31)])

                for field, value in [('episode_count', 0), ('episode_count', 4), ('id', '123'), ('episode', 2)]:
                    with self.subTest(field=field, value=value):
                        reply.stdout = json.dumps({'short_drama': {**metadata, field: value}}).encode()
                        with self.assertRaisesRegex(ValueError, '可核对的总集数'):
                            lookup_series(episode_url(SERIES, 5), use_browser=False)

    def test_uses_first_episode_if_selected_episode_is_unavailable(self):
        metadata = {'id': SERIES, 'episode': 1, 'episode_count': 30, 'name': '示例短剧'}
        unavailable = subprocess.CompletedProcess([], 1, b'', b'TikTok Short Drama returned status 100004')
        available = subprocess.CompletedProcess([], 0, json.dumps({'short_drama': metadata}).encode(), b'')
        with tempfile.TemporaryDirectory() as temp:
            component = Path(temp) / 'crawler'
            component.touch()
            with (patch('TikTokSeries.read_public_metadata', side_effect=OSError),
                  patch('TikTokSeries.CRAWLER', component),
                  patch('TikTokSeries.subprocess.run', side_effect=[unavailable, available]) as run):
                self.assertEqual(lookup_series(episode_url(SERIES, 5), use_browser=False)['total'], 30)
                self.assertEqual([call.args[0][-1] for call in run.call_args_list],
                                 [episode_url(SERIES, 5), episode_url(SERIES, 1)])

    def test_public_episode_directory_does_not_need_media_or_login(self):
        info = {'dramaID': SERIES, 'dramaName': '示例短剧', 'numVideos': 60,
                'DramaVideoData': {'EpisodeNumber': 5}}
        response = MagicMock()
        response.geturl.return_value = 'https://www.tiktok.com/api/drama/episode/item_list/'
        response.__enter__.return_value = response
        with (patch('TikTokSeries.urlopen', return_value=response) as open_url,
              patch('TikTokSeries.lookup_crawler_metadata') as crawler):
            response.read.return_value = json.dumps({'statusCode': 0, 'itemList': [{'dramaInfo': info}]}).encode()
            result = lookup_series(episode_url(SERIES, 5), use_browser=True)
            self.assertEqual(result['title'], '示例短剧')
            self.assertEqual(result['links'], [episode_url(SERIES, n) for n in range(1, 61)])
            self.assertIn('cursor=4', open_url.call_args.args[0].full_url)
            self.assertIsNone(open_url.call_args.args[0].get_header('Cookie'))
            crawler.assert_not_called()

            for invalid in ({**info, 'dramaID': '42'}, {**info, 'numVideos': 4},
                            {**info, 'DramaVideoData': {'EpisodeNumber': 1}}):
                response.read.return_value = json.dumps({'statusCode': 0, 'itemList': [{'dramaInfo': invalid}]}).encode()
                with self.assertRaisesRegex(ValueError, '可核对的分集目录'):
                    read_public_metadata(SERIES, 5)


if __name__ == '__main__':
    unittest.main()
