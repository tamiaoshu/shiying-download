"""平台路径与子进程选项；Mac 默认值保持既有行为。"""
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

def tool(name):
    if name == 'node' and os.environ.get('SHIYING_NODE'):
        return os.environ['SHIYING_NODE']
    bundled = TOOLS / (name + '.exe' if WINDOWS else name)
    return str(bundled) if bundled.is_file() else (shutil.which(name) or str(bundled))

def chrome_profile():
    return (Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Google/Chrome/User Data/Default'
            if WINDOWS else Path.home() / 'Library/Application Support/Google/Chrome/Default')

def site_cookie(domain):
    """仅筛选对应站点；手动导入优先，未导入才访问明确开启的Chrome。"""
    import http.cookiejar
    manual = os.environ.get('SHIYING_COOKIE_FILE')
    if manual:
        jar = http.cookiejar.MozillaCookieJar(manual)
        jar.load(ignore_discard=True, ignore_expires=False)
    else:
        import browser_cookie3
        root = chrome_profile()
        path = root / 'Network/Cookies' if (root / 'Network/Cookies').exists() else root / 'Cookies'
        jar = browser_cookie3.chrome(cookie_file=str(path), domain_name=domain)
    domain = domain.lstrip('.')
    # Netscape 格式允许无值条目；它们不能拼接成请求头，也不能使整组登录 Cookie 丢失。
    return [c for c in jar if c.name and isinstance(c.value, str) and
            (c.domain.lstrip('.') == domain or c.domain.endswith('.' + domain))]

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
