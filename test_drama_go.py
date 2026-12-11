from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

import DramaGo
import TikTok
from TikTokSeries import TikTokRateLimited, lookup_series
from Universal import links_from_text


class PublicDramaTests(unittest.TestCase):
    def test_source_selection_keeps_public_episodes_ordered(self):
        catalog = {'id': 44, 'title': '测试剧', 'total_eps': 3, 'episodes': [
            {'ep': 1, 'free': True, 'locked': False},
            {'ep': 2, 'free': False, 'locked': True},
            {'ep': 3, 'free': True, 'locked': False},
        ]}
        with patch('DramaGo.query', return_value=catalog):
            result = DramaGo.lookup_series('44')
            self.assertEqual((result['source'], result['total']), ('DramaGo', 3))
            self.assertEqual(links_from_text('\n'.join(result['links']), None), [
                (DramaGo.PLATFORM, DramaGo.episode_url('44', 1)),
                (DramaGo.PLATFORM, DramaGo.episode_url('44', 3)),
            ])
            catalog['episodes'][2]['ep'] = 1
            with self.assertRaisesRegex(ValueError, '连续分集'):
                DramaGo.lookup_series('44')

    def test_catalog_refuses_nonpublic_episode_before_play_request(self):
        with tempfile.TemporaryDirectory() as path, patch('DramaGo.read_catalog', return_value=(
            '测试剧', [{'ep': 1, 'free': True, 'locked': True}]
        )), patch('DramaGo.wait_for_media') as fetch:
            result = DramaGo.download_one(DramaGo.episode_url('44', 1), Path(path), lambda *args, **kwargs: None)
            self.assertEqual(result['status'], 'failed')
            fetch.assert_not_called()

    def test_waits_for_finished_playlist_and_uses_ready_media(self):
        playlist = {'status': 'ready', 'url': 'https://v.dramago.watch/public/index.m3u8'}
        with (patch('DramaGo.query', side_effect=[{**playlist, 'live': True}, playlist]) as query,
              patch('DramaGo.time.sleep')):
            self.assertEqual(DramaGo.wait_for_media('44', 1, DramaGo.SITE, MagicMock()), playlist['url'])
            self.assertEqual([c.args[0] for c in query.call_args_list], ['/api/play', '/api/play/status'])
        with self.assertRaisesRegex(ValueError, '不受支持'):
            DramaGo.safe_media({**playlist, 'direct': True, 'url': 'https://tiktokcdn.com.example/clip'})

    def test_rate_limit_never_retries_or_falls_back_to_crawler(self):
        error = HTTPError('https://www.tiktok.com/', 429, 'Too Many Requests', None, None)
        with (patch('TikTokSeries.urlopen', side_effect=error) as fetch,
              patch('TikTokSeries.lookup_crawler_metadata') as crawler):
            with self.assertRaises(TikTokRateLimited):
                lookup_series('https://www.tiktok.com/shortdrama/episode/42/1', use_browser=True)
            fetch.assert_called_once()
            crawler.assert_not_called()

    def test_tiktok_download_retries_only_connection_failure(self):
        for kind in ('连接', '限流', '会话'):
            with (self.subTest(kind=kind), tempfile.TemporaryDirectory() as path,
                  patch('TikTok.CRAWLER', MagicMock()), patch('TikTok.time.sleep'),
                  patch('TikTok.run_download', side_effect=[(kind, '错误'), None]) as fetch,
                  patch('Universal.verify_video', return_value={'path': 'clip.mp4'})):
                result = TikTok.download_one('TikTok短剧', 'https://www.tiktok.com/shortdrama/episode/42/1',
                                             Path(path), MagicMock(), engine=MagicMock(), use_browser=False)
                self.assertEqual(fetch.call_count, 2 if kind == '连接' else 1)
                self.assertEqual(result['status'], 'success' if kind == '连接' else 'failed')
                self.assertEqual(result.get('error_code'), 'rate_limited' if kind == '限流' else None)
