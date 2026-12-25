# SPDX-License-Identifier: Apache-2.0

"""Tests for the Rust cfg() expression parser and evaluator."""

from __future__ import annotations
import unittest

from mesonbuild.cargo import cfg
from mesonbuild.cargo.cfg import TokenType
from mesonbuild.mesonlib import MesonBugException


UNIX = cfg.Identifier('unix')
WINDOWS = cfg.Identifier('windows')
X86_64 = cfg.Equal(cfg.Identifier('target_arch'), cfg.String('x86_64'))


class CargoCfgParseTest(unittest.TestCase):

    def test_parse_tokens(self) -> None:
        tokens = [
            (TokenType.NOT, None),
            (TokenType.LPAREN, None),
            (TokenType.IDENTIFIER, 'unix'),
            (TokenType.RPAREN, None),
        ]
        self.assertEqual(cfg.parse(iter(tokens)), cfg.Not(UNIX))

    def test_parse(self) -> None:
        cases = [
            ('unix', UNIX),
            ('target_arch = "x86_64"', X86_64),
            ('target_env=""', cfg.Equal(cfg.Identifier('target_env'), cfg.String(''))),
            # Separators and keywords inside of a string are part of it
            ('feature = "a b=(c),d"', cfg.Equal(cfg.Identifier('feature'), cfg.String('a b=(c),d'))),
            ('any(feature = "any", unix)',
             cfg.Any([cfg.Equal(cfg.Identifier('feature'), cfg.String('any')), UNIX])),
            ('cfg(unix)', UNIX),
            ('not(windows)', cfg.Not(WINDOWS)),
            ('all(unix)', cfg.All([UNIX])),
            ('any(windows, unix)', cfg.Any([WINDOWS, UNIX])),
            ('all(unix, target_arch = "x86_64")', cfg.All([UNIX, X86_64])),
            ('cfg(all(any(unix, windows), not(all(windows, target_arch = "x86_64"))))',
             cfg.All([cfg.Any([UNIX, WINDOWS]), cfg.Not(cfg.All([WINDOWS, X86_64]))])),
            # Empty lists, also followed by something else
            ('any()', cfg.Any([])),
            ('cfg(all())', cfg.All([])),
            ('any(any(), unix)', cfg.Any([cfg.Any([]), UNIX])),
            ('all(not(any()), unix)', cfg.All([cfg.Not(cfg.Any([])), UNIX])),
            # Rust allows a trailing comma
            ('any(unix, windows,)', cfg.Any([UNIX, WINDOWS])),
        ]
        for raw, expected in cases:
            with self.subTest(raw):
                self.assertEqual(cfg.parse(cfg.lexer(raw)), expected)

    def test_malformed(self) -> None:
        cases = [
            ('', StopIteration),
            ('all(unix', StopIteration),
            ('not(', StopIteration),
            ('target_arch =', StopIteration),
            ('not unix', AssertionError),
            ('all unix', AssertionError),
            ('any(unix windows)', AssertionError),
            ('not(unix, windows)', AssertionError),
            ('target_arch = x86_64', AssertionError),
            ('unix windows', AssertionError),
            ('cfg(unix))', AssertionError),
            ('"unix"', MesonBugException),
            ('= "unix"', MesonBugException),
            ('unix "', MesonBugException),
            ('target_arch = "x86_64', MesonBugException),
            ('any(,)', MesonBugException),
            ('not()', MesonBugException),
        ]
        for raw, exc in cases:
            with self.subTest(raw):
                with self.assertRaises(exc):
                    cfg.parse(cfg.lexer(raw))


class CargoCfgEvalTest(unittest.TestCase):

    CFGS = {
        'unix': '',
        'target_os': 'linux',
        'target_arch': 'x86_64',
        'target_env': '',
    }

    def test_eval(self) -> None:
        cases = [
            ('unix', True),
            ('windows', False),
            ('cfg(unix)', True),
            ('cfg(windows)', False),
            ('target_arch', True),
            ('target_arch = "x86_64"', True),
            ('target_arch = "x86"', False),
            ('target_env = ""', True),
            # Unknown key, even when compared with an empty string
            ('target_abi = ""', False),
            ('not(windows)', True),
            ('not(unix)', False),
            ('not(not(unix))', True),
            ('all(unix, target_arch = "x86_64")', True),
            ('all(unix, target_arch = "x86")', False),
            ('any(windows, unix)', True),
            ('any(windows, target_arch = "x86")', False),
            ('all()', True),
            ('any()', False),
            ('any(any(), unix)', True),
            ('all(all(), windows)', False),
            ('cfg(all(any(windows, target_os = "linux"), not(target_arch = "arm")))', True),
            ('cfg(all(any(windows, target_os = "macos"), not(target_arch = "arm")))', False),
            # Cargo also allows a plain target triple as condition
            ('x86_64-pc-windows-gnu', False),
        ]
        for raw, expected in cases:
            with self.subTest(raw):
                self.assertIs(cfg.eval_cfg(raw, self.CFGS), expected)

    def test_no_cfgs(self) -> None:
        self.assertIs(cfg.eval_cfg('unix', {}), False)
        self.assertIs(cfg.eval_cfg('not(unix)', {}), True)
