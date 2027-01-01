"""Build the standalone zipapp. Usage: python build_package.py dist"""
from pathlib import Path
import sys
import zipfile


def build(dest):
    root = Path(__file__).resolve().parent
    dest.mkdir(parents=True, exist_ok=True)
    package = dest / 'astra-aegus-stage1.zip'
    entries = {'__main__.py': 'aegus.py', 'README.md': 'README.md'}
    for name in ('appearances.json', 'dialogue.json', 'urban_aegus.primitive', 'fauna_aegus.primitive'):
        entries['data/' + name] = 'data/' + name
    with zipfile.ZipFile(package, 'x') as out:
        for name, src in entries.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            data = (root / src).read_bytes().replace(b'\r\n', b'\n')
            out.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    return package


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python build_package.py dist')
    print(build(Path(sys.argv[1])))
