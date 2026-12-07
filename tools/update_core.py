#!/usr/bin/env python3
"""Move the sco-core submodule to a revision on its origin (default: main)."""
import argparse
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
CORE = Path('external/sco-core')


def git(path, *args):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True).strip()


def coordinates(core):
    return (git(core, 'rev-parse', '--short=12', 'HEAD'),
            (core / 'sdk/VERSION').read_text(encoding='utf-8').strip(),
            (core / 'sdk/DEVELOPMENT_VERSION').read_text(encoding='utf-8').strip())


def update(root, rev):
    core = root / CORE
    if not (core / '.git').exists():
        git(root, '-c', 'core.autocrlf=false', 'submodule', 'update', '--init', '--', CORE.as_posix())
    if git(core, 'status', '--porcelain'):
        raise ValueError(f'{CORE.as_posix()} has local changes; keep them in a separate checkout')
    old = coordinates(core)
    git(core, 'fetch', '--', 'origin', rev.removeprefix('origin/'))
    git(core, '-c', 'core.autocrlf=false', 'switch', '--detach', git(core, 'rev-parse', 'FETCH_HEAD^{commit}'))
    return old, coordinates(core)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rev', default='origin/main', help='commit or branch on the Core origin')
    args = parser.parse_args()
    try:
        old, new = update(ROOT, args.rev)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
    print(f'Core {old[0]} ({old[1]}, {old[2]}) -> {new[0]} ({new[1]}, {new[2]})')
    print('CMake regenerates the SDK kits and derived files on the next configure. Review and commit the gitlink.')


if __name__ == '__main__':
    main()
