"""红果官方 App 来源的 Node 下载适配；账号和旧红果软件配置保持独立。"""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

from Runtime import tool, process_options, stop_process

NODE = tool('node')
BACKEND = Path(__file__).with_name('HongguoBackend')


def download_one(platform, url, output, callback, use_browser=True):
    from Universal import verify_video
    output = Path(output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    result = {'platform': platform, 'url': url, 'status': 'failed', 'files': []}
    if not (BACKEND / 'node_modules/axios/package.json').is_file():
        result['error'] = '缺少红果下载组件，请重新安装拾影下载。'
        return result
    with tempfile.TemporaryDirectory(prefix='shiying-hongguo-run-') as tmp:
        root = Path(tmp)
        events_path = root / 'events.jsonl'
        error_path = root / 'errors'
        request = {'url': url, 'output': str(output)}
        with events_path.open('w+b') as events, error_path.open('w+b') as errors:
            proc = subprocess.Popen([NODE, str(BACKEND / 'bridge.cjs')], stdin=subprocess.PIPE,
                                    stdout=events, stderr=errors, cwd=root,
                                    env={**os.environ, 'TMPDIR': tmp}, **process_options(group=True))
            proc.stdin.write(json.dumps(request).encode())
            proc.stdin.close()
            read_offset = 0
            partial = b''
            final_paths = []
            last_stage = None
            saw_done = False
            start = time.monotonic()

            def receive():
                nonlocal read_offset, partial, last_stage, saw_done
                with events_path.open('rb') as stream:
                    stream.seek(read_offset)
                    data = stream.read()
                    read_offset += len(data)
                partial += data
                while b'\n' in partial:
                    line, partial = partial.split(b'\n', 1)
                    try:
                        item = json.loads(line)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    kind = item.get('event')
                    if kind == 'stage' and item.get('message') != last_stage:
                        last_stage = item.get('message')
                        callback('stage', message=last_stage)
                    elif kind == 'progress':
                        callback('progress', downloaded=item.get('downloaded', 0), speed=item.get('speed', 0))
                    elif kind == 'error':
                        result['error'] = item.get('message') or '红果下载未完成。'
                    elif kind == 'file' and item.get('path'):
                        final_paths.append(item['path'])
                    elif kind == 'done':
                        saw_done = True
                        final_paths.extend(item.get('files') or [])

            def keep_completed():
                result['files'] = []
                for raw in dict.fromkeys(final_paths):
                    path = Path(raw).resolve()
                    if path.is_relative_to(output) and path.is_file():
                        try:
                            result['files'].append(verify_video(path))
                        except Exception:
                            pass

            try:
                while proc.poll() is None:
                    receive()
                    # 单集和整剧均有明确上限；整剧当前最多运行两小时。
                    if time.monotonic() - start > 7200:
                        result['error'] = '红果下载超时，已完成的文件保留在保存目录。'
                        keep_completed()
                        return result
                    time.sleep(0.25)
                receive()
                if proc.returncode != 0 or not saw_done:
                    # 整剧途中失败时仍返回已经完成且验证有效的分集，不谎报整剧成功。
                    keep_completed()
                    result.setdefault('error', '红果下载组件未完成任务，请检查链接与网络后重试。')
                    return result
                callback('stage', message='正在检查红果本地视频…')
                paths = [Path(path).resolve() for path in dict.fromkeys(final_paths)]
                if not paths or any(not path.is_relative_to(output) or not path.is_file() for path in paths):
                    result['error'] = '红果未生成完整视频文件。'
                    return result
                result['files'] = [verify_video(path) for path in paths]
                result['status'] = 'success'
            except KeyboardInterrupt:
                receive()
                keep_completed()
                result['status'] = 'cancelled'
                result['error'] = '已停止红果下载，已完成的分集仍保留。'
            except Exception:
                keep_completed()
                result['error'] = '红果文件未通过检查，已保存的文件可在下载目录查看。'
            finally:
                stop_process(proc, group=True)
    return result
