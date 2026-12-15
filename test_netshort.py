"""NetShort 目录、片源与成品校验。所有测试使用本地模拟数据。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import NetShort as ns
from Universal import links_from_text, netshort_from_text

SERIES = '2115297708412678145'
PAGE = 'https://web.netshort.com/ja/episode/日本語-' + SERIES
SOURCE = 'https://cfcdn.netshort.com/movie?secret=test'


def page(no=1, *, episodes=(1, 2), actual=None):
    detail = {'shortPlayId': SERIES, 'shortPlayName': '日语版',
              'videoEpisodeInfos': [{'episodeNo': i, 'episodeId': str(i + 100), 'isLock': i > 1}
                                    for i in episodes]}
    current = {'episodeNo': no, 'episodeId': str(100 + (actual or no)), 'isLock': no > 1,
               'playVoucher': SOURCE, 'duration': '83.125'}
    payload = json.dumps({'shortPlayDetailVo': detail, 'initialCurrentEpisodeInfo': current})
    return ''.join('self.__next_f.push([1,' + json.dumps(part) + '])' for part in (payload[:36], payload[36:]))


class NetShortTests(unittest.TestCase):
    def test_paste_deduplicates_and_keeps_language_version(self):
        text = f'追剧 {PAGE}-ep-2?share=private，{ns.episode_url(SERIES, 2)}'
        self.assertEqual(netshort_from_text(text), (SERIES, 2))
        self.assertEqual(links_from_text(text, None), [(ns.PLATFORM, ns.episode_url(SERIES, 2))])
        self.assertEqual(ns.parse_page(PAGE.replace('/episode/', '/full-episodes/')), (SERIES, 1))
        for u in (PAGE + '-ep-0', PAGE + '/extra', PAGE.replace('https:', 'http:'),
                  PAGE.replace('web.', 'user@'), PAGE.replace('netshort.com', 'netshort.com.example')):
            self.assertIsNone(ns.parse_page(u))
        with self.assertRaisesRegex(ValueError, '一部'):
            netshort_from_text(PAGE + ' ' + PAGE.replace(SERIES, str(int(SERIES) + 1)))

    def test_directory_preserves_locked_rows_without_promising_availability(self):
        with patch.object(ns, '_read', return_value=page(2, episodes=(2, 1))):
            info = ns.lookup_series(SERIES, 2)
        self.assertEqual((info['total'], info['official_count']), (2, 1))
        self.assertEqual(info['links'], [ns.episode_url(SERIES, i) for i in (1, 2)])
        self.assertNotIn('secret', json.dumps(info))
        for data in [page(episodes=(1, 1)), page(episodes=(1, 3)), page(actual=2),
                     page().replace(SERIES, '999'), '<html>error</html>']:
            with patch.object(ns, '_read', return_value=data), self.assertRaises(ns.NetShortError):
                ns.lookup_series(SERIES, 1)

    def test_official_first_and_independent_alternate(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ns, '_transfer', return_value={}) as transfer:
            for n in (1, 2):
                with patch.object(ns, '_read', return_value=page(n)), patch.object(ns, '_alternate', return_value='alternate') as alt:
                    result = ns.download_one(ns.episode_url(SERIES, n), Path(folder), lambda *a, **k: None)
                    self.assertEqual(result['status'], 'success')
                    self.assertNotIn('secret', json.dumps(result))
                    self.assertEqual(transfer.call_args.args[0], SOURCE if n == 1 else 'alternate')
                    self.assertEqual(alt.call_count, n - 1)

    def test_reject_untrusted_media_redirects_and_truncated_episodes(self):
        for remote in ('http://cfcdn.netshort.com/a', 'https://cfcdn.netshort.com@localhost/a',
                       'https://fake-netshort.com/a', 'https://netshort.com.evil/a', 'file:///tmp/video'):
            with patch.object(ns, '_read', return_value=json.dumps({'ok': True, 'videoUrl': remote})):
                with self.assertRaises(ns.NetShortError):
                    ns._alternate(SERIES, 2)
            with self.assertRaises(ns.NetShortError):
                ns.media_io.Redirect(ns._HOSTS['video']).redirect_request(None, None, 302, '', {}, remote)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'a.mp4'
            target.write_bytes(b'\x00\x00\x00\x20ftypisom')
            for duration, audio in [(15, True), (83, False), (float('nan'), True)]:
                with patch('Universal.verify_video', return_value=dict(duration=duration, width=540, height=960, audio=audio)):
                    with self.assertRaises(ns.NetShortError):
                        ns._verify(target, 83)

    def test_throttle_pauses_and_never_logs_temporary_url(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ns, '_read', return_value=page()), \
                patch.object(ns, '_transfer', side_effect=ns.RateLimited('片源限流')), patch.object(ns, '_alternate') as alt:
            result = ns.download_one(PAGE, Path(folder), lambda *a, **k: None)
            self.assertEqual(result['error_code'], 'rate_limited')
            self.assertEqual(result['files'], [])
            self.assertNotIn('secret', json.dumps(result))
            alt.assert_not_called()
