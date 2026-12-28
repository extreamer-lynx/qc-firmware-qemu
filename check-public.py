"""Validate the Git index, including staged content, before publication."""
from pathlib import Path
import re
import subprocess

def git(*args):
    return subprocess.check_output(['git', *args])

special = {'docs/zenjack-pinout.svg', '.gitignore', '.gitattributes', '.github/workflows/checks.yml',
           'init-coros', 'start-coros-ui', 'send-encoder-event', 'wifi-setup'}
extensions = {'.c', '.h', '.py', '.sh', '.command', '.md', '.html'}
for raw in git('ls-files','-z').split(b'\0'):
    if not raw:
        continue
    name = raw.decode()
    if name not in special and Path(name).suffix not in extensions:
        raise SystemExit('Review unexpected tracked file: ' + name)
    if int(git('cat-file','-s',':'+name)) > 128*1024:
        raise SystemExit('Review large file: ' + name)
    content = git('show',':'+name).decode()
    if '\0' in content or re.search(r'[\u0400-\u04ff]', content):
        raise SystemExit('Expected English text: ' + name)
    if re.search(r'(?i)(?:/(?:Users|Volumes|home)/[^/\s]+/|Bearer\s+[\w.-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|[a-z0-9+/]{300,})',content):
        raise SystemExit('Review potential private data: ' + name)
print('Checked staged file types, sizes, language and selected privacy patterns.')
