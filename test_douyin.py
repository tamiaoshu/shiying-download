"""Mac 全新安装、已有 DouK 以及官方分享页的边界。"""
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import download
import Douyin
from DramaMedia import MediaError


ID = '7000000000000000000'
SHORT = 'https://v.douyin.com/a_B-123/'
SHARE = f'https://www.iesdouyin.com/share/video/{ID}/'
PLAY = 'https://aweme.snssdk.com/aweme/v1/playwm/?video_id=test'


def page(*, id=ID, address=PLAY, **extra):
    item = {'aweme_id': id, 'desc': '../演示/视频',
            'video': {'play_addr': {'url_list': [address]}, 'duration': 22000}, **extra}
    data = {'loaderData': {'layout': None, 'page': {'videoInfoRes': {'item_list': [item]}}}}
    return '<script>window._ROUTER_DATA = ' + json.dumps(data) + ';</script>'


class Response(io.BytesIO):
    status = 200
    headers = {}
    def geturl(self):
        return SHARE + '?tracking=test'


class DouyinTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / 'DouK-Downloader'
        self.output = self.root / 'out'
        self.output.mkdir()
        p = patch.object(download, 'APP', self.app)
        p.start()
        self.addCleanup(p.stop)

    def test_douk_missing_returns_failure_for_runner_and_tiktok_fallback(self):
        with patch('download.subprocess.run') as launch:
            for site in ('抖音', 'TikTok'):
                result = download.download_one(site, SHORT, self.output, 4)
                self.assertEqual(result['error_code'], 'douk_unavailable')
                self.assertIn('DouK', result['error'])
                self.assertNotIn('cookie_hint', result)
            launch.assert_not_called()
        self.assertFalse(self.app.exists())

    def test_not_ready_does_not_read_browser_or_create_files(self):
        with self.assertRaisesRegex(download.DouKUnavailable, 'DouK'):
            download.refresh_cookie()
        self.assertFalse(self.app.exists())
        (self.app / 'Volume').mkdir(parents=True)
        binary = self.app / 'DouK-Downloader'
        binary.touch(mode=0o700)
        for config in ('', '[]', '{', '{}'):
            (self.app / 'Volume/settings.json').write_text(config)
            with self.assertRaises(download.DouKUnavailable):
                download.prepare_runtime(self.root / 'stage', self.output)

    def test_uninitialized_then_ready_douk_preserves_configuration(self):
        vol = self.app / 'Volume'
        vol.mkdir(parents=True)
        (self.app / 'DouK-Downloader').touch(mode=0o700)
        (vol / 'settings.json').write_text('{"folder_name":"original"}')
        with sqlite3.connect(vol / 'DouK-Downloader.db') as db:
            db.executescript("""
                CREATE TABLE config_data(NAME TEXT, VALUE INTEGER);
                INSERT INTO config_data VALUES ('Disclaimer',0),('Logger',1),('Record',1);
                CREATE TABLE option_data(NAME TEXT, VALUE TEXT);
                INSERT INTO option_data VALUES ('Language','en_US');
            """)
        stage = self.root / 'stage'
        stage.mkdir()
        with self.assertRaises(download.DouKUnavailable):
            download.prepare_runtime(stage, self.output)
        self.assertEqual(list(stage.iterdir()), [])
        with sqlite3.connect(vol / 'DouK-Downloader.db') as db:
            db.execute("UPDATE config_data SET VALUE=1 WHERE NAME='Disclaimer'")
        download.prepare_runtime(stage, self.output)
        self.assertEqual(json.loads((stage / 'Volume/settings.json').read_text())['root'], str(self.output))
        self.assertEqual((vol / 'settings.json').read_text(), '{"folder_name":"original"}')
        self.assertEqual(os.stat(stage / 'Volume/settings.json').st_mode & 0o777, 0o600)
        with sqlite3.connect(vol / 'DouK-Downloader.db') as db:
            self.assertEqual(db.execute("SELECT VALUE FROM config_data WHERE NAME='Logger'").fetchone(), (1,))

    def test_public_short_link_uses_exact_original_stream_and_verifies(self):
        def transfer(urls, hosts, target, callback):
            self.assertEqual(urls, [PLAY])
            self.assertEqual(target.parent, self.output)
            target.write_bytes(b'0000ftyp0000')
        with (patch.object(Douyin, 'open_url', return_value=Response(page().encode())) as fetch,
              patch.object(Douyin, 'transfer', side_effect=transfer),
              patch.object(Douyin, 'verify_video', return_value=dict(duration=22.0, width=720, height=1280)) as verify):
            result = Douyin.download_public(SHORT, self.output, lambda *a, **kw: None)
        self.assertEqual(result['status'], 'success')
        self.assertEqual(fetch.call_args.args[0], SHORT)
        self.assertTrue(verify.call_args.kwargs['local_only'])
        self.assertNotIn('tracking=', json.dumps(result))

    def test_reject_wrong_video_unknown_host_or_private_content(self):
        for html in ('<html>login</html>', page(id='7100000000000000000'), page(images=[{}]),
                     page(is_private=True), page(prevent_download=True), page(status={'is_delete':True}),
                     page(address='https://aweme.snssdk.com.example.com/a.mp4'),
                     page(address='https://example.com@aweme.snssdk.com/file'),
                     page(address='http://127.0.0.1/')):
            with self.subTest(html=html), self.assertRaises(MediaError):
                Douyin.parse_page(html, ID)

    def test_no_profile_note_untrusted_or_non_video_redirects(self):
        with patch.object(Douyin, 'open_url') as fetch:
            for url in ('https://v.douyin.com.evil.test/a/', 'https://www.douyin.com/user/name',
                        'https://v.douyin.com/', 'https://www.douyin.com/note/' + ID):
                result = Douyin.download_public(url, self.output, lambda *a, **kw: None)
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(result['files'], [])
            fetch.assert_not_called()
        with patch.object(Douyin, 'open_url', return_value=Response(page().encode())), patch.object(Douyin, 'transfer') as transfer:
            result = Douyin.download_public('https://www.douyin.com/video/7111111111111111111', self.output, lambda *a, **kw: None)
            self.assertEqual(result['status'], 'failed')
            transfer.assert_not_called()

    def test_direct_video_uses_the_matching_official_share_page(self):
        with patch.object(Douyin, 'open_url', return_value=Response(page().encode())) as fetch:
            work, (stream, duration, _) = Douyin.resolve('https://www.douyin.com/video/' + ID)
        self.assertEqual((work, stream, duration), (ID, PLAY, 22.0))
        self.assertEqual(fetch.call_args.args[0], SHARE)

    def test_runner_routes_fresh_install_without_browser_and_cleans_up(self):
        import Runner
        from contextlib import redirect_stdout
        events = io.StringIO()
        request = {'mode': 'download', 'text': SHORT, 'output': str(self.output), 'use_browser': 'true'}

        def reply(url, target, callback):
            path = target / '视频.mp4'
            path.write_bytes(b'staged')
            return dict(platform='抖音', url=url, status='success', files=[{'path': str(path)}])

        with (patch.object(Runner.engine, 'APP', self.app), patch.object(Runner, 'WINDOWS', False),
              patch.object(Runner.engine, 'refresh_cookie') as refresh,
              patch.object(Douyin, 'download_public', side_effect=reply) as share,
              patch.object(Runner, 'save_history', return_value='history'),
              patch('Storage.thumbnail', return_value=None),
              patch('sys.stdin', io.StringIO(json.dumps(request))), redirect_stdout(events)):
            self.assertEqual(Runner.main(), 0)
        share.assert_called_once()
        refresh.assert_not_called()
        self.assertEqual([json.loads(s)['event'] for s in events.getvalue().splitlines()],
                         ['prepared', 'started', 'result', 'done'])
        self.assertEqual(list(self.output.iterdir()), [self.output / '视频.mp4'])
        self.assertEqual((self.output / '视频.mp4').read_bytes(), b'staged')

    def test_runner_keeps_existing_douk_and_windows_paths(self):
        import Runner
        from contextlib import redirect_stdout
        request = {'mode': 'download', 'text': SHORT, 'output': str(self.output)}
        for windows, code in ((False, 'some_other_error'), (True, 'douk_unavailable')):
            failure = dict(platform='抖音', url=SHORT, status='failed', files=[], error_code=code)
            with (self.subTest(windows=windows), patch.object(Runner, 'WINDOWS', windows),
                  patch.object(Runner.engine, 'douk_settings', return_value={'cookie':'example'}),
                  patch.object(Runner.engine, 'download_one', return_value=failure),
                  patch.object(Douyin, 'download_public') as share,
                  patch.object(Runner, 'save_history', return_value='history'),
                  patch('sys.stdin', io.StringIO(json.dumps(request))), redirect_stdout(io.StringIO())):
                self.assertEqual(Runner.main(), 1)
                share.assert_not_called()

    def test_refresh_and_collections_report_missing_component(self):
        import Runner
        from contextlib import redirect_stdout
        for request in ({'mode': 'refresh'}, {'mode': 'video_collection', 'text': SHARE}):
            events = io.StringIO()
            with (patch.object(Runner.engine, 'APP', self.app), patch.object(Runner, 'WINDOWS', False),
                  patch('sys.stdin', io.StringIO(json.dumps(request))), redirect_stdout(events)):
                self.assertEqual(Runner.main(), 1)
            event = json.loads(events.getvalue())
            self.assertEqual(event['event'], 'error')
            self.assertIn('DouK', event['message'])
            self.assertNotIn('网络连接', event['message'])

    def test_initialized_without_login_uses_public_video_without_browser(self):
        import Runner
        from contextlib import redirect_stdout
        when_ready = {'cookie': '', 'folder_name': 'original'}
        request = {'mode':'download', 'text':SHORT, 'output':str(self.output), 'use_browser':'true'}
        def public(url, target, callback):
            path = target / '公开视频.mp4'
            path.write_bytes(b'public')
            return dict(platform='抖音', url=url, status='success', files=[{'path':str(path)}])
        with (patch.object(Runner, 'WINDOWS', False),
              patch.object(Runner.engine, 'douk_settings', return_value=when_ready),
              patch.object(Runner.engine, 'download_one') as component,
              patch.object(Runner.engine, 'refresh_cookie') as refresh,
              patch.object(Douyin, 'download_public', side_effect=public) as share,
              patch.object(Runner, 'save_history', return_value='history'),
              patch('Storage.thumbnail', return_value=None),
              patch('sys.stdin', io.StringIO(json.dumps(request))), redirect_stdout(io.StringIO())):
            self.assertEqual(Runner.main(), 0)
        component.assert_not_called()
        refresh.assert_not_called()
        share.assert_called_once()
        self.assertEqual((self.output / '公开视频.mp4').read_bytes(), b'public')

    def test_authenticated_component_is_first_and_recovers_from_cookie_hint(self):
        import Runner
        good = dict(platform='抖音', url=SHORT, status='success', files=[{'path':'sample.mp4'}])
        bad = dict(platform='抖音', url=SHORT, status='failed', files=[], cookie_hint=True)
        for response, retry in ((good, False), (bad, True)):
            with (self.subTest(retry=retry),
                  patch.object(Runner.engine, 'douk_settings', return_value={'cookie':'example'}),
                  patch.object(Runner.engine, 'download_one', return_value=response) as component,
                  patch.object(Douyin, 'download_public', return_value=good) as public):
                r = Douyin.download_one(SHORT, self.output, lambda *a, **kw:None, Runner.engine, 60)
            component.assert_called_once_with('抖音', SHORT, self.output, 60)
            self.assertEqual(public.called, retry)
            self.assertEqual(r['status'], 'success')

    def test_note_still_uses_douk_and_no_refresh_when_browser_is_disabled(self):
        import Runner
        from contextlib import redirect_stdout
        url = 'https://www.douyin.com/note/' + ID
        request = {'mode':'download', 'text':url, 'output':str(self.output), 'use_browser':'false'}
        failed = dict(platform='抖音', url=url, status='failed', files=[], cookie_hint=True)
        with (patch.object(Runner, 'WINDOWS', False),
              patch.object(Runner.engine, 'douk_settings', return_value={'cookie':''}),
              patch.object(Runner.engine, 'download_one', return_value=failed) as component,
              patch.object(Runner.engine, 'refresh_cookie') as refresh,
              patch.object(Douyin, 'download_public') as share,
              patch.object(Runner, 'save_history', return_value='history'),
              patch('sys.stdin', io.StringIO(json.dumps(request))), redirect_stdout(io.StringIO())):
            self.assertEqual(Runner.main(), 1)
        component.assert_called_once()
        refresh.assert_not_called()
        share.assert_not_called()

    def test_no_second_request_on_restriction_or_bad_download(self):
        import Runner
        for code in ('restricted','rate_limited','transfer_failed'):
            failed = dict(platform='抖音', url=SHORT, status='failed', files=[], error_code=code)
            with (self.subTest(code=code),
                  patch.object(Runner.engine, 'douk_settings', return_value={'cookie':''}),
                  patch.object(Runner.engine, 'download_one') as component,
                  patch.object(Douyin, 'download_public', return_value=failed)):
                r=Douyin.download_one(SHORT,self.output,lambda *a, **kw:None,Runner.engine,60)
                component.assert_not_called()
                self.assertEqual(r['error_code'],code)

    def test_official_outro_only_applies_to_playwm_and_never_to_truncated_video(self):
        self.assertTrue(Douyin.valid_duration(164.722, 161.704, PLAY))
        self.assertTrue(Douyin.valid_duration(161.74, 161.704, PLAY))
        self.assertFalse(Douyin.valid_duration(158.69, 161.704, PLAY))
        self.assertFalse(Douyin.valid_duration(164.722, 161.704, 'https://v.douyinvod.com/video.mp4'))
        self.assertFalse(Douyin.valid_duration(170, 161.704, PLAY))
        self.assertFalse(Douyin.valid_duration(float('nan'), 161.704, PLAY))

    def test_invalid_video_or_wrong_duration_is_never_published(self):
        def save(urls, hosts, target, callback):
            target.write_bytes(b'0000ftyp0000')
        with (patch.object(Douyin, 'open_url', return_value=Response(page().encode())),
              patch.object(Douyin, 'transfer', side_effect=save),
              patch.object(Douyin, 'verify_video', return_value=dict(duration=4.0, width=720, height=1280))):
            result = Douyin.download_public(SHORT, self.output, lambda *a, **kw: None)
        self.assertEqual(result['files'], [])
        self.assertEqual(result['status'], 'failed')

if __name__ == '__main__':
    unittest.main()
