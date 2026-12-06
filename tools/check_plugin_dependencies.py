#!/usr/bin/env python3
"""Check the archive plugin fixture's compiler inputs against the selected SDK kit."""
import argparse
from functools import cache
import json
import ntpath
import os
from pathlib import Path
import posixpath
import re
import shlex
import sys

PLUGINS = ('mp_chat', 'org_social', 'diegetic_asop', 'diegetic_shop_inv')
CHECKER = 'sco-plugin-check'
DEP_RECORD = re.compile(r'(.+): #deps ([0-9]+), deps mtime [0-9]+ \(VALID\)')
PATH_OPTIONS = ('-include-pch', '-idirafter', '-iframework', '-isystem', '-iquote',
                '-include', '-imacros', '-isysroot', '--sysroot', '-I', '-F', '-L', '-B')
MSVC_PATH_OPTIONS = ('/external:I', '/FI', '/I')
MSVC_COMPILERS = ('cl', 'cl.exe', 'clang-cl', 'clang-cl.exe')


def evidence_path(value, directory):
    """Resolve native paths (including aliases), or foreign paths lexically."""
    path = str(value).replace('\\', '/')
    drive, tail = ntpath.splitdrive(path)
    if drive and not drive.startswith('//') and not tail.startswith('/'):
        raise ValueError(f'ambiguous drive-relative compiler path: {value}')
    if not drive and not path.startswith('/'):
        path = f'{directory.rstrip("/")}/{path}'
    elif not drive and ntpath.splitdrive(directory)[0]:
        path = ntpath.splitdrive(directory)[0] + path
    windows = bool(ntpath.splitdrive(path)[0])
    if windows == (os.name == 'nt'):
        path = Path(path).resolve().as_posix()
    if windows:
        return ntpath.normpath(path).replace('\\', '/').casefold()
    return posixpath.normpath(path)


def within(path, root):
    return path == root or path.startswith(root.rstrip('/') + '/')


def invocation_tokens(entry):
    if 'arguments' in entry:
        tokens = entry['arguments']
        if not isinstance(tokens, list) or not all(isinstance(arg, str) for arg in tokens):
            raise ValueError('invalid compile arguments')
    else:
        command = entry.get('command')
        if not isinstance(command, str):
            raise ValueError('missing compile invocation')
        # In CMake's MSVC command, /FdCMakeFiles\target.dir\ ends in a
        # literal separator even when followed by whitespace and more flags.
        lexer = shlex.shlex(command, posix=True)
        lexer.whitespace_split = True
        lexer.commenters = ''
        lexer.escape = ''
        tokens = list(lexer)
    if not tokens or not tokens[0]:
        raise ValueError('empty compile invocation')
    msvc = ntpath.basename(tokens[0]).casefold() in MSVC_COMPILERS
    if 'arguments' not in entry and not msvc and '\\' in command:
        raise ValueError('unsupported POSIX command escaping; use an arguments array')
    return tokens[1:], msvc


def invocation_paths(tokens, msvc):
    """Read explicit search/input options and the object output in CMake commands."""
    options = PATH_OPTIONS + MSVC_PATH_OPTIONS if msvc else PATH_OPTIONS
    output_option = '/Fo' if msvc else '-o'
    options += (output_option,)
    paths = []
    output = None
    args = iter(tokens)
    for token in args:
        if token.startswith(('-iprefix', '-iwithprefix')):
            raise ValueError('unsupported composed compiler prefix option')
        if token.startswith('@'):
            raise ValueError('unsupported compiler response-file indirection')
        option = next((item for item in options if token.startswith(item)), None)
        if option is None:
            continue
        value = token[len(option):].removeprefix('=') or next(args, '')
        if not value:
            raise ValueError(f'missing compiler path option value: {option}')
        if value.startswith('@'):
            raise ValueError('unsupported compiler response-file indirection')
        if option == output_option:
            if output is not None:
                raise ValueError('multiple compiler object outputs')
            output = value
        else:
            paths.append(value)
    return paths, output


