"""Read-only comparison of saved CorOS preset slots with XML declarations."""
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
from subprocess import run
import xml.etree.ElementTree as ET
import shutil, hashlib

base = Path(__file__).resolve().parent
debug = shutil.which('debugfs') or '/usr/local/opt/e2fsprogs/sbin/debugfs'

def read(image, cmd):
    return run([debug, '-R', cmd, str(base.parent / image)], check=True, capture_output=True).stdout

def fields(data):
    pos = 0
    def varint():
        nonlocal pos
        value = 0
        for shift in range(0, 70, 7):
            v = data[pos]
            pos += 1
            value |= (v & 127) << shift
            if v < 128:
                return value
        raise ValueError('invalid varint')
    while pos < len(data):
        tag = varint()
        wire = tag & 7
        if wire == 0:
            value = varint()
        else:
            length = varint() if wire == 2 else {1: 8, 5: 4}[wire]
            value = data[pos:pos+length]
            if len(value) != length:
                raise ValueError('truncated field')
            pos += length
        yield tag >> 3, value

def children(data, number):
    return (v for k,v in fields(data) if k == number)

def blocks(data):
    for chain in children(data, 11):
        for block in children(chain, 5):
            ident = next(children(block, 1), 0)
            if ident:
                slots = {}
                for i,param in enumerate(children(block, 2)):
                    index = next(children(param, 6), i)
                    slots[index] = {k for scene in children(param, 5) for k,v in fields(scene) if k in (1,2,3)}
                yield ident, slots

xml = ET.parse(base/'ModelRepo-4.0.1.xml')
models = {int(m.attrib['id']): m for m in xml.iter('Model')}
def params(ident):
    m = models[ident]
    parent = int(m.get('clones', ident))
    return models[parent].findall('Parameter')

print('XML models',len(models),'categories',len(list(xml.iter('Category'))))
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    read('qc_p1.img', f'rdump "/opt/neuraldsp/Factory Library" "{root}"')
    files = list(root.rglob('*.pb'))
    assert files
    tails = Counter()
    for f in files:
        data = f.read_bytes()
        version = next(children(data,23),b'?').decode()
        for chain in children(data,11):
            for b in children(chain,5):
                if next(children(b,1),0) != 12006:
                    continue
                ps = list(children(b,2))
                kinds = tuple(sorted({k for v in children(ps[-1],5) for k,_ in fields(v)}))
                tails[version,len(ps),kinds] += 1
    print('Factory 12006 by modified version, size, final wire field (2=float)', tails)
    saved = [list(blocks(f.read_bytes())) for f in files]
    counts = Counter((i,len(s)) for preset in saved for i,s in preset)
    ids = {i for i,n in counts}
    print('Factory presets',len(files),'with blocks',sum(map(bool,saved)),'blocks',sum(counts.values()))
    print('Distinct saved IDs',len(ids),'in XML',len(ids & models.keys()),'missing',sorted(ids-models.keys()))
    print('Slot count minus base XML parameter count (by block, no implicit slots added)')
    differences = Counter()
    for (ident, size), occurrences in counts.items():
        if ident in models:
            differences[size - len(params(ident))] += occurrences
    print(differences)
    for ident in (14000,12006,12000):
        print('Factory',ident,'saved slots, occurrences',[(n,c) for (i,n),c in counts.items() if i==ident])
stevie = read('qc_p4.img','cat "/Presets/My Presets/Stevie T.pb"')
print('Stevie T SHA256',hashlib.sha256(stevie).hexdigest())
for i,slots in blocks(stevie):
    m = models[i]
    print(i,m.get('name'),'base',m.get('clones',i),'saved',len(slots),'XML base',len(params(i)))

ui = read('qc_p1.img','cat /opt/neuraldsp/ZenUI')
repo = read('qc_p1.img','cat /opt/neuraldsp/ModelRepo.xml')
assert len(ui)==13521512 and len(repo)==574113
print('ZenUI SHA256',hashlib.sha256(ui).hexdigest())
print('Stock ModelRepo.xml SHA256',hashlib.sha256(repo).hexdigest())
try:
    ET.fromstring(repo)
    print('Stock file parses as plain XML')
except ET.ParseError as e:
    print('Stock file fails direct XML parse:',e)
print('Literal references in ZenUI (absence does not exclude indirect handling)')
for text in ['/opt/neuraldsp/ModelRepo.xml','ModelRepoMessageSender','ModelRepoMessageReceiver','FileMessageSender','FileMessageReceiver','model_repo_xml','ImportModelRepo','Import Model Repo']:
    print(text,ui.count(text.encode()))

