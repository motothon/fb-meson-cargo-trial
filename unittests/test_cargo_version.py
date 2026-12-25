# SPDX-License-Identifier: Apache-2.0

"""Tests for the Cargo to Meson version conversion."""

from __future__ import annotations
import unittest

from mesonbuild.cargo.version import api, convert
from mesonbuild.mesonlib import version_compare_many


class CargoVersionApiTest(unittest.TestCase):

    def test_api(self) -> None:
        cases = [
            ('1.2.3', '1'),
            ('2.0.0', '2'),
            ('10.20.30', '10'),
            ('0.5.1', '0.5'),
            ('0.10.0', '0.10'),
            ('0.0.7', '0'),
            ('0.0.0', '0'),
            # Incomplete versions, as they appear in dependency constraints
            ('1', '1'),
            ('0', '0'),
            ('1.2', '1'),
            ('0.5', '0.5'),
            ('0.0', '0'),
            # Pre-release and build metadata do not take part in the API
            ('1.0.0-rc.1', '1'),
            ('0.5.0-alpha.2', '0.5'),
            ('0.9.8+spec-1.1.0', '0.9'),
        ]
        for ver, expected in cases:
            with self.subTest(ver):
                self.assertEqual(api(ver), expected)


class CargoVersionConvertTest(unittest.TestCase):

    def check(self, cases: list[tuple[str, list[str]]]) -> None:
        for ver, expected in cases:
            with self.subTest(ver):
                self.assertEqual(convert(ver), expected)

    def test_empty(self) -> None:
        self.check([('', []), ('   ', []), ('\t\n', [])])

    def test_comparison(self) -> None:
        self.check([
            ('>=1.0', ['>= 1.0']),
            ('>1.0', ['> 1.0']),
            ('<2.0', ['< 2.0']),
            ('<=2.0', ['<= 2.0']),
            ('=1.5', ['= 1.5']),
            ('>= 1.0', ['>= 1.0']),
            ('  =   1.2.3  ', ['= 1.2.3']),
        ])

    def test_tilde(self) -> None:
        self.check([
            ('~1.2.3', ['>= 1.2.3', '< 1.3.0']),
            ('~1.2', ['>= 1.2', '< 1.3']),
            ('~1', ['>= 1', '< 2']),
            ('~0.0.3', ['>= 0.0.3', '< 0.1.0']),
            ('~0', ['>= 0', '< 1']),
            ('~ 1.9.3', ['>= 1.9.3', '< 1.10.0']),
            # The upper bound keeps as many components as the version
            ('~1.1', ['>= 1.1', '< 1.2']),
            ('~1.1.2', ['>= 1.1.2', '< 1.2.0']),
        ])

    def test_wildcard(self) -> None:
        self.check([
            ('1.2.*', ['>= 1.2', '< 1.3']),
            ('1.*', ['>= 1', '< 2']),
            ('1.*.*', ['>= 1', '< 2']),
            ('0.*', ['>= 0', '< 1']),
            # The tilde rules apply, not the caret ones
            ('0.0.*', ['>= 0.0', '< 0.1']),
            # Matches everything, so there is nothing to constrain
            ('*', []),
            ('x', []),
            # Cargo also accepts x and X
            ('1.x', ['>= 1', '< 2']),
            ('1.2.X', ['>= 1.2', '< 1.3']),
            ('2.3.*', ['>= 2.3', '< 2.4']),
        ])

    def test_wildcard_with_operator(self) -> None:
        self.check([
            ('^1.*', ['>= 1', '< 2']),
            ('^1.2.*', ['>= 1.2', '< 2']),
            ('^0.0.*', ['>= 0.0', '< 0.1']),
            ('~1.*', ['>= 1', '< 2']),
            ('~1.2.*', ['>= 1.2', '< 1.3']),
            ('=1.*', ['>= 1', '< 2']),
            ('= 1.2.*', ['>= 1.2', '< 1.3']),
            ('>=1.*', ['>= 1']),
            ('<1.2.*', ['< 1.2']),
        ])

    def test_caret(self) -> None:
        cases = [
            # Only the bumped component is kept in the upper bound; the lower
            # bound is written as given.
            ('1.2.3', ['>= 1.2.3', '< 2']),
            ('1.2', ['>= 1.2', '< 2']),
            ('1', ['>= 1', '< 2']),
            ('2', ['>= 2', '< 3']),
            ('2.4', ['>= 2.4', '< 3']),
            ('2.4.5', ['>= 2.4.5', '< 3']),
            ('1.0', ['>= 1.0', '< 2']),
            ('1.0.45', ['>= 1.0.45', '< 2']),
            ('9.9.9', ['>= 9.9.9', '< 10']),
            ('0.2.3', ['>= 0.2.3', '< 0.3']),
            ('0.2', ['>= 0.2', '< 0.3']),
            ('0.5', ['>= 0.5', '< 0.6']),
            ('0.5.0', ['>= 0.5.0', '< 0.6']),
            ('0.0.3', ['>= 0.0.3', '< 0.0.4']),
            ('0.0.5', ['>= 0.0.5', '< 0.0.6']),
            # No non-zero digit: only an upper bound
            ('0.0.0', ['< 1']),
            ('0.0', ['< 1']),
            ('0', ['< 1']),
        ]
        self.check(cases)
        self.check([(f'^{v}', e) for v, e in cases])
        self.check([(f' ^ {v} ', e) for v, e in cases])

    def test_multiple(self) -> None:
        self.check([
            ('>=1.2, <1.5', ['>= 1.2', '< 1.5']),
            (' >= 1.2 ,< 1.5 ', ['>= 1.2', '< 1.5']),
            ('~1.2.3, <1.2.8', ['>= 1.2.3', '< 1.3.0', '< 1.2.8']),
            ('1.2.*, ^1.2.3', ['>= 1.2', '< 1.3', '>= 1.2.3', '< 2']),
            ('1.2,', ['>= 1.2', '< 2']),
            ('>= 1.2.3, < 1.4.7', ['>= 1.2.3', '< 1.4.7']),
            ('= 1', ['= 1']),
            ('>= 1', ['>= 1']),
        ])

    def test_prerelease_and_metadata(self) -> None:
        self.check([
            # Meson sorts 1.0.0 before 1.0.0-rc.1, so a pre-release as lower
            # bound would exclude the release itself.
            ('1.2.3-beta.1', ['>= 1.2.3', '< 2']),
            ('^0.0.3-rc.1', ['>= 0.0.3', '< 0.0.4']),
            ('~1.2.3-beta.1', ['>= 1.2.3', '< 1.3.0']),
            ('>=1.0.0-alpha', ['>= 1.0.0']),
            ('=1.0.0-rc.1', ['= 1.0.0-rc.1']),
            # Cargo ignores build metadata in requirements...
            ('0.9.8+spec-1.1.0', ['>= 0.9.8', '< 0.10']),
            # ... but an exact version, e.g. taken from Cargo.lock, has to
            # compare equal to the version of the package it came from.
            ('=0.9.8+spec-1.1.0', ['= 0.9.8+spec-1.1.0']),
        ])

    def test_range_boundaries(self) -> None:
        """The result has the intended meaning for Meson's own comparison."""
        cases = [
            ('1.2.3', ['1.2.3', '1.2.4', '1.99.0'], ['1.2.2', '2.0.0', '0.9.0']),
            ('1', ['1.0.0', '1.99.0'], ['0.99.0', '2.0.0', '2.0', '2']),
            ('2.4', ['2.4', '2.4.0', '2.99'], ['2.3.9', '3', '3.0', '3.0.0']),
            ('2.4.5', ['2.4.5', '2.9.9'], ['2.4.4', '3', '3.0', '3.0.0']),
            ('1.0', ['1.0', '1.0.0', '1.5'], ['0.9', '2', '2.0', '2.0.0']),
            # The lower bound is kept as written, and Meson sorts 0.5 before
            # 0.5.0, so a two-component 0.5 does not satisfy >= 0.5.0.
            ('0.5.0', ['0.5.0', '0.5.9'], ['0.5', '0.4.9', '0.6', '0.6.0', '1.0.0']),
            ('0', ['0', '0.0.0', '0.9.9'], ['1', '1.0', '1.0.0']),
            ('0.0', ['0.0', '0.9'], ['1', '1.0', '1.0.0']),
            ('~1.1', ['1.1', '1.1.9'], ['1.0.9', '1.2', '1.2.0']),
            ('2.3.*', ['2.3', '2.3.9'], ['2.2.9', '2.4', '2.4.0']),
            ('0.2.3', ['0.2.3', '0.2.9'], ['0.2.2', '0.3.0', '1.0.0']),
            ('0.0.3', ['0.0.3'], ['0.0.2', '0.0.4']),
            ('~1.2.3', ['1.2.3', '1.2.9'], ['1.2.2', '1.3.0']),
            ('1.2.*', ['1.2.0', '1.2.9'], ['1.1.9', '1.3.0']),
            ('*', ['0.0.1', '5.0.0'], []),
            ('^1.2.*', ['1.2.0', '1.9.0'], ['1.1.0', '2', '2.0', '2.0.0']),
            ('=1.2.*', ['1.2.0', '1.2.5'], ['1.1.0', '1.3.0']),
            ('1.0.0-rc.1', ['1.0.0-rc.1', '1.0.0', '1.1.0'], ['0.9.0', '2.0.0']),
            ('>=1.0.0-rc.1', ['1.0.0-rc.1', '1.0.0'], ['0.9.0']),
            ('=0.9.8+spec-1.1.0', ['0.9.8+spec-1.1.0'], ['0.9.9']),
        ]
        for ver, good, bad in cases:
            for v in good:
                with self.subTest(req=ver, version=v):
                    self.assertTrue(version_compare_many(v, convert(ver))[0])
            for v in bad:
                with self.subTest(req=ver, version=v):
                    self.assertFalse(version_compare_many(v, convert(ver))[0])
