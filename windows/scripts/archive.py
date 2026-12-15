import hashlib,sys,zipfile
from pathlib import Path
source,destination=map(Path,sys.argv[1:])
with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for file in source.rglob('*'):
  if file.is_file():z.write(file,str(Path('黑喵下崽')/file.relative_to(source)))
print(destination,destination.stat().st_size,hashlib.sha256(destination.read_bytes()).hexdigest())
