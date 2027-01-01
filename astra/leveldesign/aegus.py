"""Install the Aegus starter area into a separate Ryzom Core leveldesign checkout."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ARCHIVE = getattr(getattr(__spec__, 'loader', None), 'archive', None)
DATA = (zipfile.Path(ARCHIVE) if ARCHIVE else Path(__file__).resolve().parent) / 'data'
BACKUP = '.astra-aegus-1'
MAP = 'primitives/primitives.cfg'
IDX = 'primitives/file_index.cfg'
REG = 'primitives/fyros/region_fyros.primitive'
NLAND = 'primitives/fyros/nland/'
RING = NLAND + 'ring_entry_fyros_newbie.primitive'
NPC = 'game_elem/creature/npc/'
BASE = NPC + 'newbieland/tryker_story4_narrator.creature'
NAMES = 'translation/translated/bot_names.txt'
IDS = 'game_elem/sheet_id.bin'
PHRASES = ('translation/work/phrase_wk.txt', 'translation/translated/phrase_wk.txt',
           'translation/translated/phrase_ru.txt', 'translation/translated/phrase_en.txt')
EDIT = (MAP, IDX, REG) + PHRASES
URBAN, FAUNA = 'urban_aegus.primitive', 'fauna_aegus.primitive'
QUEST = 'ASTRA_AEGUS_YUBO'
STYLES = json.loads((DATA / 'appearances.json').read_text(encoding='utf-8'))
TEXT = json.loads((DATA / 'dialogue.json').read_text(encoding='utf-8'))
HERDS = {'chdda1': 6, 'chcda1': 4, 'ccada1': 2}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def path(root, name):
    p = root / name
    require(root in p.resolve().parents and not p.is_symlink(),
            'Unexpected path or symlink: ' + str(p))
    return p


def leveldesign(parent):
    parent = Path(parent).expanduser().resolve()
    for folder in (parent, parent / 'leveldesign'):
        if (folder / MAP).is_file():
            return folder.resolve()
    raise ValueError('Expected Quick Start root or leveldesign with ' + MAP)


def read(root, name):
    return path(root, name).read_bytes().decode('utf-8-sig')


def sheet(key):
    require(re.fullmatch('astra_aegus_[a-z]+', key), 'Invalid sheet name')
    return NPC + 'newbieland/' + key + '.creature'


NEW = (NLAND + URBAN, NLAND + FAUNA) + tuple(map(sheet, STYLES))
TARGETS = EDIT + NEW


def verify_ids(filename, requested):
    """Read NeL's little-endian map<uint32,string> without modifying it."""
    wanted = {name.encode('ascii') for name in requested}
    found = {}
    with filename.open('rb') as f:
        def take(size):
            buf = f.read(size)
            require(len(buf) == size, 'Truncated ' + str(filename))
            return buf

        count, = struct.unpack('<I', take(4))
        require(count <= filename.stat().st_size // 8, 'Invalid sheet count')
        for _ in range(count):
            index, length = struct.unpack('<II', take(8))
            require(length <= 4096, 'Invalid sheet name size')
            key = take(length).lower()
            if key in wanted:
                require(index and key not in found and index not in found.values(), 'Duplicate sheet ID')
                found[key] = index
        require(not f.read(1), 'Unexpected bytes after sheet IDs')
    missing = sorted(s.decode('ascii') for s in wanted - found.keys())
    require(not missing, 'Missing in ' + str(filename) + ': ' + ', '.join(missing))


def one(nodes):
    require(len(nodes) == 1, 'Expected one XML node, got %d' % len(nodes))
    return nodes[0]


def values(node, key):
    return [s.text or '' for p in node.findall('PROPERTY') if p.findtext('NAME') == key
            for s in p.findall('STRING')]


def val(node, key):
    return next(iter(values(node, key)), '')


def by(node, kind, name=None):
    return [x for x in node.iter('CHILD') if val(x, 'class') == kind
            and (name is None or val(x, 'name') == name)]


def polygon(node):
    return [(float(p.get('X')), float(p.get('Y'))) for p in node.findall('PT')]


def inside(point, poly):
    x, y = point
    edges = zip(poly, poly[1:] + poly[:1])
    return sum((a[1] > y) != (b[1] > y) and
               x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]
               for a, b in edges) % 2 == 1


