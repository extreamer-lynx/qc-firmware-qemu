"""Exercise the optional XML staging check without a guest image."""
from pathlib import Path
import subprocess
import sys
import tempfile

valid = b'<Models><Category><Model id="17"/></Category></Models>'
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'test.xml'
    for sample in (valid, b'', b'<Models>', b'<Other/>',
                   valid.replace(b'17', b'bad'), valid.replace(b'17', b'-1'),
                   b'<!DOCTYPE Models>' + valid, valid + b' ' * (2**21)):
        path.write_bytes(sample)
        result = subprocess.run([sys.executable, 'validate-catalog.py', path],
                                capture_output=True)
        if (result.returncode == 0) != (sample == valid):
            raise SystemExit('Unexpected XML validation result')
print('Local catalog checks passed.')
