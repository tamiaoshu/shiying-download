"""统一下载目录与无覆盖发布；下载中间文件不混入成品列表。"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from Runtime import WINDOWS, SUPPORT, tool, quiet_options
DEFAULT_OUTPUT = Path.home() / 'Downloads/黑喵下崽'


def saved_output():
    try:
        data = json.loads((SUPPORT / 'preferences.json').read_text())
        value = data.get('outputDirectory')
        if isinstance(value, str) and value.strip():
            return Path(value).expanduser().resolve()
    except (OSError, ValueError):
        pass
    return DEFAULT_OUTPUT


def thumbnail(path):
    """从已校验的本地视频生成预览，不访问任何网站。"""
    folder = SUPPORT / 'Thumbnails'
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256((str(path) + str(path.stat().st_mtime_ns)).encode()).hexdigest()
    dest = folder / (key + '.jpg')
    try:
        if dest.is_file() and dest.stat().st_size > 0:
            return str(dest)
        completed = subprocess.run([tool('ffmpeg'), '-v', 'error', '-y',
                                    '-ss', '0', '-i', str(path), '-frames:v', '1',
                                    '-vf', 'scale=176:100:force_original_aspect_ratio=decrease',
                                    str(dest)], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=12, **quiet_options())
        if completed.returncode == 0 and dest.is_file():
            return str(dest)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def publish_exclusive(source, target):
    """同盘发布。成品已存在时统一抛出 FileExistsError，交由上层自动编号。"""
    if sys.platform == 'darwin':
        # macOS 10.12+。只移动本任务创建的文件，无需在“下载”目录创建硬链接。
        import ctypes
        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        rename.restype = ctypes.c_int
        rename_excl = 0x00000004  # sys/stdio.h: RENAME_EXCL
        if rename(os.fsencode(source), os.fsencode(target), rename_excl):
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), target)
    elif WINDOWS:
        os.rename(source, target)
    else:
        os.link(source, target)


def publish(result, staging, output):
    """仅发布后端已确认成功的文件，同名成品绝不覆盖。"""
    originals = result.get('files') or []
    if not originals:
        if result.get('status') == 'success':
            return {**result, 'status': 'failed', 'files': [], 'error': '没有生成有效媒体文件。'}
        return {**result, 'files': []}
    sources = []
    for item in originals:
        source = Path(item['path']).resolve()
        if not source.is_file() or not source.is_relative_to(staging.resolve()):
            raise ValueError('后端返回了任务目录之外的文件')
        sources.append(source)
    published = []
    for item, source in zip(originals, sources):
        stem, suffix = source.stem, source.suffix
        for index in range(1, 10001):
            name = source.name if index == 1 else f'{stem} ({index}){suffix}'
            target = output / name
            try:
                publish_exclusive(source, target)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError('同名文件过多，请更换文件名或保存目录。')
        entry = {**item, 'path': str(target)}
        if source.suffix.lower() in ('.mp4', '.mov', '.mkv', '.webm'):
            preview = thumbnail(target)
            if preview:
                entry['thumbnail'] = preview
        published.append(entry)
    return {**result, 'files': published}


def save_history(results, output, *, cancelled=False):
    folder = SUPPORT / 'History'
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().astimezone().strftime('%Y%m%d-%H%M%S-%f')
    record = {'created_at': dt.datetime.now().astimezone().isoformat(),
              'output': str(output), 'cancelled': cancelled, 'results': results}
    destination = folder / (stamp + '-' + uuid4().hex + '.json')
    temporary = destination.with_suffix('.tmp')
    try:
        with open(temporary, 'x', opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return str(destination)
