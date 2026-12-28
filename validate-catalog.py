"""Validate the optional user-supplied XML before copying it to the guest."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def validate(path):
    with path.open('rb') as stream:
        data = stream.read(2 * 1024 * 1024 + 1)
    if not 0 < len(data) <= 2 * 1024 * 1024:
        raise ValueError("expected 1 byte to 2 MiB")
    text = data.decode('utf-8-sig')
    if '<!DOCTYPE' in text or '\0' in text:
        raise ValueError("expected plain UTF-8 XML without a DTD")
    root = ET.fromstring(text)
    if root.tag != 'Models':
        raise ValueError("expected a Models root")
    ids = [int(m.attrib['id']) for m in root.findall('Category/Model')]
    if not ids or any(i < 0 or i > 0xffffffff for i in ids):
        raise ValueError("expected numeric model IDs")
    print(f'[qc-catalog] Local XML contains {len(ids)} models')


if __name__ == '__main__':
    try:
        validate(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, ET.ParseError) as exc:
        sys.exit(f'Cannot load local ModelRepo XML: {exc}')
