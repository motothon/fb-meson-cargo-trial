# SPDX-License-Identifier: Apache-2.0
# Copyright © 2022-2023 Intel Corporation

"""Convert Cargo versions into Meson compatible ones."""

from __future__ import annotations
import re
import typing as T

# Trailing wildcard components, or a lone wildcard
_WILDCARD_RE = re.compile(r'(^|\.)[*xX](\.[*xX])*$')


def _release(version: str) -> str:
    """Remove pre-release and build metadata, both may contain dots."""
    return re.split(r'[-+]', version, maxsplit=1)[0]


def api(version: str) -> str:
    """Get the part of a version that Cargo uses to determine compatibility.

    :param version: A semantic version, possibly without minor and patch
    :return: The major version, `0.minor` if major is 0, or `0` if both are 0
    """
    parts = _release(version).split('.')
    if parts[0] != '0':
        return parts[0]
    if len(parts) > 1 and parts[1] != '0':
        return f'0.{parts[1]}'
    return '0'


def _range(ver: str, bump: T.Optional[int] = None) -> T.List[str]:
    """Create constraints from a version up to its next incompatible version.

    Without `bump` this is a caret requirement: the leftmost non-zero
    component is incremented and the components after it are dropped, so
    `2.4.5` gives `< 3` and `0.5.0` gives `< 0.6`. Meson sorts `3` before
    `3.0`, so the short form also rejects `3.0` and `3.0.0`. If every
    component is zero only `< 1` is returned.

    With `bump` (tilde and wildcard requirements) the upper bound keeps as
    many components as the version itself, e.g. `~1.1.2` gives `< 1.2.0`.

    A pre-release is dropped from the lower bound, because Meson sorts `1.0.0`
    before `1.0.0-rc.1` and would reject the release.

    :param ver: The minimum version
    :param bump: The index of the component that must not change, clamped to
        the last one. By default the caret rules above apply
    :return: The lower and the upper bound, or only `< 1` for a caret
        requirement on an all-zero version
    """
    ver = _release(ver)
    parts = [int(p) for p in ver.split('.')]
    last = len(parts) - 1
    if bump is None:
        bump = next((i for i, p in enumerate(parts) if p != 0), None)
        if bump is None:
            return ['< 1']
        upper = parts[:bump] + [parts[bump] + 1]
    else:
        bump = min(bump, last)
        upper = parts[:bump] + [parts[bump] + 1] + [0] * (last - bump)
    return [f'>= {ver}', f'< {".".join(str(p) for p in upper)}']


def convert(cargo_ver: str) -> T.List[str]:
    """Convert a Cargo compatible version into a Meson compatible one.

    :param cargo_ver: The version, as Cargo specifies
    :return: A list of version constraints, as Meson understands them
    """
    out: T.List[str] = []
    for ver in cargo_ver.split(','):
        ver = ver.strip()
        if not ver:
            continue

        ver, wildcards = _WILDCARD_RE.subn('', ver)
        if not ver:
            # A lone `*` accepts any version
            continue

        op = next((o for o in ('>=', '<=', '>', '<', '=') if ver.startswith(o)), '')
        ver = ver[len(op):].strip()
        if op == '=' and wildcards:
            out.extend(_range(ver, 1))
        elif op == '>=':
            # See _range() for why the pre-release has to go
            out.append(f'>= {_release(ver)}')
        elif op:
            out.append(f'{op} {ver}')
        elif ver.startswith('~'):
            out.extend(_range(ver[1:].strip(), 1))
        elif ver.startswith('^'):
            ver = ver[1:].strip()
            if wildcards and not any(int(p) for p in _release(ver).split('.')):
                # `^0.0.*` still means `< 0.1`, not the all-zero `< 1`
                out.extend(_range(ver, len(ver.split('.')) - 1))
            else:
                out.extend(_range(ver))
        elif wildcards:
            out.extend(_range(ver, 1))
        else:
            # A bare version is a caret requirement
            out.extend(_range(ver))
    return out
