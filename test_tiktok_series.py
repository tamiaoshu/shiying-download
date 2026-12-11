import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from TikTokSeries import episode_from_text, episode_url, lookup_series, read_public_metadata, series_output_directory


SERIES = '1234567890123456789'


class TikTokSeriesTests(unittest.TestCase):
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
