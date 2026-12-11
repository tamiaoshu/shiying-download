import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import Collections


class CollectionTests(unittest.TestCase):
    def test_tiktok_playlist_requires_membership_and_keeps_remote_order(self):
        first = '7406817742935821599'
        second = '7406817742935821600'
        responses = [
            ('', json.dumps({'statusCode': 0, 'hasMore': True, 'cursor': 30, 'itemList': [
                {'id': first, 'author': {'uniqueId': 'scout2015'}},
            ]}).encode()),
            ('', json.dumps({'statusCode': 0, 'hasMore': False, 'itemList': [
                {'id': first}, {'id': second, 'imagePost': {'images': [{}]}},
            ]}).encode()),
        ]
        with patch.object(Collections, 'fetch', side_effect=responses):
            result = Collections.lookup_tiktok('/@scout2015/video/' + first, None, '7406801038122011423')
        self.assertEqual(result['links'], [
            'https://www.tiktok.com/@scout2015/video/' + first,
            'https://www.tiktok.com/@scout2015/photo/' + second,
        ])
        with patch.object(Collections, 'fetch', side_effect=responses):
            with self.assertRaisesRegex(ValueError, '不包含'):
                Collections.lookup_tiktok('/@scout2015/video/7100000000000000000', None, '7406801038122011423')

    def test_douyin_reads_exact_collection_and_seed_from_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'MID7420251633960880155_示例_合集作品.csv').write_text(
                '作品类型,作品ID\n视频,7402242571617045799\n图集,7402254970470386983\n', encoding='utf-8')
            info = Collections.douyin_catalog(folder, '7420251633960880155', '7402242571617045799')
            self.assertEqual(info['title'], '示例')
            self.assertEqual(info['links'][-1], 'https://www.douyin.com/note/7402254970470386983')
            with self.assertRaisesRegex(ValueError, '编号'):
                Collections.douyin_catalog(folder, '7430251633960880155')

    def test_collection_does_not_accept_creator_home_or_another_site(self):
        for text in ('https://www.tiktok.com/@scout2015',
                     'https://www.tiktok.com.example.com/@scout2015/video/7406817742935821599',
                     'https://www.tiktok.com/shortdrama/episode/7680392190694593557/1'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                Collections.collection_input(text, False)


if __name__ == '__main__':
    unittest.main()
