"""小红书回归：分享令牌、单篇边界以及移动/桌面两种实际页面结构。"""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import Universal
from Xiaohongshu import ShiyingXiaoHongShuIE, normalize_url
from yt_dlp.utils import ExtractorError

NOTE_ID = '6ae6a557000000001500bebe'
URL = f'https://www.xiaohongshu.com/discovery/item/{NOTE_ID}?xsec_token=test%3D&xsec_source=app_share'


class XiaohongshuTests(unittest.TestCase):
    def test_share_text_and_token(self):
        self.assertEqual(Universal.links_from_text('分享 https\\://xhslink.cn/o/2yyIdx7CR2y 这篇笔记', None),
                         [('小红书', 'https://xhslink.cn/o/2yyIdx7CR2y')])
        self.assertEqual(Universal.links_from_text(URL + ' ' + URL, None), [('小红书', URL)])
        for domain in ('xhslink.cn', 'xhslink.com'):
            self.assertEqual(normalize_url(f'https://{domain}/a/abc123'), f'https://{domain}/a/abc123')
        profile_note = f'https://www.xiaohongshu.com/user/profile/{"a" * 24}/{NOTE_ID}?xsec_token=test%3D'
        self.assertEqual(normalize_url(profile_note), URL.split('&')[0])

    def test_only_single_note(self):
        for url in ('https://www.xiaohongshu.com/user/profile/' + 'a' * 24,
                    'https://www.xiaohongshu.com/explore', 'https://xhslink.cn/',
                    'https://xhslink.cn.evil.example/o/abc', 'https://user@xhslink.cn/o/abc'):
            self.assertIsNone(normalize_url(url))

    def extract(self, mobile=True, kind='video', streams=True, login=False):
        note = {'noteId': NOTE_ID, 'title': '测试视频', 'type': kind,
                'video': {'capa': {'duration': 644}, 'media': {'stream': {'h264': [{
                    'masterUrl': 'https://sns-video-bd.xhscdn.com/test.mp4',
                    'backupUrls': ['https://sns-video-qc.xhscdn.com/test.mp4'],
                    'width': 720, 'height': 996, 'videoCodec': 'h264', 'audioCodec': 'aac',
                }] if streams else []}}}}
        state = {'noteData': {'data': {'noteData': note}}} if mobile else {'note': {'noteDetailMap': {NOTE_ID: {'note': note}}}}
        page = '<script>window.__INITIAL_STATE__=' + json.dumps(state) + '</script>'
        ie = ShiyingXiaoHongShuIE(Universal.yt_dlp.YoutubeDL({'quiet': True}))
        with patch.object(ie, '_download_webpage_handle', return_value=(page, SimpleNamespace(url='https://www.xiaohongshu.com/login' if login else URL))):
            return ie._real_extract(URL)

    def test_mobile_and_desktop(self):
        for mobile in (True, False):
            info = self.extract(mobile=mobile)
            self.assertEqual(info['id'], NOTE_ID)
            self.assertEqual(info['duration'], 644)
            self.assertEqual(len(info['formats']), 2)
            self.assertEqual(info['formats'][0]['height'], 996)

    def test_expected_failures(self):
        for kwargs, text in (({'kind': 'normal'}, '图文笔记'), ({'streams': False}, '视频地址'), ({'login': True}, '登录或验证')):
            with self.assertRaisesRegex(ExtractorError, text):
                self.extract(**kwargs)
        hint = '这是一篇小红书图文笔记，请提供视频笔记链接。'
        self.assertEqual(Universal.error_message('ERROR: [ShiyingXiaoHongShu] ' + NOTE_ID + ': ' + hint), hint)
        self.assertNotIn('xsec_token', Universal.error_message('unsupported url https://xhslink.cn/?xsec_token=secret'))


if __name__ == '__main__':
    unittest.main()
