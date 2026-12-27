"""Decode the ZenUI 3.1.0 ARM-side preset trace. No live device access."""
import argparse
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

TX = re.compile(r'\[qc-tx\] core=(\d+) bytes=(\d+) data=([0-9a-f]+)')
OP = re.compile(r'\[qc-op\] core=(\d+) type=(\w+) len=(\d+)')
RX = re.compile(r'module start reply core=(\d+) slots=([0-9a-f]+)')
names = {0x20:'MasterMute',0x19:'LimiterBypass',0x1f:'EnableAll',0x16:'TempoChange',
         0xa:'DiagnosticsRequest',0x1d:'BulkParameterChange',0x43:'SlaveBootRetry',
         0x39:'BulkModelBypass',0x31:'TunerMuteMessage',0x0e:'MeterRequest'}


def decode(lines, catalog):
    slots = {}
    for line in lines:
        if 'Loading Preset ' in line:
            slots.clear()
            yield '--- Loading preset ---'
        elif 'Module loading complete' in line:
            yield 'ZenUI: Module loading complete'
        elif m := RX.search(line):
            yield f'SIM RX 0c core={m[1]} started=0x{m[2]} failed=0 (logged after dispatch)'
        elif m := OP.search(line):
            op = int(m[2], 16)
            yield f'TX {op:02x} core={m[1]} bytes={m[3]} {names.get(op,"")}'.rstrip()
        elif m := TX.search(line):
            data = bytes.fromhex(m[3])
            if len(data) != int(m[2]) or len(data) < 16:
                raise ValueError('Short packet')
            op, core, slot, flag, index, size, aux = struct.unpack_from('<4BIII', data)
            if core != int(m[1]) or size != len(data):
                raise ValueError('Header mismatch')
            if op == 0x1c:
                if size != 16 + 12*aux:
                    raise ValueError('Bad start record count')
                yield f'TX 1c core={core} BulkStartModel records={aux}'
                for model, pos, high, last in struct.iter_unpack('<IHHI', data[16:]):
                    name, params = catalog.get(model, ('?', []))
                    slots[core,pos] = params
                    yield f'  slot={pos} id={model} {name} high={high} last={last:#x}'
            elif op == 0x1d:
                if size != 16 + 12*aux:
                    raise ValueError('Unexpected bulk parameter layout')
                yield f'TX 1d core={core} BulkParameterChange records={aux} word4={index}'
                for pos, param, value in struct.iter_unpack('<IIf', data[16:]):
                    params = slots.get((core,pos), [])
                    name = params[param] if param < len(params) else '?'
                    yield f'  slot={pos} param={param} {name}={value:.8g}'
            elif op in (2,3):
                value, = struct.unpack('<f' if op == 2 else '<i', data[16:])
                params = slots.get((core,slot), [])
                name = params[index] if index < len(params) else '?'
                yield f'TX {op:02x} core={core} slot={slot} param={index} {name}={value} aux={aux}'
            else:
                yield f'TX {op:02x} core={core} bytes={size} aux={aux} payload={data[16:].hex()}'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    xml = Path(__file__).with_name('ModelRepo-4.0.1.xml')
    catalog = {int(m.get('id')): (m.get('name'), [p.get('name') for p in m.findall('Parameter')])
               for m in ET.parse(xml).iter('Model')} if xml.is_file() else {}
    print('Sampled trace. ' + ('Labels inferred from CorOS 4.0.1.' if catalog else 'No catalog supplied.'))
    with args.log.open(errors='replace') as stream:
        for entry in decode(stream, catalog):
            print(entry)
