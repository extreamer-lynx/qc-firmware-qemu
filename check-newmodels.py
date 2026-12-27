"""Read-only assertions for the CorOS 3.1.0 NewModels handler. No USB I/O."""
import hashlib
from pathlib import Path
import struct
import sys

image = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(image).hexdigest() != '503d3d7774a535f78ded4b8b98d089d8d50d04a23a254dd68b859f156cd973fd':
    raise SystemExit('Requires the verified CorOS 3.1.0 ZenUI ELF')

def check(pc, value):
    actual = struct.unpack_from('<I', image, pc - 0x8000)[0]
    if actual != value:
        raise ValueError(f'{pc:#x}: {actual:#x} != {value:#x}')

def call(pc, target):
    check(pc, 0xeb000000 | (((target - pc - 8) >> 2) & 0xffffff))

schema = (b'\x0a\x10NewModelsMessage\x12\x36\x0a\x06action\x18\x01\x20\x01\x28\x0e'
          b'\x32\x26.cortex_protobuf_v2.MessageAction.Enum'
          b'\x12\x17\x0a\x0arequest_id\x18\x02\x20\x01\x28\x04H\x00\x88\x01\x01'
          b'\x12\x0e\x0a\x06models\x18\x03\x20\x03\x28\x0d\x42\x0d\x0a\x0b_request_id')
if schema not in image or b'\x0a\x09NewModels\x10\x32' not in image:
    raise ValueError('Unexpected protobuf descriptor')
check(0x239e1c + 49*4, 0x23a1bc)
call(0x23a1c4, 0x2424b0)
call(0x2424e8, 0x2c940)  # ParseFromArray
call(0x242524, 0xc2db8)
check(0xc2dcc, 0xe3530002)
check(0xc2dd4, 0x0a00009c)  # DELETE
check(0xc2dd8, 0xe3530003)
check(0xc2ddc, 0x1a00007c)  # other than READ -> epilogue
call(0xc2e18, 0x1acca0)
call(0xc3068, 0x1acca0)
check(0x1ad168, 0xcf6870)
check(0x1af194, 0xcf6870)
call(0x1acce4, 0x30abc)  # QSettings::beginGroup
call(0x1accf4, 0x2ef68)  # childKeys
call(0x1acf9c, 0x315cc)  # QString::toInt
check(0xc2f8c, 0xe3a02032)
call(0xc311c, 0x31208c)
call(0x3120b0, 0x1aec80)
call(0x1af030, 0x30fc0)  # QListData::remove
call(0x1aeee8, 0x616e70)
call(0x616ea8, 0x31cbc)  # QSettings::setValue
print('Verified NewModels schema, dispatch, READ and DELETE paths in CorOS 3.1.0')
