"""Check a CorOS UIO run and print only startup diagnostics, never the raw log."""
import re
import struct
import sys
from pathlib import Path

def check(serial, probe):
    events = serial.split('[qc-boot] ZenUI=')
    if len(events) != 2:
        raise ValueError('Expected one ZenUI boot')
    boot = events[1]
    if re.search(r'core [12] timeout|ZenUI process died|Segmentation fault', boot):
        raise ValueError('DSP timeout or ZenUI crash')
    if 'Connection to SOC1 DSP cores succeeded' not in boot:
        raise ValueError('Missing connection confirmation')
    for line in (0, 1):
        tx = f'[qc-boot] tx={0x4b+line:02x} scheduling rx={0x21+line:02x}'
        rx = f'[qc-boot] queue={line} rx={0x21+line:02x} length=9'
        if boot.count(tx) != 1 or boot.count(rx) != 1:
            raise ValueError(f'Missing or repeated startup message for queue {line}')
    if '[compile] discovery bytes core1=1 core2=1' not in probe:
        raise ValueError('Missing native discovery result')
    if 'Loading Preset Stevie T' not in boot or 'Module loading complete' not in boot:
        raise ValueError('Incomplete preset load')
    print('Native startup wait completed on both cores without timeout')
    print('ZenCrypto::Decrypt failed occurrences:', boot.count('ZenCrypto::Decrypt failed'))
    for line in boot.splitlines():
        if re.search(r'^\[qc-boot\] (tx|queue)=|^\[qc-uio\] (using native|ZenUI read|native receiver)|Connection to SOC1 DSP cores succeeded|Model Repo parse error|Loading Preset Stevie T|Module loading complete', line):
            print(line.rstrip())
    for data in re.findall(r'\[qc-tx\] core=1 bytes=\d+ data=(1c[0-9a-f]+)', boot):
        records = struct.iter_unpack('<IHHI', bytes.fromhex(data)[16:])
        print('Module IDs:', [r[0] for r in records])
    for line in probe.splitlines():
        if re.match(r'^\[compile\] (discovery bytes|missing id=(14000|12006) |row=0 col=[34] )', line):
            print(line)

if __name__ == '__main__':
    serial, probe = sys.argv[1:]
    check(Path(serial).read_text(errors='replace'), Path(probe).read_text(errors='replace'))
