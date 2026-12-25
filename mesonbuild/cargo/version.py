# SPDX-License-Identifier: Apache-2.0
# Copyright © 2022-2023 Intel Corporation

"""Convert Cargo versions into Meson compatible ones."""

from __future__ import annotations
import re
import typing as T


def api(version: str) -> str:
    """Get the part of a version that Cargo uses to determine compatibility.

    :param version: A semantic version, possibly without minor and patch
    :return: The major version, `0.minor` if major is 0, or `0` if both are 0
    """
    # Build metadata and pre-release may themselves contain dots
    parts = re.split(r'[-+]', version, maxsplit=1)[0].split('.')
    if parts[0] != '0':
        return parts[0]
    if len(parts) > 1 and parts[1] != '0':
        return f'0.{parts[1]}'
    return '0'


def _range(ver: str, bump: T.Optional[int] = None) -> T.List[str]:
    """Create constraints from a version up to its next incompatible version.

    The upper bound has as many components as the version itself. Meson sorts
    `2.0` before `2.0.0`, so padding it would let `2.0` satisfy `1`.

    :param ver: The minimum version
    :param bump: The index of the component that must not change. By default
        that is the leftmost non-zero one, or the last one if all are zero
    :return: The lower and the upper bound
    """
    # Cargo ignores build metadata in requirements
    ver = ver.split('+', 1)[0]
    parts = [int(p) for p in ver.split('-', 1)[0].split('.')]
    last = len(parts) - 1
    if bump is None:
        bump = next((i for i, p in enumerate(parts) if p != 0), last)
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

        op = next((o for o in ('>=', '<=', '>', '<', '=') if ver.startswith(o)), None)
        if op:
            out.append(f'{op} {ver[len(op):].strip()}')
        elif ver.startswith('~'):
            out.extend(_range(ver[1:].strip(), 1))
        elif ver.endswith('*'):
            ver = ver.rstrip('.*')
            # A lone `*` accepts any version
            if ver:
                out.extend(_range(ver, 1))
        else:
            # A version without operator is a caret requirement
            out.extend(_range(ver.lstrip('^').strip()))
    return out
