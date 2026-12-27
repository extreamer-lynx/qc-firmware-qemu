"""Read-only checks of the USB receive switch in the CorOS 3.1.0 ARM ELF."""
from pathlib import Path
import hashlib, struct, sys

data = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(data).hexdigest() != '503d3d7774a535f78ded4b8b98d089d8d50d04a23a254dd68b859f156cd973fd':
    raise SystemExit('Different ZenUI build, addresses have not been verified')

def word(address):
    return struct.unpack_from('<I', data, address - 0x8000)[0]

def check(address, instruction):
    if word(address) != instruction:
        raise ValueError(hex(address))

check(0x239e00, 0xe2411001)  # subtract one from message ID
check(0x239e10, 0xe351003c)  # index <= 60
check(0x239e14, 0x979ff101)  # conditional load PC from table
check(0x239e18, 0xea00005c)  # default branch
end = 0x239e18 + 8 + 4 * (word(0x239e18) & 0xffffff)
for i,op in enumerate([0xe24bd01c,0xecbd8b02,0xe8bd88f0]):
    check(end+4*i,op)  # restore stack, d8 and saved registers, return
for ident,name in enumerate(['Connection','NewModels','ModelRepo','ResetCommsBuffers'],49):
    descriptor = bytes([10,len(name)]) + name.encode() + bytes([16,ident])
    if descriptor not in data:
        raise ValueError(name)
    entry = 0x239e14 + 8 + 4*(ident-1)
    target = word(entry)
    print(ident,name,hex(entry),'->',hex(target),'return' if target == end else 'handler')
    if (target == end) != (ident == 51):
        raise ValueError(name)
