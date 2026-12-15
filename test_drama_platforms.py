"""离线验证三站目录、选集、视频校验和重试。"""
import json
import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

import DramaCatalog as catalog
import DramaDownload as download
import DramaMedia as media
from Universal import drama_from_text, links_from_text

BOOK = '41000105199'
DB = f'https://www.dramabox.com/fr/ep/{BOOK}_test/102_Episode-2'
GS = f'https://www.goodshort.com/episode/test-{BOOK}/003-102'
SM = 'https://www.shorttv.live/fr/episode/test-24403-2'
DIRECT = 'https://video.dramaboxdb.com/101.mp4?secret=test'


def dramabox():
    data = {'bookInfo': {'bookId': BOOK, 'bookName': '测试', 'chapterCount': 2},
            'sourceBookId': 42000105199,
            'chapterList': [
                {'index': 1, 'id': 102, 'duration': 11000, 'unlock': False,
                 'cover': 'https://video.dramaboxdb.com/902.mp4.jpg', 'mp4': DIRECT},
                {'index': 0, 'id': 101, 'duration': 12000, 'unlock': True, 'mp4': DIRECT}]}
    return '<script id="__NEXT_DATA__">' + json.dumps({'props': {'pageProps': data}}) + '</script>'


def goodshort(indices):
    info = dict(book=dict(bookId=BOOK, bookName='测试', bookResourceUrl='test-' + BOOK,
                          chapterCount=len(indices), language='FRENCH'))
    pages = [dict(current=i, total=len(indices), pages=len(indices), records=[
        dict(bookId=BOOK, index=idx, id=100+i, chapterName=f'{i+1:03}', price=i-1, playTime=75)])
        for i, idx in enumerate(indices, 1)]
    return [json.dumps(dict(status=0, data=d)) for d in [info, *pages]]


def silent(*args, **kwargs):
    pass


