# SPDX-License-Identifier: Apache-2.0

"""Tests for loading TOML files."""

from __future__ import annotations
from pathlib import Path
from unittest import mock
import json
import os
import sys
import tempfile
import textwrap
import unittest

from mesonbuild.cargo import toml
from mesonbuild.cargo.toml import TomlImplementationMissing, load_toml
from mesonbuild.mesonlib import MesonException

MANIFEST = textwrap.dedent('''\
    [package]
    name = "foo"
    version = "0.1.0"
    description = "日本語"
    autobins = false

    [dependencies]
    bar = { version = "1", features = ["a", "b"] }

    [target.'cfg(unix)'.dependencies]
    baz = "2"

    [[bin]]
    name = "x"

    [profile.release]
    opt-level = 3
    ''')

EXPECTED = {
    'package': {'name': 'foo', 'version': '0.1.0', 'description': '日本語', 'autobins': False},
    'dependencies': {'bar': {'version': '1', 'features': ['a', 'b']}},
    'target': {'cfg(unix)': {'dependencies': {'baz': '2'}}},
    'bin': [{'name': 'x'}],
    'profile': {'release': {'opt-level': 3}},
}


class TomlTestBase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, content: str) -> str:
        path = self.dir / 'Cargo.toml'
        path.write_text(content, encoding='utf-8')
        return str(path)

    def patch(self, name: str, value: object) -> None:
        patcher = mock.patch.object(toml, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check_file_errors(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_toml(str(self.dir / 'missing.toml'))
        filename = self.write(MANIFEST)
        with mock.patch('builtins.open', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                load_toml(filename)


@unittest.skipIf(toml.tomllib is None, 'Needs tomllib or tomli')
class TomlLibraryTest(TomlTestBase):

    def test_load(self) -> None:
        self.assertEqual(load_toml(self.write(MANIFEST)), EXPECTED)

    def test_empty(self) -> None:
        self.assertEqual(load_toml(self.write('')), {})

    def test_malformed(self) -> None:
        with self.assertRaises(toml.tomllib.TOMLDecodeError):
            load_toml(self.write('[package\nname = "foo"'))

    def test_not_utf8(self) -> None:
        path = self.dir / 'Cargo.toml'
        path.write_bytes('name = "é"'.encode('latin-1'))
        with self.assertRaises(UnicodeDecodeError):
            load_toml(str(path))

    def test_file_errors(self) -> None:
        self.check_file_errors()


@unittest.skipIf(os.name == 'nt', 'Uses a script as executable')
class TomlFallbackTest(TomlTestBase):

    """Without a library the external toml2json program is used."""

    def setUp(self) -> None:
        super().setUp()
        self.patch('tomllib', None)

    def fake_toml2json(self, body: str) -> None:
        path = self.dir / 'toml2json'
        path.write_text(f'#!{sys.executable}\nimport sys\n{body}\n', encoding='utf-8')
        path.chmod(0o755)
        self.patch('toml2json', str(path))

    def test_load(self) -> None:
        filename = self.write(MANIFEST)
        out = json.dumps(EXPECTED)
        self.fake_toml2json(f'assert sys.argv[1:] == [{filename!r}]\nprint({out!r})')
        self.assertEqual(load_toml(filename), EXPECTED)

    def test_malformed(self) -> None:
        self.fake_toml2json('sys.exit("bad syntax at line 1")')
        filename = self.write('[package')
        with self.assertRaises(MesonException) as cm:
            load_toml(filename)
        self.assertNotIsInstance(cm.exception, TomlImplementationMissing)
        self.assertIn(filename, str(cm.exception))
        self.assertIn('bad syntax at line 1', str(cm.exception))

    def test_file_errors(self) -> None:
        self.fake_toml2json('sys.exit(1)')
        self.check_file_errors()

    def test_no_implementation(self) -> None:
        self.patch('toml2json', None)
        with self.assertRaises(TomlImplementationMissing):
            load_toml(self.write(MANIFEST))