def validate_evidence(commands_text, dependencies, workspace, sdk, build):
    # Repeated system and SDK headers need resolving only once per spelling.
    resolve = cache(evidence_path)
    cwd = Path.cwd().as_posix()
    workspace, sdk, build = (resolve(root, cwd) for root in (workspace, sdk, build))
    if within(workspace, build) or within(workspace, sdk):
        raise ValueError('build and SDK roots must not contain the workspace')

    sdk_include = sdk.rstrip('/') + '/include/'
    checker_source = sdk.rstrip('/') + '/tools/sco-plugin-check.c'
    roots = {name: f'{workspace.rstrip("/")}/plugins/{name}/src' for name in PLUGINS}
    targets = (*PLUGINS, CHECKER)
    cmake_objects = 'cmakefiles' if ntpath.splitdrive(build)[0] else 'CMakeFiles'
    object_root = f'{build.rstrip("/")}/{cmake_objects}/'
    # Some Ninja versions record link depfiles as well as compiler depfiles.
    link_outputs = {f'{build}/runtime/{name}/{name}.dll' for name in PLUGINS}
    link_outputs.update((f'{build}/{CHECKER}', f'{build}/{CHECKER}.exe'))

    def check_input(target, path, kind):
        if within(path, sdk):
            return
        if target == CHECKER:
            forbidden = within(path, workspace) or within(path, build)
        else:
            forbidden = within(path, workspace) and not (
                within(path, roots[target]) or within(path, build))
        if forbidden:
            raise ValueError(f'{target}: unexpected {kind}: {path}')

    commands = json.loads(commands_text)
    if not isinstance(commands, list) or not commands:
        raise ValueError('missing compile commands')
    outputs = {}
    for entry in commands:
        if not isinstance(entry, dict) or not all(
                isinstance(entry.get(key), str) and entry[key] for key in ('directory', 'file')):
            raise ValueError('invalid compile command entry')
        directory = resolve(entry['directory'], build)
        if not within(directory, build):
            raise ValueError(f'compile directory outside the build: {directory}')
        tokens, msvc = invocation_tokens(entry)
        inputs, command_output = invocation_paths(tokens, msvc)
        output = entry.get('output', command_output)
        if not isinstance(output, str) or not output:
            raise ValueError('missing compiler object output')
        output = resolve(output, directory)
        if command_output and resolve(command_output, directory) != output:
            raise ValueError(f'compile command output mismatch: {output}')
        target_dir, _, object_file = output.removeprefix(object_root).partition('/')
        target = target_dir.removesuffix('.dir')
        if (not output.startswith(object_root) or target not in targets or
                target_dir != target + '.dir' or not object_file.endswith(('.o', '.obj'))):
            raise ValueError(f'unexpected compiler object output: {output}')
        if output in outputs:
            raise ValueError(f'duplicate compile output: {output}')
        source = resolve(entry['file'], directory)
        if target == CHECKER:
            if source != checker_source or not within(source, sdk):
                raise ValueError(f'{target}: expected checker C source from the selected SDK: {source}')
        elif source == roots[target] or not within(source, roots[target]):
            raise ValueError(f'{target}: unexpected plugin source: {source}')
        for path in inputs:
            check_input(target, resolve(path, directory), 'compiler include/search path')
        outputs[output] = target

    seen = set()
    sdk_headers = set()
    target = None
    remaining = 0
    for line in dependencies.splitlines():
        if not line.strip():
            continue
        match = DEP_RECORD.fullmatch(line)
        if match:
            if remaining:
                raise ValueError(f'{target}: missing actual compiler dependencies')
            output = resolve(match[1], build)
            if output not in outputs and output not in link_outputs:
                raise ValueError(f'unexpected Ninja dependency output: {output}')
            if output in seen:
                raise ValueError(f'duplicate Ninja dependency record: {output}')
            seen.add(output)
            target = outputs.get(output)
            remaining = int(match[2])
            if target and not remaining:
                raise ValueError(f'{target}: missing actual compiler dependencies')
        elif line.startswith('    ') and remaining:
            if target:
                path = resolve(line[4:], build)
                check_input(target, path, 'compiler dependency')
                if path.startswith(sdk_include) and path.lower().endswith(('.h', '.hpp', '.hh', '.hxx')):
                    sdk_headers.add(target)
            remaining -= 1
        else:
            raise ValueError(f'invalid or stale Ninja dependency evidence: {line}')
    if remaining:
        raise ValueError(f'{target}: missing actual compiler dependencies')
    missing_outputs = outputs.keys() - seen
    if missing_outputs:
        raise ValueError('missing Ninja dependency records: ' + ', '.join(sorted(missing_outputs)))
    missing_headers = set(targets) - sdk_headers
    if missing_headers:
        raise ValueError('missing public SDK-header dependencies: ' + ', '.join(sorted(missing_headers)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('workspace', 'sdk', 'build', 'dependencies'):
        parser.add_argument(f'--{name}', required=True, type=Path)
    args = parser.parse_args()
    try:
        validate_evidence((args.build / 'compile_commands.json').read_text(encoding='utf-8'),
                          args.dependencies.read_text(encoding='utf-8'),
                          args.workspace, args.sdk, args.build)
    except (OSError, ValueError) as error:
        print(f'Plugin compiler dependency check failed: {error}', file=sys.stderr)
        return 1
    print('Compiler dependencies use the selected SDK and plugin sources: ' + ', '.join(PLUGINS))
    return 0


if __name__ == '__main__':
    sys.exit(main())
