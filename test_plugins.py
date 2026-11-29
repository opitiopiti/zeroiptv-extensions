"""ZeroIPTV SDK 3: provider-independent, offline repository tests.
Run after python build.py: python -m unittest -v test_plugins
No provider is imported or executed. No HTTP requests are made.
"""
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import build

ROOT = Path(__file__).resolve().parent


def sources(root):
    return sorted(p for p in (root / 'plugins').glob('*.py')
                  if not p.name.startswith('_'))


def expected_rows(root):
    rows = {}
    for path in sources(root):
        cfg, sections = build.inspect_source(path)
        if not cfg['ENABLED']:
            continue
        ident, version = cfg['ID'], cfg['VERSION']
        rows[ident] = ([ident, str(version), cfg['NAME'], cfg['TYPE'],
                        cfg['BASE_URL'], ','.join(cfg['PREVIOUS_HOSTS']),
                        ','.join(sections), f'packages/{ident}-{version}.zip'], path)
    return rows


def read_repo(root):
    lines = (root / 'repo.tsv').read_text(encoding='utf-8').splitlines()
    if not lines or lines[0] != 'ZEROIPTV-PYTHON-3':
        raise ValueError('repo.tsv: SDK 3 basligi gecersiz')
    rows = {}
    for line in lines[1:]:
        fields = line.split('\t')
        if len(fields) != 9 or fields[0] in rows:
            raise ValueError(f'repo.tsv: gecersiz veya tekrarlanan satir: {line}')
        rows[fields[0]] = fields
    return rows


class RepositoryTests(unittest.TestCase):
    def test_sources(self):
        self.assertTrue((ROOT / 'plugins').is_dir(), 'plugins klasoru eksik')
        for path in sources(ROOT):
            with self.subTest(plugin=path.name):
                # compile checks syntax without executing provider code.
                compile(path.read_bytes(), str(path), 'exec')
                build.inspect_source(path)
        for path in sorted((ROOT / 'common').glob('*.py')):
            with self.subTest(helper=path.name):
                compile(path.read_bytes(), str(path), 'exec')

    def test_repo_matches_enabled_plugins(self):
        expected = expected_rows(ROOT)
        actual = read_repo(ROOT)
        self.assertEqual(set(actual), set(expected))
        self.assertEqual(list(actual), sorted(expected))
        self.assertLessEqual(len(actual), 100)
        for ident, (fields, _) in expected.items():
            with self.subTest(plugin=ident):
                self.assertEqual(actual[ident][:8], fields)

    def test_zip_hash_and_contents(self):
        actual = read_repo(ROOT)
        expected = expected_rows(ROOT)
        self.assertEqual(set(actual), set(expected))
        helpers = sorted((ROOT / 'common').glob('*.py'))
        for ident, (fields, source) in expected.items():
            with self.subTest(plugin=ident):
                row = actual[ident]
                self.assertEqual(row[:8], fields)
                archive = ROOT / fields[7]
                self.assertTrue(archive.is_file(), str(archive))
                self.assertLessEqual(archive.stat().st_size, 2_000_000)
                self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), row[8])
                package = f'zeroext_{ident}_v{fields[1]}'
                wanted = {f'{package}/__init__.py': source.read_bytes()}
                wanted.update({f'{package}/common/{p.name}': p.read_bytes() for p in helpers})
                with zipfile.ZipFile(archive) as z:
                    self.assertEqual(sorted(z.namelist()), sorted(wanted))
                    self.assertIsNone(z.testzip())
                    for name, data in wanted.items():
                        self.assertEqual(z.read(name), data, name)

    def test_reproducible_build(self):
        # Rebuild in a temporary directory, never modify the real repo.
        expected = expected_rows(ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ('plugins', 'common'):
                (root / folder).mkdir()
                for path in sorted((ROOT / folder).glob('*.py')):
                    (root / folder / path.name).write_bytes(path.read_bytes())
            with patch.object(build, 'ROOT', root):
                build.build()
            self.assertEqual((root / 'repo.tsv').read_bytes(), (ROOT / 'repo.tsv').read_bytes())
            for ident, (fields, _) in expected.items():
                with self.subTest(plugin=ident):
                    self.assertEqual((root / fields[7]).read_bytes(), (ROOT / fields[7]).read_bytes())


class SDKContractTests(unittest.TestCase):
    """Synthetic fixtures only; never tied to actual plugin names or versions."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'plugins').mkdir()
        self.path = self.root / 'plugins' / 'sample.py'
        self.metadata = ('ID="sample"\nNAME="Sample"\nVERSION=1\n'
                         'TYPE="mixed"\nBASE_URL="https://example.com"\n'
                         'PREVIOUS_HOSTS=()\nENABLED=True\n')
        self.required = ''.join(f'def {fn}(ctx, arg): return {{}}\n' for fn in build.REQUIRED)

    def write(self, body='', metadata=None):
        self.path.write_text((self.metadata if metadata is None else metadata) + self.required + body, encoding='utf-8')

    def test_each_section_is_discovered(self):
        for section, fn in build.SECTION_FUNCTIONS.items():
            with self.subTest(section=section):
                self.write(f'def {fn}(ctx, page=1): return {{}}\n')
                self.assertEqual(build.inspect_source(self.path)[1], [section])

    def test_multiple_sections_and_unrelated_functions(self):
        body = ''.join(f'def {fn}(ctx, page=1): return {{}}\n' for fn in build.SECTION_FUNCTIONS.values())
        self.write(body + 'def helper(ctx, arg): return {}\n')
        self.assertEqual(build.inspect_source(self.path)[1], list(build.SECTION_FUNCTIONS))

    def test_no_section_rejected(self):
        self.write()
        with self.assertRaises(ValueError):
            build.inspect_source(self.path)

    def test_missing_required_function_rejected(self):
        for missing in build.REQUIRED:
            with self.subTest(function=missing):
                body = ''.join(f'def {fn}(ctx, arg): return {{}}\n' for fn in build.REQUIRED if fn != missing)
                self.path.write_text(self.metadata + body + 'def get_animes(ctx, page=1): return {}\n', encoding='utf-8')
                with self.assertRaises(ValueError):
                    build.inspect_source(self.path)

    def test_invalid_metadata_rejected(self):
        for old, new in [('VERSION=1', 'VERSION=0'), ('ID="sample"', 'ID="wrong"'),
                         ('TYPE="mixed"', 'TYPE="unknown"'), ('https://example.com', 'http://example.com')]:
            with self.subTest(value=new):
                self.write('def get_animes(ctx, page=1): return {}\n', self.metadata.replace(old, new))
                with self.assertRaises(ValueError):
                    build.inspect_source(self.path)

    def test_invalid_function_signature_rejected(self):
        for body in ('def get_animes(ctx): return {}\n', 'async def get_animes(ctx, page=1): return {}\n'):
            with self.subTest(body=body):
                self.write(body)
                with self.assertRaises(ValueError):
                    build.inspect_source(self.path)

    def test_disabled_plugin_and_empty_repo(self):
        self.write(metadata=self.metadata.replace('ENABLED=True', 'ENABLED=False'))
        with patch.object(build, 'ROOT', self.root):
            build.build()
            self.assertEqual(read_repo(self.root), {})
            self.path.unlink()
            build.build()
            self.assertEqual(read_repo(self.root), {})

    def test_build_does_not_execute_plugin(self):
        self.write('def get_animes(ctx, page=1): return {}\nraise RuntimeError("must not execute")\n')
        with patch.object(build, 'ROOT', self.root):
            build.build()
        self.assertIn('sample', read_repo(self.root))


if __name__ == '__main__':
    unittest.main()
