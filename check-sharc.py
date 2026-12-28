"""Check a private CorOS Models log after editing both Stevie T blocks."""
import re
import sys
from pathlib import Path

RECEIPT = re.compile(r'\[qc-sharc\] core=(\d+) slot=(\d+) model=(\d+) op=(\w+) (.+)')
TARGETS = {14000, 12000}


def check(lines):
    slots = {}
    initialized = set()
    changed = set()
    ack = 0
    ready = preset = False
    for line in lines:
        if 'Loading Preset ' in line:
            preset = 'Loading Preset Stevie T' in line
            ready = False
            slots.clear()
            initialized.clear()
            changed.clear()
            ack = 0
        if not preset:
            continue
        if re.search(r'ZenUI process died|Index out of range|std::bad_alloc|Failed to load module', line):
            raise ValueError('Guest error during preset test')
        m = RECEIPT.search(line)
        if m:
            core, slot, model = map(int, m.group(1, 2, 3))
            if core != 1:
                continue
            if m[4] == '1c':
                slots[slot] = model
            elif model in TARGETS and slots.get(slot) == model:
                if not ready and m[4] == '1d':
                    initialized.add(model)
                if ready and m[4] in ('02', '03', '1d'):
                    changed.add(model)
        if m := re.search(r'\[qc-uio\] native receiver core=1 mask=([0-9a-f]+)', line):
            ack |= int(m[1], 16)
        if 'Module loading complete' in line:
            ready = True
    active = {model for slot, model in slots.items() if ack & (1 << slot)}
    if not ready or not TARGETS <= active or initialized != TARGETS:
        raise ValueError('Need both virtual starts, acknowledgments and initial values')
    if changed != TARGETS:
        raise ValueError('Need post-load writes to both virtual modules')
    print('Core 2 received both module starts, initial values and subsequent parameter writes.')


if __name__ == '__main__':
    with Path(sys.argv[1]).open(errors='replace') as stream:
        check(stream)
