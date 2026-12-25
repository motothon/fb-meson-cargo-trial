# SPDX-License-Identifier: Apache-2.0

"""Tests for the Cargo manifest data classes, written from PROBLEM.md."""

from __future__ import annotations
import typing as T
import unittest

from mesonbuild.cargo.manifest import (
    CargoLock, CargoLockPackage, Dependency, Lint, Manifest, SystemDependency, Workspace,
)
from mesonbuild.mesonlib import MesonException


def make_manifest(package: T.Optional[T.Dict[str, T.Any]] = None,
                  workspace: T.Optional[Workspace] = None,
                  **sections: T.Any) -> Manifest:
    raw = {'package': {'name': 'foo', 'version': '1.0.0', **(package or {})}, **sections}
    return Manifest.from_raw(raw, '/nonexistent', workspace)


class CargoLockPackageTest(unittest.TestCase):
    def test_api(self) -> None:
        for ver, expected in [('1.2.3', '1'), ('12.0.0', '12'), ('0.5.1', '0.5'),
                              ('0.10.0', '0.10'), ('0.0.7', '0')]:
            with self.subTest(version=ver):
                self.assertEqual(CargoLockPackage('foo', ver).api, expected)

    def test_subproject_uses_api(self) -> None:
        self.assertEqual(CargoLockPackage('foo-bar', '1.2.3').subproject, 'foo-bar-1-rs')
        self.assertEqual(CargoLockPackage('foo', '0.5.1').subproject, 'foo-0.5-rs')

    def test_each_locked_version_has_its_own_api(self) -> None:
        lock = CargoLock.from_raw({'version': 3, 'package': [
            {'name': 'foo', 'version': '0.9.1'},
            {'name': 'foo', 'version': '2.1.0'},
        ]})
        self.assertEqual([p.api for p in lock.named('foo')], ['2', '0.9'])


class DependencyTest(unittest.TestCase):
    def test_no_version(self) -> None:
        self.assertEqual(Dependency('foo').meson_version, [])
        self.assertEqual(Dependency.from_raw('foo', {'path': '../foo'}).meson_version, [])

    def test_meson_version(self) -> None:
        for ver, expected in [('1.2.3', ['>= 1.2.3', '< 2']),
                              ('~1.2.3', ['>= 1.2.3', '< 1.3']),
                              ('>=1.0, <1.5', ['>= 1.0', '< 1.5'])]:
            with self.subTest(version=ver):
                dep = Dependency.from_raw('foo', ver)
                self.assertEqual([v.replace(' ', '') for v in dep.meson_version],
                                 [v.replace(' ', '') for v in expected])

    def test_api_from_constraints(self) -> None:
        self.assertEqual(Dependency.from_raw('foo', '1.2.3').api, '1')
        self.assertEqual(Dependency.from_raw('foo', '0.5').api, '0.5')
        self.assertEqual(Dependency.from_raw('foo', {}).api, '')

    def test_update_version_discards_cached_value(self) -> None:
        dep = Dependency.from_raw('foo', '>=1.0')
        before = dep.meson_version
        self.assertIs(dep.meson_version, before)
        self.assertEqual(dep.api, '1')
        dep.update_version('>=2.0')
        self.assertNotEqual(dep.meson_version, before)
        self.assertEqual(dep.api, '2')

    def test_renamed_dependency_inherits_workspace_version(self) -> None:
        ws = Workspace(dependencies={'alias': {'package': 'real', 'version': '>=1.4'}})
        dep = Dependency.from_raw('alias', {'workspace': True}, 'member', ws)
        self.assertEqual(dep.package, 'real')
        self.assertEqual([v.replace(' ', '') for v in dep.meson_version], ['>=1.4'])


