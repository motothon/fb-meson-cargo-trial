# SPDX-License-Identifier: Apache-2.0

"""Development tests for Cargo.lock loading and its integration with wraps."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import textwrap
import typing as T
import unittest
from unittest import mock

from mesonbuild.cargo.interpreter import Interpreter, _dependency_name, _parse_git_url, load_cargo_lock
from mesonbuild.mesonlib import MesonException
from mesonbuild.wrap.wrap import Resolver, WrapException

if T.TYPE_CHECKING:
    from mesonbuild.cargo.manifest import CargoLock

CRATES_IO = 'registry+https://github.com/rust-lang/crates.io-index'
SHA1 = '23c5599424cc75ec66618891c915d9f490f6e4c2'
SHA1_B = '0123456789abcdef0123456789abcdef01234567'


class DependencyNameTest(unittest.TestCase):

    def test_rust_suffix_is_the_default(self) -> None:
        self.assertEqual(_dependency_name('foo-bar', '0.1'), 'foo-bar-0.1-rs')

    def test_empty_suffix_for_c_abi(self) -> None:
        self.assertEqual(_dependency_name('foo', '1', ''), 'foo-1')


class ParseGitUrlTest(unittest.TestCase):

    def test_manifest_url(self) -> None:
        url, _, directory = _parse_git_url('https://example.com/org/repo')
        self.assertEqual(url, 'https://example.com/org/repo')
        self.assertEqual(directory, 'repo')

    def test_lock_source(self) -> None:
        self.assertEqual(
            _parse_git_url(f'git+https://example.com/org/repo?branch=0.19#{SHA1}'),
            ('https://example.com/org/repo', SHA1, 'repo-0.19'))

    def test_manifest_and_lock_agree_on_directory(self) -> None:
        # (Cargo.toml git, Cargo.toml branch, Cargo.lock source without revision)
        cases: T.List[T.Tuple[str, T.Optional[str], str]] = [
            ('https://example.com/org/repo', None, 'git+https://example.com/org/repo'),
            ('https://example.com/org/repo.git', None, 'git+https://example.com/org/repo.git'),
            ('https://example.com/org/repo/', None, 'git+https://example.com/org/repo/'),
            ('https://example.com/org/repo', 'main', 'git+https://example.com/org/repo?branch=main'),
            ('https://example.com/org/repo', 'feat/x', 'git+https://example.com/org/repo?branch=feat/x'),
            ('https://example.com/org/repo', 'feat/x', 'git+https://example.com/org/repo?branch=feat%2Fx'),
            ('https://example.com/org/repo', 'a+b', 'git+https://example.com/org/repo?branch=a+b'),
            ('https://example.com/org/repo', 'a+b', 'git+https://example.com/org/repo?branch=a%2Bb'),
            # The interpreter only knows about the branch when looking up a dependency.
            ('https://example.com/org/repo', None, 'git+https://example.com/org/repo?tag=v1.0'),
            ('https://example.com/org/repo', None, f'git+https://example.com/org/repo?rev={SHA1[:7]}'),
        ]
        for git, branch, source in cases:
            with self.subTest(source=source):
                _, _, wanted = _parse_git_url(git, branch)
                _, revision, provided = _parse_git_url(f'{source}#{SHA1}')
                self.assertEqual(wanted, provided)
                self.assertEqual(revision, SHA1)
                # Wrap directories must be a plain name
                self.assertEqual(os.path.basename(provided), provided)
                self.assertTrue(provided.startswith('repo'))
                self.assertNotIn('.git', provided)

    def test_ssh_url(self) -> None:
        self.assertEqual(
            _parse_git_url(f'git+ssh://git@example.com/org/repo.git#{SHA1}'),
            ('ssh://git@example.com/org/repo.git', SHA1, 'repo'))

    def test_revision_without_fragment(self) -> None:
        self.assertEqual(_parse_git_url('https://example.com/repo', 'dev')[1], 'dev')
        self.assertEqual(_parse_git_url('https://example.com/repo')[1], 'HEAD')


class CargoLockTestBase(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.subprojects = os.path.join(self.dir, 'subprojects')
        self.filename = os.path.join(self.dir, 'Cargo.lock')

    def write(self, contents: str) -> None:
        with open(self.filename, 'w', encoding='utf-8') as f:
            f.write(textwrap.dedent(contents))

    def load(self, contents: str) -> CargoLock:
        self.write(contents)
        lock = load_cargo_lock(self.filename, self.subprojects)
        assert lock is not None
        return lock


class LoadCargoLockTest(CargoLockTestBase):

    def test_missing_file(self) -> None:
        self.assertIsNone(load_cargo_lock(self.filename, self.subprojects))

    def test_malformed_file(self) -> None:
        self.write('version = = 3')
        # tomllib raises a ValueError subclass, the toml2json fallback a MesonException
        with self.assertRaises((ValueError, MesonException)):
            load_cargo_lock(self.filename, self.subprojects)

    def test_registry(self) -> None:
        lock = self.load(f'''\
            version = 3

            [[package]]
            name = "foo-bar"
            version = "0.1.5"
            source = "{CRATES_IO}"
            checksum = "abc123"
            ''')
        self.assertEqual(lock.version, 3)
        self.assertEqual([p.name for p in lock.package], ['foo-bar'])
        self.assertEqual(list(lock.wraps), ['foo-bar-0.1-rs'])
        wrap = lock.wraps['foo-bar-0.1-rs']
        self.assertEqual(wrap.name, 'foo-bar-0.1-rs')
        self.assertEqual(wrap.type, 'file')
        self.assertEqual(wrap.subprojects_dir, self.subprojects)
        self.assertEqual(wrap.directory, 'foo-bar-0.1.5')
        self.assertEqual(wrap.get('source_url'), 'https://crates.io/api/v1/crates/foo-bar/0.1.5/download')
        self.assertEqual(wrap.get('source_filename'), 'foo-bar-0.1.5.tar.gz')
        self.assertEqual(wrap.get('source_hash'), 'abc123')
        self.assertEqual(wrap.get('method'), 'cargo')
        self.assertIn('foo-bar-0.1-rs', wrap.provided_deps)

    def test_incompatible_versions_get_their_own_wrap(self) -> None:
        lock = self.load(f'''\
            version = 3
            [[package]]
            name = "foo"
            version = "1.2.0"
            source = "{CRATES_IO}"
            checksum = "a"
            [[package]]
            name = "foo"
            version = "2.0.1"
            source = "{CRATES_IO}"
            checksum = "b"
            ''')
        self.assertEqual({k: v.get('source_hash') for k, v in lock.wraps.items()},
                         {'foo-1-rs': 'a', 'foo-2-rs': 'b'})

    def test_checksum_from_metadata(self) -> None:
        lock = self.load(f'''\
            [[package]]
            name = "foo"
            version = "1.0.0"
            source = "{CRATES_IO}"

            [metadata]
            "checksum foo 1.0.0 ({CRATES_IO})" = "fromMetadata"
            ''')
        self.assertEqual(lock.wraps['foo-1-rs'].get('source_hash'), 'fromMetadata')

    def test_no_checksum_is_an_error_only_when_used(self) -> None:
        lock = self.load(f'''\
            version = 3
            [[package]]
            name = "foo"
            version = "1.0.0"
            source = "{CRATES_IO}"
            ''')
        with self.assertRaisesRegex(WrapException, 'source_hash'):
            lock.wraps['foo-1-rs'].get('source_hash')

    def test_own_packages_are_not_wrapped(self) -> None:
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load('''\
                version = 3
                [[package]]
                name = "main"
                version = "1.0.0"
                ''')
        self.assertEqual([p.name for p in lock.package], ['main'])
        self.assertEqual(lock.wraps, {})
        warning.assert_not_called()

    def test_git_packages_share_one_wrap(self) -> None:
        source = f'git+https://example.com/org/repo?branch=0.19#{SHA1}'
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(f'''\
                version = 3
                [[package]]
                name = "Foo"
                version = "0.19.1"
                source = "{source}"
                [[package]]
                name = "foo-sys"
                version = "1.2.3"
                source = "{source}"
                ''')
        warning.assert_not_called()
        self.assertEqual(list(lock.wraps), ['repo-0.19'])
        wrap = lock.wraps['repo-0.19']
        self.assertEqual(wrap.type, 'git')
        self.assertEqual(wrap.subprojects_dir, self.subprojects)
        self.assertEqual(wrap.directory, 'repo-0.19')
        self.assertEqual(wrap.get('url'), 'https://example.com/org/repo')
        self.assertEqual(wrap.get('revision'), SHA1)
        self.assertEqual(wrap.get('method'), 'cargo')
        # Lookups are done in lower case, see Resolver.find_dep_provider()
        self.assertEqual(set(wrap.provided_deps), {'repo-0.19', 'foo-0.19-rs', 'foo-sys-1-rs'})

    def test_conflicting_git_sources_warn(self) -> None:
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(f'''\
                version = 3
                [[package]]
                name = "foo"
                version = "1.0.0"
                source = "git+https://example.com/org/repo?rev=a#{SHA1}"
                [[package]]
                name = "bar"
                version = "1.0.0"
                source = "git+https://example.com/org/repo?rev=b#{SHA1_B}"
                ''')
        warning.assert_called_once()
        self.assertEqual(lock.wraps['repo'].get('revision'), SHA1)
        self.assertNotIn('bar-1-rs', lock.wraps['repo'].provided_deps)

    def test_same_crate_from_registry_and_git(self) -> None:
        registry = f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "{CRATES_IO}"
checksum = "a"
'''
        git = f'''
[[package]]
name = "foo"
version = "1.1.0"
source = "git+https://example.com/org/fork#{SHA1}"
'''
        for contents in (registry + git, git + registry):
            with self.subTest(contents=contents), \
                    mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
                lock = self.load(contents)
                warning.assert_called_once()
                resolver = Resolver(self.dir, 'subprojects')
                resolver.merge_wraps(lock.wraps)
                self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'foo-1-rs')
                self.assertEqual(resolver.find_dep_provider('fork')[0], 'fork')

    def test_same_crate_from_two_branches(self) -> None:
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(''.join(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "git+https://example.com/org/repo?branch={b}#{SHA1}"
''' for b in ('a', 'b')))
        warning.assert_called_once()
        resolver = Resolver(self.dir, 'subprojects')
        resolver.merge_wraps(lock.wraps)
        self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'repo-a')
        self.assertEqual(resolver.find_dep_provider('repo-b')[0], 'repo-b')

    def test_versions_sharing_an_api_warn(self) -> None:
        # 0.0.1 and 0.0.2 are incompatible, but have the same dependency name
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(''.join(f'''
[[package]]
name = "foo"
version = "{v}"
source = "{CRATES_IO}"
checksum = "{v}"
''' for v in ('0.0.1', '0.0.2')))
        warning.assert_called_once()
        self.assertEqual(lock.wraps['foo-0-rs'].get('source_hash'), '0.0.2')

    def test_git_directories_differing_only_in_case(self) -> None:
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "git+https://example.com/a/repo#{SHA1}"
[[package]]
name = "bar"
version = "1.0.0"
source = "git+https://example.com/b/Repo#{SHA1}"
''')
        warning.assert_called_once()
        self.assertEqual(list(lock.wraps), ['repo'])
        Resolver(self.dir, 'subprojects').merge_wraps(lock.wraps)

    def test_unsupported_source_warns_and_continues(self) -> None:
        with mock.patch('mesonbuild.cargo.interpreter.mlog.warning') as warning:
            lock = self.load(f'''\
                version = 3
                [[package]]
                name = "private"
                version = "1.0.0"
                source = "registry+https://example.com/index"
                [[package]]
                name = "foo"
                version = "1.0.0"
                source = "{CRATES_IO}"
                checksum = "a"
                ''')
        warning.assert_called_once()
        self.assertIn('registry+https://example.com/index', str(warning.call_args))
        self.assertEqual(list(lock.wraps), ['foo-1-rs'])
        self.assertEqual(len(lock.package), 2)


class CargoLockResolverTest(CargoLockTestBase):

    """Use the wraps the same way cargo.Interpreter does."""

    def git(self, *args: str) -> str:
        return subprocess.run(
            ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false', *args],
            cwd=self.repo, check=True, stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()

    def interpret_lock(self, contents: str) -> Interpreter:
        self.write(contents)
        env = mock.Mock(wrap_resolver=Resolver(self.dir, 'subprojects'), source_dir=self.dir)
        env.get_source_dir.return_value = self.dir
        return Interpreter(env, '', 'subprojects')

    def test_registry_lookup(self) -> None:
        # A previous download leaves a directory that no .wrap file describes
        os.makedirs(os.path.join(self.subprojects, 'foo-1.0.0'))
        lock = self.load(f'''\
            version = 3
            [[package]]
            name = "foo"
            version = "1.0.0"
            source = "{CRATES_IO}"
            checksum = "a"
            ''')
        resolver = Resolver(self.dir, 'subprojects')
        resolver.merge_wraps(lock.wraps)
        self.assertEqual(resolver.find_dep_provider(_dependency_name('foo', '1')), ('foo-1-rs', None))
        self.assertNotIn('foo-1.0.0', resolver.wraps)

    def test_existing_wrap_takes_precedence(self) -> None:
        """A crate that already has a wrap must not break loading Cargo.lock."""
        os.makedirs(self.subprojects)
        with open(os.path.join(self.subprojects, 'foo-1-rs.wrap'), 'w', encoding='utf-8') as f:
            f.write('[wrap-file]\nmethod = cargo\n')
        interp = self.interpret_lock(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "git+https://example.com/org/repo#{SHA1}"
[[package]]
name = "bar"
version = "1.0.0"
source = "git+https://example.com/org/repo#{SHA1}"
''')
        resolver = interp.environment.wrap_resolver
        self.assertEqual(interp.get_build_def_files(), [self.filename])
        self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'foo-1-rs')
        self.assertEqual(resolver.find_dep_provider('bar-1-rs')[0], 'repo')
        self.assertEqual(resolver.find_dep_provider('repo')[0], 'repo')

    def test_existing_wrap_with_another_name_takes_precedence(self) -> None:
        os.makedirs(self.subprojects)
        with open(os.path.join(self.subprojects, 'mine.wrap'), 'w', encoding='utf-8') as f:
            f.write('[wrap-file]\nmethod = cargo\n[provide]\ndependency_names = foo-1-rs\n')
        resolver = self.interpret_lock(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "{CRATES_IO}"
checksum = "a"
''').environment.wrap_resolver
        self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'mine')
        self.assertNotIn('foo-1-rs', resolver.wraps)

    def test_downloaded_git_directory_is_replaced(self) -> None:
        os.makedirs(os.path.join(self.subprojects, 'repo'))
        resolver = self.interpret_lock(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "git+https://example.com/org/repo#{SHA1}"
''').environment.wrap_resolver
        self.assertEqual(resolver.wraps['repo'].type, 'git')
        self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'repo')

    def test_package_missing_from_subproject(self) -> None:
        """E.g. because another repository uses the same directory."""
        os.makedirs(os.path.join(self.subprojects, 'repo'))
        with open(os.path.join(self.subprojects, 'repo', 'Cargo.toml'), 'w', encoding='utf-8') as f:
            f.write('[package]\nname = "foo"\nversion = "1.0.0"\n')
        interp = self.interpret_lock(f'''
[[package]]
name = "foo"
version = "1.0.0"
source = "git+https://example.com/org/repo#{SHA1}"
''')
        with self.assertRaisesRegex(MesonException, "'bar' not found in .*repo"):
            interp._fetch_package_from_subproject('bar', 'repo')

    @unittest.skipUnless(shutil.which('git'), 'git not found')
    def test_git_checkout(self) -> None:
        self.repo = os.path.join(self.dir, 'upstream', 'repo')
        os.makedirs(self.repo)
        os.makedirs(self.subprojects)
        self.git('init', '-q')
        with open(os.path.join(self.repo, 'Cargo.toml'), 'w', encoding='utf-8') as f:
            f.write('[package]\nname = "foo"\nversion = "1.0.0"\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'locked')
        locked = self.git('rev-parse', 'HEAD')
        self.git('rm', '-q', 'Cargo.toml')
        self.git('commit', '-qm', 'newer, must not be used')

        url = 'file://' + self.repo
        lock = self.load(f'''\
            version = 3
            [[package]]
            name = "foo"
            version = "1.0.0"
            source = "git+{url}#{locked}"
            ''')
        resolver = Resolver(self.dir, 'subprojects', silent=True)
        resolver.merge_wraps(lock.wraps)
        # Dependency given by git URL, and by crate name
        _, _, directory = _parse_git_url(url)
        self.assertEqual(resolver.find_dep_provider(directory)[0], 'repo')
        self.assertEqual(resolver.find_dep_provider('foo-1-rs')[0], 'repo')

        subdir, method = resolver.resolve('repo')
        self.assertEqual((subdir, method), (os.path.join('subprojects', 'repo'), 'cargo'))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, subdir, 'Cargo.toml')))


if __name__ == '__main__':
    unittest.main()
