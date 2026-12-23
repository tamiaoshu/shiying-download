"""队列成片提交时不覆盖用户数据，预览与历史引用已发布的文件。"""
import concurrent.futures
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from Storage import publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.stage = self.output / '.处理中'
        self.stage.mkdir()

    def save(self, index):
        stage = self.stage / str(index)
        stage.mkdir()
        item = stage / '抖音示例.jpg'
        item.write_bytes(bytes([index]))
        result = publish({'status': 'success', 'files': [{'path': str(item)}]}, stage, self.output)
        return Path(result['files'][0]['path'])

    def test_existing_and_simultaneous_downloads_are_never_overwritten(self):
        old = self.output / '抖音示例.jpg'
        old.write_bytes(b'old')
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            paths = list(pool.map(self.save, range(1, 9)))
        self.assertEqual(old.read_bytes(), b'old')
        self.assertEqual(len(set(paths)), 8)
        self.assertEqual([p.read_bytes() for p in paths], [bytes([i]) for i in range(1, 9)])

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS 的排他重命名')
    def test_mac_uses_rename_for_new_download_instead_of_link(self):
        with patch('Storage.os.link', side_effect=AssertionError('unexpected hard link')):
            self.assertEqual(self.save(1).read_bytes(), bytes([1]))
        self.assertFalse((self.stage / '1/抖音示例.jpg').exists())

    def test_outside_path_and_symlink_are_not_published(self):
        other = self.output / '原文件.jpg'
        other.write_bytes(b'protected')
        link = self.stage / 'alias.jpg'
        link.symlink_to(other)
        for path in (other, link):
            with self.assertRaises(ValueError):
                publish({'status': 'success', 'files': [{'path': str(path)}]}, self.stage, self.output)
        self.assertEqual(other.read_bytes(), b'protected')
