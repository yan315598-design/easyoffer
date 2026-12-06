"""Stamp or verify the fingerprint of the unpacked runtime, independent of Git or line endings."""
import argparse
import hashlib
import json
from pathlib import Path
import re

def build_id(root):
    path = root / 'manifest.json'
    obj = json.loads(path.read_text(encoding='utf-8'))
    version = obj['version']
    obj.pop('version_name', None)
    h = hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode())
    for group in ('scripts','popup','options','icons','styles','fonts','vendor'):
        for p in sorted((root/group).rglob('*'),key=lambda f:f.as_posix()):
            if not p.is_file(): continue
            data=p.read_bytes()
            if p.name.upper() in {'LICENSE','NOTICE'} or p.suffix.lower() in {'.html','.css','.js','.json','.svg','.txt','.md'}:
                data=data.replace(b'\r\n',b'\n')
            h.update(p.relative_to(root).as_posix().encode()+b'\0'+hashlib.sha256(data).digest())
    return f"{version} ({h.hexdigest()[:12]})"

if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]/'job-autofill-assistant')
    ap.add_argument('--stamp',action='store_true')
    args=ap.parse_args()
    path=args.root/'manifest.json'
    original=path.read_text(encoding='utf-8')
    expected=build_id(args.root)
    if args.stamp:
        text=re.sub(r'\n  "version_name": "[^"]*",','',original)
        text=re.sub(r'(\n  "version": "[^"]*",)',lambda m: m.group(1)+'\n  "version_name": "'+expected+'",',text,count=1)
        path.write_text(text,encoding='utf-8',newline='\n')
    elif json.loads(original).get('version_name')!=expected:
        raise SystemExit('Build fingerprint mismatch. Run tools/build_id.py --stamp after final runtime changes.')
    print(expected)
