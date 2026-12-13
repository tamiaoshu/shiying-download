"""平台路径与子进程选项；Mac 默认值保持既有行为。"""
from http.cookiejar import Cookie, MozillaCookieJar
import os
from pathlib import Path
import shutil
import signal
import subprocess

WINDOWS = os.name == 'nt'
TOOLS = Path(os.environ.get('SHIYING_TOOLS', '/opt/homebrew/bin'))
SUPPORT = Path(os.environ.get('SHIYING_SUPPORT') or (
    str(Path(os.environ.get('APPDATA', Path.home())) / '拾影下载') if WINDOWS
    else str(Path.home() / 'Library/Application Support/拾影下载')))

_site_session = {}

def set_site_session(session):
    """接收本次任务在 Windows 应用内登录窗口的同站点会话。"""
    _site_session.clear()
    if (isinstance(session, dict) and session.get('domain') in ('douyin.com', 'tiktok.com')
            and isinstance(session.get('cookies'), list)):
        _site_session.update(session)

def app_site_cookies(domain):
    if _site_session.get('domain') != domain:
        return []
    host = 'www.' + domain
    accepted = []
    for item in _site_session.get('cookies', []):
        if not isinstance(item, dict):
            continue
        cookie_domain = item.get('domain', '')
        name, value = item.get('name', ''), item.get('value', '')
        path = item.get('path') or '/'
        if not all(isinstance(part, str) for part in (cookie_domain, name, value, path)):
            continue
        suffix = cookie_domain.lstrip('.')
        if not (suffix == domain or suffix.endswith('.' + domain)) or not name or any(c in name + value for c in '\r\n;'):
            continue
        if not path.startswith('/') or path.startswith('//'):
            continue
        expiry = item.get('expirationDate')
        if expiry is not None and not isinstance(expiry, (int, float)):
            continue
        accepted.append(Cookie(
            version=0, name=name, value=value, port=None, port_specified=False,
            domain=cookie_domain, domain_specified=cookie_domain.startswith('.'),
            domain_initial_dot=cookie_domain.startswith('.'), path=path, path_specified=True,
            secure=bool(item.get('secure')), expires=int(expiry) if expiry is not None else None,
            discard=expiry is None, comment=None, comment_url=None, rest={},
        ))
    return [cookie for cookie in accepted if not cookie.is_expired()]

def has_app_site_session(domain):
    return _site_session.get('domain') == domain

def tool(name):
    if name == 'node' and os.environ.get('SHIYING_NODE'):
        return os.environ['SHIYING_NODE']
    bundled = TOOLS / (name + '.exe' if WINDOWS else name)
    return str(bundled) if bundled.is_file() else (shutil.which(name) or str(bundled))

def chrome_profile():
    return (Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Google/Chrome/User Data/Default'
            if WINDOWS else Path.home() / 'Library/Application Support/Google/Chrome/Default')

def chrome_cookie_files():
    default_root = chrome_profile()
    user_data = default_root.parent
    roots = [default_root]
    try:
        if user_data.is_dir():
            others = sorted(
                (p for p in user_data.iterdir() if p.is_dir() and p.name.startswith('Profile ')),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            roots.extend(others)
    except OSError:
        pass
    files = []
    for root in roots:
        path = root / 'Network/Cookies' if (root / 'Network/Cookies').exists() else root / 'Cookies'
        try:
            if path.exists():
                files.append(path)
        except OSError:
            if root == default_root:
                files.append(path)
    return files or [default_root / 'Cookies']

def site_cookie(domain):
    """仅使用对应站点，优先使用应用内登录，其次是导入文件和已开启的浏览器。"""
    domain = domain.lstrip('.')
    if cookies := app_site_cookies(domain):
        return cookies
    manual = os.environ.get('SHIYING_COOKIE_FILE')
    if manual:
        jar = MozillaCookieJar(manual)
        jar.load(ignore_discard=True, ignore_expires=False)
        return [c for c in jar if c.name and isinstance(c.value, str) and
                (c.domain.lstrip('.') == domain or c.domain.endswith('.' + domain))]
    if WINDOWS and os.environ.get('SHIYING_USE_BROWSER') != '1':
        return []
    import browser_cookie3
    import tempfile
    best = []
    best_has_auth = False
    last_error = None
    for path in chrome_cookie_files():
        try:
            with tempfile.TemporaryDirectory(prefix='shiying-ck-') as tmp:
                local_db = Path(tmp) / 'Cookies'
                shutil.copy2(path, local_db)
                for suffix in ('-wal', '-shm'):
                    wal = Path(str(path) + suffix)
                    try:
                        if wal.is_file():
                            shutil.copy2(wal, Path(str(local_db) + suffix))
                    except OSError:
                        pass
                jar = browser_cookie3.chrome(cookie_file=str(local_db), domain_name=domain)
            matched = [c for c in jar if c.name and isinstance(c.value, str) and
                       (c.domain.lstrip('.') == domain or c.domain.endswith('.' + domain))]
            has_auth = any(c.value and c.name in ('sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard') for c in matched)
            if has_auth and any(c.value and c.name == 'msToken' for c in matched):
                return matched
            if has_auth and not best_has_auth:
                best = matched
                best_has_auth = True
            elif matched and not best:
                best = matched
        except Exception as err:
            last_error = err
    if not best and not WINDOWS:
        safari_fn = getattr(browser_cookie3, 'safari', None)
        if safari_fn:
            try:
                jar = safari_fn(domain_name=domain)
                best = [c for c in jar if c.name and isinstance(c.value, str) and
                        (c.domain.lstrip('.') == domain or c.domain.endswith('.' + domain))]
            except Exception:
                pass
    if best:
        return best
    if last_error:
        raise last_error
    return []

def process_options(group=False):
    if WINDOWS:
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    return {'umask': 0o077, **({'start_new_session': True} if group else {})}

def quiet_options():
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if WINDOWS else {}

def stop_process(proc, group=False):
    if proc.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(['taskkill.exe', '/PID', str(proc.pid), '/T', '/F'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **quiet_options())
    elif group:
        os.killpg(proc.pid, signal.SIGTERM)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if group and not WINDOWS:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        proc.wait()