class LintTest(unittest.TestCase):
    def test_levels(self) -> None:
        for level, flag in [('deny', '-D'), ('allow', '-A'), ('warn', '-W'), ('forbid', '-F')]:
            for check_cfg in (True, False):
                with self.subTest(level=level, check_cfg=check_cfg):
                    lint = Lint('unused', level, 0, None)
                    self.assertEqual(lint.to_arguments(check_cfg), [flag, 'unused'])

    def test_invalid_level(self) -> None:
        for level in ('', 'Deny', 'error'):
            with self.subTest(level=level):
                with self.assertRaisesRegex(MesonException, 'unused'):
                    Lint('unused', level, 0, None).to_arguments(False)

    def test_check_cfg(self) -> None:
        lint = Lint('unexpected_cfgs', 'warn', 0, ['cfg(test)', 'cfg(feature="foo")'])
        expected = ['-W', 'unexpected_cfgs',
                    '--check-cfg', 'cfg(test)',
                    '--check-cfg', 'cfg(feature="foo")']
        self.assertEqual(lint.to_arguments(True), expected)
        # Calling it again must not accumulate arguments.
        self.assertEqual(lint.to_arguments(True), expected)
        self.assertEqual(lint.to_arguments(False), ['-W', 'unexpected_cfgs'])

    def test_empty_check_cfg(self) -> None:
        self.assertEqual(Lint('unused', 'warn', 0, []).to_arguments(True), ['-W', 'unused'])

    def test_from_manifest(self) -> None:
        manifest = make_manifest(lints={
            'rust': {'unexpected_cfgs': {'level': 'deny', 'check-cfg': ['cfg(foo)']}},
            'clippy': {'all': {'level': 'allow', 'priority': -1}},
        })
        self.assertEqual([lint.to_arguments(True) for lint in manifest.lints], [
            ['-A', 'clippy::all'],
            ['-D', 'unexpected_cfgs', '--check-cfg', 'cfg(test)', '--check-cfg', 'cfg(foo)'],
        ])


class SystemDependenciesTest(unittest.TestCase):
    def test_none_defined(self) -> None:
        self.assertEqual(make_manifest().system_dependencies, {})
        self.assertEqual(make_manifest({'metadata': {'docs': {}}}).system_dependencies, {})

    def test_conversion(self) -> None:
        manifest = make_manifest({'metadata': {'system-deps': {
            'glib': '2.60',
            'gtk': {'name': 'gtk4', 'version': '4.0', 'optional': True, 'feature': 'gui',
                    'v4_2': {'version': '4.2'}},
        }}})
        self.assertEqual(manifest.system_dependencies, {
            'glib': SystemDependency('glib', '2.60'),
            # The key is the entry's name, not the pkg-config name.
            'gtk': SystemDependency('gtk4', '4.0', True, 'gui', {'v4_2': {'version': '4.2'}}),
        })
        self.assertIs(manifest.system_dependencies, manifest.system_dependencies)


class WorkspaceTest(unittest.TestCase):
    LINTS = {'rust': {'unused': 'deny'}}

    def test_inheritable_is_only_lints(self) -> None:
        ws = Workspace(package={'name': 'x', 'version': '1'},
                       dependencies={'foo': {'version': '1'}},
                       metadata={'a': 1}, lints=self.LINTS)
        self.assertEqual(ws.inheritable, {'lints': self.LINTS})
        self.assertEqual(Workspace().inheritable, {'lints': {}})

    def test_member_inherits_lints(self) -> None:
        ws = Workspace(lints=self.LINTS)
        member = make_manifest(workspace=ws, lints={'workspace': True})
        self.assertEqual([lint.to_arguments(False) for lint in member.lints], [['-D', 'unused']])

    def test_member_does_not_inherit_implicitly(self) -> None:
        ws = Workspace(lints=self.LINTS, dependencies={'dep': {'version': '1'}})
        member = make_manifest(workspace=ws)
        self.assertEqual(member.lints, [])
        self.assertEqual(member.dependencies, {})

    def test_root_package_inherits_lints(self) -> None:
        ws = Workspace.from_raw({
            'workspace': {'lints': self.LINTS},
            'package': {'name': 'root', 'version': '1.0.0'},
            'lints': {'workspace': True},
        }, '/nonexistent')
        self.assertEqual([lint.name for lint in ws.root_package.lints], ['unused'])


if __name__ == '__main__':
    unittest.main()