def distance(p, poly):
    def segment(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if not (dx or dy):
            return math.dist(p, a)
        u = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
        t = max(0, min(1, u))
        return math.dist(p, (a[0] + t * dx, a[1] + t * dy))
    return min(segment(a, b) for a, b in zip(poly, poly[1:] + poly[:1]))


def fix_starts(src):
    # Editing only the known legacy values preserves formatting, geometry and aliases.
    village = one(by(ET.fromstring(src), 'start_village', 'aegus'))
    starts = by(village, 'start_point')
    require(len(starts) == 5, 'Expected five Aegus starts')
    offset = src.index('<STRING>aegus</STRING>')
    for i, point in enumerate(starts, 1):
        old = val(point, 'welcomer')
        k = old.rsplit('_', 1)[-1]
        mission = 'FYROS_NEWB_WELCOME_AEGUS_' + k
        require(val(point, 'name') == 'start_point_%d' % i and
                old == 'welcomer_aegus_' + k and (k == str(i) or (i == 4 and k == '3')) and
                val(point, 'spawn_zone') == 'start_newb_' + old and val(point, 'mission') == mission,
                'Custom start or mission at Aegus #%d. Review before installing.' % i)
        tag = '<STRING>' + mission + '</STRING>'
        start = src.index(tag, offset)
        end = src.index('</CHILD>', start)
        part = src[start:end]
        require('<STRING>start_point_%d</STRING>' % i in part and part.count(old + '<') == 2,
                'Unexpected Aegus XML layout')
        part = part.replace(tag, '<STRING></STRING>').replace(old + '<', 'welcomer_aegus_%d<' % i)
        src = src[:start] + part + src[end:]
        offset = start + len(part)
    return src


def register(src, name, nl):
    for filename in (URBAN, FAUNA):
        require(filename not in src.lower(), name + ' already references ' + filename)
    if name == MAP:
        anchor = '"FILE ring_entry_fyros_newbie.primitive",'
        require(src.count(anchor) == 1, 'Expected one active Ring map entry')
        before, after = src.split(anchor)
        require(re.search(r'"CONTINENT fyros_newbie"(?:(?!"CONTINENT ).)*'
                          r'"MAP fyros_newbieland"(?:(?!"MAP).)*$', before, re.S)
                and not before.split('\n')[-1].strip(), 'Unexpected Fyros map layout')
        indent = before.split('\n')[-1]
        return before + anchor + ''.join(nl + indent + '"FILE ' + f + '",'
                                         for f in (URBAN, FAUNA)) + after
    # Aliases must not drift between installs or between client and shard.
    match = re.search(r'Last used file alias:\s*(\d+)', src)
    taken = re.findall(r'"\s*,\s*"(\d+)"', src)
    require(match and int(match[1]) <= 822 and taken and max(map(int, taken)) <= 822,
            'Aliases 823/824 not safe on this revision')
    require(src.count('};') == 1 and src.rstrip().endswith('};'), 'Unexpected index layout')
    src = src[:match.start(1)] + '824' + src[match.end(1):]
    entries = ''.join('\t"%s", "%s",%s' % (f, i, nl) for i, f in enumerate((URBAN, FAUNA), 823))
    return src.replace('};', entries + '};')


def translate(src, name, nl):
    require('astra_aegus_' not in src.lower(), 'Existing Aegus phrases in ' + name)
    lines = ['', '// Astra Aegus', '']
    for key, pair in TEXT.items():
        phrase = pair[0 if name.endswith('_ru.txt') else 1]
        require(re.fullmatch('ASTRA_AEGUS_[A-Z_]+', key) and phrase and
                not re.search(r'[\[\]{}\r\n]', phrase), 'Invalid phrase ' + key)
        if key.endswith('_DESC'):
            args = 'entity giver'
        else:
            args = 'player p, bot b' if '_GREET_' in key else 'bot giver'
        lines.extend([key + ' (' + args + ')', '{', '\t' + key.lower() + '\t[' + phrase + ']', '}', ''])
    return src + nl + nl.join(lines)


def edit(raw, name):
    src = raw.decode('utf-8')  # Keep the original BOM and line breaks.
    nl = '\r\n' if '\r\n' in src else '\n'
    if name in (MAP, IDX):
        out = register(src, name, nl)
    elif name == REG:
        out = fix_starts(src)
    else:
        out = translate(src, name, nl)
    return out.encode('utf-8')


def generate(root):
    # Inherit the local narrator's NPC settings, with an existing Fyros appearance.
    template = ET.fromstring(read(root, BASE))
    parent = one(template.findall('PARENT'))
    require(parent.get('Filename') == '_trha2old.creature', 'Unexpected narrator parent')
    files = {NLAND + name: (DATA / name).read_bytes().replace(b'\r\n', b'\n')
             for name in (URBAN, FAUNA)}
    for key, style in STYLES.items():
        require(re.fullmatch('fy[fh][ac][1-3](old)?', style), 'Unexpected Fyros style')
        filename = '_' + style + '.creature'
        model = ET.fromstring(read(root, NPC + '_parent_3dset/' + filename))
        body = one(model.findall('PARENT')).get('Filename')
        require(body in ('_fyros_male.creature', '_fyros_female.creature'), 'Unknown body ' + style)
        require(path(root, NPC + '_parent/' + body).is_file(), 'Missing ' + body)
        parent.set('Filename', filename)
        files[sheet(key)] = ET.tostring(template, encoding='utf-8', xml_declaration=True) + b'\n'
    return files


def validate(root, files):
    """Check links in cooked mission, editor tree, placements and local data sheets."""
    region = ET.fromstring(files[REG])
    town = polygon(one(by(region, 'place', 'place_aegus')))
    island = polygon(one(by(region, 'region', 'fyros_nland')))
    ring = one(by(ET.fromstring(read(root, RING)), 'npc_group', 'ring_entry_aegus'))
    entrances = [one(polygon(one(by(ring, 'npc_bot'))))]
    village = one(by(region, 'start_village', 'aegus'))
    for i, point in enumerate(by(village, 'start_point'), 1):
        wanted = 'welcomer_aegus_%d' % i
        require(not val(point, 'mission') and val(point, 'welcomer') == wanted and
                val(point, 'spawn_zone') == 'start_newb_' + wanted, 'Invalid start ' + wanted)
        zone = one(by(region, 'teleport_spawn_zone', val(point, 'spawn_zone')))
        entrances.append(polygon(zone)[0])
    entrances.append(polygon(one(by(region, 'teleport_spawn_zone', 'spawn_newbie_place_aegus')))[0])
    urban, fauna = [ET.fromstring(files[NLAND + f]) for f in (URBAN, FAUNA)]
    for doc in (urban, fauna):
        ids = [int(a.get('VALUE')) for a in doc.findall('.//ALIAS[@VALUE]')]
        last = int(doc.find('ROOT_PRIMITIVE/ALIAS').get('LAST_GENERATED'))
        require(len(ids) == len(set(ids)) and min(ids) > 0 and max(ids) <= last, 'Invalid XML aliases')
    names = read(root, NAMES)
    bots = by(urban, 'npc_bot')
    keys = [val(b, 'sheet_client') for b in bots]
    require(len(bots) == 8 and set(keys) == set(STYLES), 'Invalid NPC sheets')
    stock = {}
    existing = [code + '.creature' for code in HERDS]
    phrases = {QUEST + '_TITLE', QUEST + '_DESC'}
    positions = []
    for bot, key in zip(bots, keys):
        name = val(bot, 'name').split('$')[0]
        require('\t' + name + '\t' in names, 'Missing bot name ' + name)
        pt = one(polygon(bot))
        require(inside(pt, town) and min(math.dist(pt, p) for p in entrances + positions) > 7,
                'Check placement ' + name)
        positions.append(pt)
        chat = values(bot, 'chat_parameters')
        menu = one([s for s in chat if s.startswith('menu: MENU_WHOAMI ')])
        phrases.add(menu.split()[-1])
        shops = [s for s in chat if s.startswith('shop : ')]
        if shops:
            shop = one(shops)
            items = [s.split() for s in chat if s.startswith('item : ')]
            stock[shop] = len(items)
            for item in items:
                require(len(item) == 4 and item[3] == '10', 'Use server pricing for Q10 items')
                folder = 'raw_material/desert/' if item[2].startswith('m') else 'armor/fyros/light_armor/'
                filename = 'game_element/sitem/' + folder + item[2]
                require(path(root, filename).is_file(), 'Missing ' + filename)
                existing.append(item[2])
    require(sorted(stock.values()) == [3, 5], 'Expected two shops')
    verify_ids(path(root, IDS), existing)
    require(phrases == set(TEXT), 'Missing or unused dialogue')
    giver = one([b for b in bots if val(b, 'name').split('$')[0] == 'welcomer_aegus_1'])
    mission = one(by(urban, 'mission'))
    tree = one(by(urban, 'mission_tree', QUEST))
    require(mission in by(giver, 'mission', QUEST), 'Invalid quest giver')
    objective = one(by(tree, 'kill'))
    script = values(mission, 'script')
    require(val(objective, 'fauna/quantity') == 'chdda1 3' and val(objective, 'place') == 'fyros_nland'
            and val(one(by(tree, 'recv_money')), 'amount') == '3000'
            and script[-2:] == ['kill_fauna : chdda1 3 : fyros_nland', 'recv_money : 3000']
            and 'mission_title : ' + QUEST + '_TITLE' in script
            and 'mission_desc : ' + QUEST + '_DESC' in script and 'solo' in script
            and 'replayable' not in script, 'Mission script/editor mismatch')
    groups = by(fauna, 'group_fauna')
    require(len(groups) == 3, 'Expected three wildlife groups')
    for code, count in HERDS.items():
        group = one(by(fauna, 'group_fauna', 'aegus_' + code))
        animal = one(by(group, 'people'))
        require(val(animal, 'creature_code') == code and val(animal, 'count') == str(count),
                'Unexpected population ' + code)
        require(path(root, 'game_elem/creature/fauna/desert/' + code + '.creature').is_file(),
                'Missing fauna sheet ' + code)
        for action in ('spawn', 'food', 'rest'):
            zone = one(by(group, action))
            pt = one(polygon(zone))
            radius = float(val(zone, 'radius'))
            require(inside(pt, island) and not inside(pt, town) and
                    0 < radius < min(distance(pt, island), distance(pt, town)),
                    'Check zone ' + action + ' for ' + code)


def plan(root, originals):
    files = generate(root)
    files.update({name: edit(originals[name], name) for name in EDIT})
    validate(root, files)
    return files


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def current(root, name):
    p = path(root, name)
    return p.read_bytes() if p.exists() else None


def prepare(root):
    for name in NEW:
        require(not path(root, name).exists(), 'Refusing to overwrite ' + name)
    # NeL resolves a sheet/primitive by its basename, including in other directories.
    for folder, suffix in (('primitives', '.primitive'), ('game_elem/creature', '.creature')):
        reserved = {Path(p).name for p in NEW if p.endswith(suffix)}
        for p in (root / folder).rglob('*' + suffix):
            require(p.name.lower() not in reserved, 'Conflicting file ' + str(p))
    before = {name: path(root, name).read_bytes() for name in EDIT}
    return before, plan(root, before)


def replace(p, data):
    if data is None:
        p.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
        except BaseException:
            f.close()
            temp.unlink()
            raise
    try:
        if p.exists():
            temp.chmod(p.stat().st_mode & 0o777)
        else:
            temp.chmod(0o644)
        os.replace(temp, p)
    finally:
        temp.unlink(missing_ok=True)


def save_backup(root, before, after):
    folder = path(root, BACKUP)
    folder.mkdir()
    manifest = {}
    for i, name in enumerate(TARGETS):
        if name in EDIT:
            (folder / ('%02d.bak' % i)).write_bytes(before[name])
        manifest[name] = [digest(before.get(name)), digest(after[name])]
    replace(folder / 'manifest.json', json.dumps(manifest, indent=2).encode())


def load_backup(root, rollback=False):
    folder = path(root, BACKUP)
    manifest = json.loads(read(folder, 'manifest.json'))
    require(isinstance(manifest, dict) and set(manifest) == set(TARGETS), 'Invalid backup file list')
    originals = {}
    for i, name in enumerate(TARGETS):
        if name in EDIT:
            originals[name] = path(folder, '%02d.bak' % i).read_bytes()
        record = manifest[name]
        require(isinstance(record, list) and len(record) == 2 and
                record[0] == digest(originals.get(name)) and isinstance(record[1], str),
                'Invalid backup for ' + name)
        actual = digest(current(root, name))
        require(actual == record[1] or (rollback and actual == record[0]),
                'Changed or incomplete: ' + name + '. Preserve local edits before rollback.')
    return originals, manifest


def rollback(root):
    originals, manifest = load_backup(root, rollback=True)
    for name in TARGETS:
        p = path(root, name)
        actual = digest(current(root, name))
        if actual == manifest[name][0]:
            continue  # Also handles an interrupted installation or rollback.
        require(actual == manifest[name][1], 'Conflict during rollback: ' + name)
        replace(p, originals.get(name))
    for name in TARGETS:
        require(current(root, name) == originals.get(name), 'Rollback failed: ' + name)
    folder = path(root, BACKUP)
    for i in range(len(EDIT)):
        (folder / ('%02d.bak' % i)).unlink()
    (folder / 'manifest.json').unlink()
    folder.rmdir()


def verify(root):
    originals, manifest = load_backup(root)
    for name, data in plan(root, originals).items():
        require(digest(data) == manifest[name][1], 'Installed version differs: ' + name)


def run(root, command, ids=None):
    installed = path(root, BACKUP).exists()
    if command == 'rollback':
        require(installed, 'No Aegus backup in ' + str(root))
        rollback(root)
        return 'Restored original sources. Rebuild leveldesign before restarting.'
    if installed:
        verify(root)
        if command == 'verify-ids':
            verify_ids(ids if ids is not None else path(root, IDS),
                       [key + '.creature' for key in STYLES])
            return 'All eight new NPCs are registered in the selected sheet_id.bin.'
        return 'Installed sources verified. No changes made.'
    require(command in ('check', 'install'), 'Aegus is not installed here.')
    before, after = prepare(root)
    if command == 'check':
        return 'Compatible. No changes made.'
    save_backup(root, before, after)
    try:
        for name in TARGETS:
            require(current(root, name) == before.get(name), 'Concurrent edit: ' + name)
            replace(path(root, name), after[name])
        verify(root)
    except BaseException:
        rollback(root)
        raise
    return 'Installed and verified 17 sources. Run leveldesign_dev.bat before restarting.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('check', 'install', 'verify', 'verify-ids', 'rollback'))
    parser.add_argument('root', nargs='?', default=os.environ.get('RC_ROOT', '.'),
                        help='Quick Start root or leveldesign folder (default: RC_ROOT or cwd)')
    parser.add_argument('--ids', type=Path, help='optional built sheet_id.bin for verify-ids')
    args = parser.parse_args()
    if args.ids and args.command != 'verify-ids':
        parser.error('--ids requires verify-ids')
    try:
        root = leveldesign(args.root)
        print('Target:', root)
        print('OK:', run(root, args.command, args.ids))
        if args.command != 'rollback':
            print('Static checks: 8 NPCs, 2 shops, 12 animals, 1 hunt. No live server test.')
    except (ValueError, OSError, ET.ParseError) as exc:
        sys.exit('Aegus: ' + str(exc))


if __name__ == '__main__':
    main()
