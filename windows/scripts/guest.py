"""对正在运行的本机Windows虚拟机执行明确的开发与验证命令。"""
import base64,subprocess,sys
code="[Console]::OutputEncoding = [Text.UTF8Encoding]::new(); $ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "+sys.argv[1]
encoded=base64.b64encode(code.encode('utf-16-le')).decode()
p=subprocess.run(['/usr/local/bin/prlctl','exec','Windows 11','--current-user','powershell.exe','-NoProfile','-EncodedCommand',encoded],capture_output=True)
sys.stdout.write(p.stdout.decode('utf-8','replace'));sys.stderr.write(p.stderr.decode('utf-8','replace')[:3000]);sys.exit(p.returncode)