class CatalogTests(unittest.TestCase):
    def setUp(self):
        catalog.load.cache_clear()
        self.addCleanup(catalog.load.cache_clear)

    def test_share_and_directory_links(self):
        rows = links_from_text(f'分集 {GS}?tracking=private，{GS} {SM}#share {DB}', None)
        self.assertEqual([item[1] for item in rows], [GS, SM, DB])
        for link in ('https://www.dramabox.com/drama/' + BOOK + '/test',
                     'https://www.goodshort.com/episodes/test-' + BOOK,
                     'https://www.shortmax.com/fr/drama/test-24403'):
            self.assertIsNone(drama_from_text(link).number)
        app = 'https://www.dramaboxapp.com/?bookId=' + BOOK + '&chapterId=102&ep=2&secret=x'
        self.assertNotIn('secret', links_from_text(app, None)[0][1])
        for invalid in (GS.replace('https:', 'http:'), SM.replace('www.', 'user@www.'),
                        SM.replace('live/', 'live.evil/'), DB[:-1] + '0/extra',
                        SM.replace('/fr/', '/%2e%2e/'), SM.replace('test-', 'test%5c-')):
            self.assertIsNone(catalog.parse_page(invalid))
        with self.assertRaisesRegex(ValueError, '一部'):
            drama_from_text(DB + ' ' + SM)

    @patch('DramaCatalog.read', return_value=dramabox())
    def test_dubbed_version_and_individual_error_isolation(self, read):
        info, ep = catalog.parse_page(DB).select()
        self.assertEqual((info.key, ep.number, ep.media_id), ('DramaBox-42000105199', 2, '902'))
        self.assertEqual((info.official_count, ep.official), (1, ''))
        self.assertIn('/fr/ep/', ep.link)
        self.assertNotIn('secret', json.dumps(info.preview()))
        items, warning = catalog.resolve_links(links_from_text(DB[:-1] + '1 ' + DB + ' ' + ep.link, None))
        self.assertIn('不符', warning)
        self.assertEqual([(x['dramaKey'], x['dramaNumber']) for x in items], [(info.key, '2')])
        read.assert_called_once()

    def test_goodshort_pagination_and_shifted_chapter_name(self):
        with patch('DramaCatalog.read', side_effect=goodshort([0, 1])) as read:
            info, ep = catalog.parse_page(GS).select()
        self.assertEqual([call.kwargs['payload'].get('pageNo') for call in read.call_args_list], [None, 1, 2])
        self.assertEqual((ep.number, ep.link, info.language), (2, GS, 'fr'))
        self.assertEqual(download._source_request(info, ep)['chap_id'], '102')
        with self.assertRaises(media.MediaError):
            catalog.parse_page(GS[:-3] + '888').select()

    def test_incomplete_catalog_skips_only_its_own_series(self):
        other = ('抖音', 'https://www.douyin.com/video/1')
        with patch('DramaCatalog.read', side_effect=goodshort([0, 2])) as read:
            links, warning = catalog.resolve_links(links_from_text(GS + ' ' + GS[:-1] + '1', None) + [other])
        self.assertEqual(links, [dict(platform=other[0], url=other[1])])
        self.assertIn('不完整', warning)
        self.assertEqual(read.call_count, 3)

    def test_shortmax_uses_matching_nuxt_catalog_and_only_public_metadata(self):
        nodes = [{'shortPlayId': 1, 'episodeList': 2}, '55', [],
                 {'shortPlayId': 4, 'episodeList': 5, 'shortPlayName': 6, 'lockBegin': 9},
                 24403, [8, 7], '测试', {'episodeNum': 9}, {'episodeNum': 10, 'encryptedVideoUrl': 11},
                 1, 2, 'secret']
        text = '<script type="application/json" id="__NUXT_DATA__">' + json.dumps(nodes) + '</script>'
        with patch('DramaCatalog.read', return_value=text):
            info, ep = catalog.parse_page(SM).select()
        self.assertEqual((ep.link, info.official_count, len(info.episodes)), (SM, 1, 2))
        self.assertNotIn('secret', json.dumps(info.preview()))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        catalog.load.cache_clear()
        self.addCleanup(catalog.load.cache_clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        with patch('DramaCatalog.read', return_value=dramabox()):
            self.info, self.ep = catalog.parse_page(DB).select()
        self.first = self.info.episodes[0]

    def test_dramabox_requires_matching_video_id_and_trusted_host(self):
        valid = 'https://video.dramaboxdb.com/902.mp4'
        reply = dict(ok=True, videoUrl=DIRECT, qualities=[
            dict(quality='1080p', url=valid), dict(quality='1440p', url=valid.replace('902', '102')),
            dict(quality='2160p', url=valid.replace('.com', '.com.invalid'))])
        self.assertEqual(download._from_player(catalog.DB, self.ep, reply), valid)
        self.assertIsNone(download._from_player(catalog.DB, self.ep, dict(ok=True, videoUrl=DIRECT)))

    def test_windows_root_bundle_keeps_verification_and_explicit_override(self):
        media._windows_tls.cache_clear()
        self.addCleanup(media._windows_tls.cache_clear)
        with patch.dict(os.environ, {'SSL_CERT_FILE': ''}):
            context = media._windows_tls()
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertGreater(context.cert_store_stats()['x509_ca'], 0)
        media._windows_tls.cache_clear()
        with patch.dict(os.environ, {'SSL_CERT_FILE': 'custom.pem'}), patch('certifi.where') as certs:
            media._windows_tls()
            certs.assert_not_called()
        with patch.object(media, 'build_opener') as builder:
            builder.return_value.open.side_effect = URLError(ssl.SSLCertVerificationError())
            with self.assertRaisesRegex(media.MediaError, '证书验证失败'):
                media.open_url(DIRECT, download.VIDEO_HOSTS[catalog.DB], '视频')
            builder.return_value.open.assert_called_once()

    def test_official_first_and_throttling(self):
        with patch.object(download, 'alternate') as alt, patch.object(download, '_download') as fetch:
            fetch.return_value = ({'path': 'ok'}, False)
            result = download.download_one(self.first.link, self.folder, silent)
            self.assertEqual(result['source'], catalog.DB)
            self.assertEqual(fetch.call_args.args[0], DIRECT)
            self.assertNotIn('secret', json.dumps(result))
            fetch.side_effect = media.RateLimited('限流')
            failed = download.download_one(self.first.link, self.folder, silent)
            self.assertEqual(failed['error_code'], 'rate_limited')
            alt.assert_not_called()

    def test_wrong_version_or_number_fails_before_transfer(self):
        with patch.object(download, 'alternate') as alt:
            for key, n in [(self.info.key, 1), ('DramaBox-' + BOOK, 2)]:
                result = download.download_one(DB, self.folder, silent, key, n)
                self.assertIn('变更', result['error'])
                self.assertFalse(result['files'])
            alt.assert_not_called()

    def test_retry_reuses_valid_file_only_in_corresponding_directory(self):
        stage = self.folder / ('剧名 [' + self.info.key + ']') / '.处理中'
        stage.mkdir(parents=True)
        target = stage.parent / '第02集.mp4'
        target.write_bytes(b'0000ftyp')
        with patch.object(download, 'verify', return_value={'path': str(target)}) as verify, \
                patch.object(download, 'thumbnail', return_value='cached.jpg'), \
                patch.object(download, 'alternate') as alt:
            result = download.download_one(DB, stage, silent)
            self.assertTrue(result['reused'])
            self.assertEqual(result['files'][0]['thumbnail'], 'cached.jpg')
            verify.assert_called_once_with(target, 11.0)
            alt.assert_not_called()
            self.assertIsNone(download._local(self.folder / 'temp' / target.name, self.info, 11.0))

    def test_hls_requires_complete_unencrypted_trusted_playlist(self):
        hosts = ('.shorttv.live',)
        url = 'https://video.shorttv.live/a/list.m3u8'
        content = '#EXTM3U\n#EXTINF:1.5,\na.ts\n#EXTINF:2,\n../b.ts\n#EXT-X-ENDLIST'
        with patch.object(media, 'read', return_value=content):
            self.assertEqual(media.playlist(url, hosts),
                             (['https://video.shorttv.live/a/a.ts', 'https://video.shorttv.live/b.ts'], 3.5))
        for invalid in (content[:-4], content.replace('a.ts', 'https://invalid.example/a.ts'),
                        content.replace('a.ts', 'file:///tmp/x'), content.replace('a.ts', ''),
                        content.replace('a.ts', '#EXT-X-KEY:METHOD=AES-128\na.ts'),
                        content.replace('2,', '0,'), content.replace('2,', 'nan,')):
            with patch.object(media, 'read', return_value=invalid), self.assertRaises(media.MediaError):
                media.playlist(url, hosts)
        with self.assertRaises(media.MediaError):
            media.Redirect(hosts).redirect_request(None, None, 302, '', {}, 'https://shorttv.live.example/x')
