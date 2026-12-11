"""真实Netscape格式回归：无值Cookie不能丢掉整站登录，其他域不能混入。"""
import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from Runtime import set_site_session, site_cookie

class CookieImportTests(unittest.TestCase):
    def test_app_session_is_scoped_and_does_not_enable_chrome(self):
        self.addCleanup(set_site_session, None)
        set_site_session({'domain': 'douyin.com', 'cookies': [
            {'domain': '.douyin.com', 'name': 'sessionid', 'value': 'own-test-session'},
            {'domain': '.evil-douyin.com', 'name': 'sessionid', 'value': 'foreign'},
            {'domain': '.tiktok.com', 'name': 'sessionid', 'value': 'foreign'},
            {'domain': '.douyin.com', 'name': 'expired', 'value': 'old', 'expirationDate': 1},
        ]})
        with (patch('Runtime.WINDOWS', True), patch.dict(os.environ, {'SHIYING_USE_BROWSER': '0'}, clear=True)):
            self.assertEqual([(c.name, c.value) for c in site_cookie('douyin.com')],
                             [('sessionid', 'own-test-session')])
            self.assertEqual(site_cookie('tiktok.com'), [])

    def test_valueless_cookie_does_not_break_header_or_domain_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'cookies.txt'
            file.write_text('# Netscape HTTP Cookie File\n'
                '.douyin.com\tTRUE\t/\tTRUE\t2147483647\tsid\ttest-session\n'
                '.douyin.com\tTRUE\t/\tTRUE\t2147483647\t\tvalueless\n'
                '.douyin.com\tTRUE\t/\tTRUE\t2147483647\tempty\t\n'
                '.evil-douyin.com\tTRUE\t/\tTRUE\t2147483647\tsid\tforeign\n')
            with patch.dict(os.environ,{'SHIYING_COOKIE_FILE':str(file)}):
                cookies=site_cookie('douyin.com')
            self.assertEqual({c.name for c in cookies},{'sid','empty'})
            header='; '.join(c.name+'='+c.value for c in cookies)
            self.assertIn('sid=test-session',header)
            self.assertNotIn('foreign',header)
            self.assertNotIn('valueless',header)

if __name__=='__main__':unittest.main()