# Reconstruct the XML slot layout only, without running ZenUI or changing a preset.
print('\nStatic parser compatibility (not a ZenUI execution)')
if hashlib.sha256(ui).hexdigest() != '503d3d7774a535f78ded4b8b98d089d8d50d04a23a254dd68b859f156cd973fd':
    raise ValueError('Unverified ZenUI build')
import struct
def literals(start, end):
    words = struct.unpack_from(f'<{(end-start)//4}I', ui, start-0x8000)
    for i,a in enumerate(words):
        if (a & 0xfff00000) != 0xe3000000:
            continue
        for b in words[i+1:i+8]:
            if b & 0xfff0f000 != 0xe3400000 | (a & 0xf000):
                continue
            off = ((b & 4095)<<16) + (a & 4095) + ((a>>4)&61440) - 0x8000
            if 0x800000 < off < 0xc00000:
                yield ui[off:off+80].split(b'\0')[0].decode(errors='replace')
            break

known = set(literals(0x40e4f0,0x412a90))
print('Tags without a direct parser literal:', sorted({a.tag for a in xml.iter()} - known))
print('Attributes without a direct parser literal (indirect use possible):',
      sorted({k for a in xml.iter() for k in a.attrib} - known))
assert {'Parameter','clones','replaces','MUTE','BYPASS'} <= known
assert {'MIN_CABSIM_DB','MAX_CABSIM_DB'} <= set(literals(0x65840,0x658ac))
def macro_float(address):
    op = struct.unpack_from('<I',ui,address-0x8000)[0]
    assert op & 0xfff00000 == 0xe3400000
    high = (op & 4095) | ((op>>4)&61440)
    return struct.unpack('<f',struct.pack('<HH',0,high))[0]
print('Cabinet LEVEL macros in 3.1.0:',macro_float(0x65858),macro_float(0x65880))
def layout(ident, parents=()):
    if ident in parents:
        raise ValueError('cyclic clone')
    model = models[ident]
    slots = []
    if 'clones' in model.attrib:
        slots = layout(int(model.get('clones')),parents+(ident,))[:-2]
    for p in model.findall('Parameter'):
        if 'clones' in model.attrib and 'replaces' in p.attrib:
            index = int(p.get('replaces'))
            if not 0 <= index < len(slots):
                raise ValueError((ident,index))
            slots[index] = p.attrib
        else:
            slots.append(p.attrib)
    return slots + [dict(name=n,type='internal') for n in ('MUTE','BYPASS')]

errors=[]
for ident in models:
    try:
        layout(ident)
    except (KeyError,ValueError) as e:
        errors.append((ident,str(e)))
print('Clone/index check:',len(models)-len(errors),'of',len(models),'passed. Exceptions:',errors[:10])
versions = [next(children(stevie,k)).decode() for k in (22,23,24)]
print('Stevie T created, modified, oldest compatible:',versions)
assert versions == ['2.3.1']*3
# 0x55e868..894 skips the old trailing slot when the descriptor has grown.
# 0x55ee08..18 and 0x55eef0..ef1c route that saved float to count-2.
# Only reconstruct the two ordinary models in this preset, not special models.
for chain in children(stevie,11):
    for b in children(chain,5):
        ident = next(children(b,1),0)
        if ident not in (12006,14000):
            continue
        slots=layout(ident)
        saved={}
        for j,param in enumerate(children(b,2)):
            index=j  # 0x55e8d0 reads the repeated field by position
            saved[index]=[dict(fields(scene)) for scene in children(param,5)]
        print('Model',ident,'saved',len(saved),'predicted',len(slots))
        last = len(saved)-1
        mute = len(slots)-2
        assert slots[mute]['name']=='MUTE' and mute >= last
        values = saved.pop(last)
        assert len(values)==8 and all(2 in v for v in values)
        saved[mute] = values
        print('Stored',last,'-> descriptor',mute,'MUTE', [struct.unpack('<f',v[2])[0] for v in values])
        print('Descriptor index, name, type, stored type, check')
        for index in sorted(set(range(len(slots))) | saved.keys()):
            slot=slots[index] if index<len(slots) else {}
            values=saved.get(index,[])
            types={k for v in values for k in v if k in (1,2,3)}
            actual=','.join({1:'int',2:'float',3:'string'}[k] for k in sorted(types))
            expected=slot.get('type')
            if not values:
                result='no inline scene value'
            elif not slot:
                result='missing descriptor'
            elif expected=='internal':
                result='trailing MUTE float'
            elif expected=='string':
                result='string' if types=={3} else 'TYPE MISMATCH'
            else:
                result='numeric' if types and types <= {1,2} else 'TYPE MISMATCH'
            if 'replaces' in slot:
                match=all(v.get(3)==slot['defaultValue'].encode() for v in values) and bool(values)
                result+=f" default match={match} {slot['defaultValue']}"
            print(index,slot.get('name'),expected,actual or '-',result)
