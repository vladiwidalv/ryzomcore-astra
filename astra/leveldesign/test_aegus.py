"""Integration tests against an unmodified Ryzom Core leveldesign. Only temp copies are edited."""
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import aegus as ag


def fixture():
    # Copy only the pilot's dependencies, even on a full Quick Start checkout.
    yield from ag.EDIT
    yield from (ag.IDS, ag.BASE, ag.NAMES, ag.RING)
    yield from (ag.NPC + '_parent_3dset/_' + k + '.creature' for k in set(ag.STYLES.values()))
    yield from (ag.NPC + '_parent/_fyros_' + s + '.creature' for s in ('male', 'female'))
    yield from ('game_elem/creature/fauna/desert/' + k + '.creature' for k in ag.HERDS)
    yield from ('game_element/sitem/armor/fyros/light_armor/icfal' + k + '.sitem' for k in 'bgspv')
    yield from ('game_element/sitem/raw_material/desert/m' + k + 'dxadd01.sitem'
                for k in ('0001', '0006', '0014'))


def snapshot(folder):
    return {f.relative_to(folder): ag.digest(f.read_bytes()) for f in folder.rglob('*') if f.is_file()}


class Aegus(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / 'test copy' / 'leveldesign'
        for name in fixture():
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, file)
        self.assertEqual(ag.leveldesign(self.root.parent), self.root)
        self.assertEqual(ag.leveldesign(self.root), self.root)

    def test_roundtrip(self):
        root = self.root
        before = snapshot(root)
        ag.run(root, 'check')
        self.assertEqual(before, snapshot(root))
        ag.run(root, 'install')
        after = snapshot(root)
        ag.run(root, 'install')
        ag.run(root, 'verify')
        self.assertEqual(after, snapshot(root))
        self.assertEqual(before[Path(ag.RING)], after[Path(ag.RING)])
        self.assertEqual(before[Path(ag.IDS)], after[Path(ag.IDS)])
        idx = ag.read(root, ag.IDX)
        maps = ag.read(root, ag.MAP)
        for i, name in enumerate((ag.URBAN, ag.FAUNA), 823):
            self.assertEqual(idx.count('"%s", "%s",' % (name, i)), 1)
            self.assertEqual(maps.count('"FILE ' + name + '"'), 1)
        self.assertEqual(maps.count('"FILE ring_entry_fyros_newbie.primitive"'), 1)
        region = ET.parse(root / ag.REG).getroot()
        starts = ag.by(ag.one(ag.by(region, 'start_village', 'aegus')), 'start_point')
        self.assertEqual([ag.val(p, 'welcomer') for p in starts],
                         ['welcomer_aegus_%d' % i for i in range(1, 6)])
        for k, style in ag.STYLES.items():
            parent = ET.parse(root / ag.sheet(k)).find('PARENT')
            self.assertEqual(parent.get('Filename'), '_' + style + '.creature')
        for path in ag.PHRASES:
            src = ag.read(root, path)
            self.assertEqual(len(re.findall(r'^ASTRA_AEGUS_\w+ \(', src, re.M)), 10)
            self.assertIn('ASTRA_AEGUS_YUBO_TITLE (bot giver)', src)
            self.assertIn('ASTRA_AEGUS_YUBO_DESC (entity giver)', src)
            for pair in ag.TEXT.values():
                self.assertIn('[' + pair[0 if '_ru.' in path else 1] + ']', src)
        ag.run(root, 'rollback')
        self.assertEqual(before, snapshot(root))
        self.assertFalse((root / ag.BACKUP).exists())

    def test_windows_line_endings(self):
        for name in ag.EDIT:
            p = self.root / name
            src = p.read_bytes().decode('utf-8-sig').replace('\r\n', '\n')
            p.write_bytes(src.replace('\n', '\r\n').encode('utf-8-sig'))
        before = snapshot(self.root)
        ag.run(self.root, 'install')
        for name in ag.EDIT:
            raw = (self.root / name).read_bytes()
            self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))
            self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
        ag.run(self.root, 'rollback')
        self.assertEqual(before, snapshot(self.root))

    def test_conflicts_leave_sources_intact(self):
        for name, old, new in [
                (ag.IDX, b'};', b'"mod.primitive", "823",\n};'),
                (ag.MAP, b'MAP fyros_newbieland', b'MAP mod'),
                (ag.REG, b'FYROS_NEWB_WELCOME_AEGUS_1', b'MY_CUSTOM_INTRO'),
                (ag.PHRASES[0], b'#include', b'ASTRA_AEGUS_MY_DIALOGUE'),
                (ag.IDS, b'chdda1.creature', b'chddaX.creature')]:
            with self.subTest(name=name):
                f = self.root / name
                raw = f.read_bytes()
                self.assertIn(old, raw)
                f.write_bytes(raw.replace(old, new))
                before = snapshot(self.root)
                with self.assertRaises(ValueError):
                    ag.run(self.root, 'install')
                self.assertEqual(before, snapshot(self.root))
                f.write_bytes(raw)
        (self.root / 'primitives' / ag.URBAN).write_bytes(b'user version')
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            ag.run(self.root, 'install')

    def test_user_edits_and_broken_backup(self):
        ag.run(self.root, 'install')
        for name in (ag.NEW[0], ag.REG, ag.BACKUP + '/00.bak'):
            src = self.root / name
            raw = src.read_bytes()
            src.write_bytes(raw + b'\n')
            before = snapshot(self.root)
            for command in ('install', 'verify', 'rollback'):
                with self.assertRaises(ValueError):
                    ag.run(self.root, command)
            self.assertEqual(before, snapshot(self.root))
            src.write_bytes(raw)
        ag.run(self.root, 'rollback')

    def test_io_failure_after_partial_install(self):
        before = snapshot(self.root)
        original = ag.replace

        def fail(p, data):
            if p.name == ag.FAUNA:
                raise OSError('simulated I/O failure')
            original(p, data)

        with patch.object(ag, 'replace', fail):
            with self.assertRaisesRegex(OSError, 'simulated'):
                ag.run(self.root, 'install')
        self.assertEqual(before, snapshot(self.root))

    def test_interrupted_install_can_be_rolled_back(self):
        root = self.root
        snapshot0 = snapshot(root)
        before, after = ag.prepare(root)
        ag.save_backup(root, before, after)
        for name in ag.TARGETS[:9]:
            ag.replace(root / name, after[name])
        with self.assertRaises(ValueError):
            ag.run(root, 'verify')
        ag.run(root, 'rollback')
        self.assertEqual(snapshot0, snapshot(root))

    def test_missing_and_registered_sheet_ids(self):
        ag.run(self.root, 'install')
        # Synthetic indexes test the reader only. This does not run make_sheet_id. The copied
        # sheet_id.bin may already list the NPCs when leveldesign was built once with them.
        ids = self.root.parent / 'mock.bin'
        other = b'other.creature'
        ids.write_bytes(struct.pack('<III', 1, 1, len(other)) + other)
        with self.assertRaisesRegex(ValueError, 'Missing in'):
            ag.run(self.root, 'verify-ids', ids)
        with ids.open('wb') as f:
            f.write(struct.pack('<I', len(ag.STYLES)))
            for n, key in enumerate(ag.STYLES, 1):
                name = (key + '.creature').encode()
                f.write(struct.pack('<II', n, len(name)) + name)
        ag.run(self.root, 'verify-ids', ids)
        ids.write_bytes(ids.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, 'Truncated'):
            ag.run(self.root, 'verify-ids', ids)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python test_aegus.py /path/to/clean/leveldesign')
    SOURCE = ag.leveldesign(sys.argv.pop())
    unittest.main(verbosity=2)
