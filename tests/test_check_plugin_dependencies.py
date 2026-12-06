#!/usr/bin/env python3
"""Offline controls for the archive fixture's compiler dependency proof."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
from check_plugin_dependencies import validate_evidence


def ninja_record(output, dependencies):
    return (f'{output}: #deps {len(dependencies)}, deps mtime 123 (VALID)\n' +
            ''.join(f'    {path}\n' for path in dependencies) + '\n')


class ConsumerEvidence(unittest.TestCase):
    def setUp(self):
        self.workspace = 'C:/test/engine'
        self.build = self.workspace + '/archive-build'
        self.sdk = self.workspace + '/kits/selected kit'
        self.commands = []
        self.records = {}
        # One extra mp_chat translation unit, which does not include the SDK itself.
        for target, file, header in (
            ('mp_chat', 'mp_chat.c', 'sco_api.h'),
            ('mp_chat', 'chat_model.c', None),
            ('org_social', 'org_social.c', 'sc_game_spatial.h'),
            ('diegetic_asop', 'plugin.cpp', 'scosdk/scosdk.hpp'),
            ('diegetic_shop_inv', 'plugin.cpp', 'sc_loadout.h'),
            ('sco-plugin-check', 'sco-plugin-check.c', 'sco_api.h'),
        ):
            checker = target == 'sco-plugin-check'
            folder = f'{self.sdk}/tools' if checker else f'{self.workspace}/plugins/{target}/src'
            source = f'{folder}/{file}'
            output = f'CMakeFiles/{target}.dir/{file}.obj'
            command = f'cl -I"{self.sdk}/include" /Fo"{output}" /c "{source}"'
            self.commands.append({'directory': self.build, 'file': source,
                                  'output': output, 'command': command})
            # /showIncludes doesn't report the main source file.
            dependencies = ['C:/Program Files/Windows Kits/10/Include/ucrt/stdio.h']
            if not checker:
                dependencies.append(f'{folder}/local.h')
            if header:
                dependencies.append(f'{self.sdk}/include/{header}')
            self.records[output] = dependencies

    def dependency_text(self):
        return ''.join(ninja_record(output, paths) for output, paths in self.records.items())

    def check(self, dependencies=None):
        validate_evidence(json.dumps(self.commands),
                          self.dependency_text() if dependencies is None else dependencies,
                          self.workspace, self.sdk, self.build)

    def test_msvc_literal_output_separator_with_relative_include(self):
        compiler = r'C:\PROGRA~1\MICROS~2\2022\ENTERP~1\VC\Tools\MSVC\1444~1.352\bin\Hostx64\x64\cl.exe'
        entry = self.commands[-1]
        entry.pop('output')  # Older CMake compile databases need /Fo from the command.
        entry['command'] = compiler + (
            r' -I"..\kits\selected kit\include" /FoCMakeFiles\sco-plugin-check.dir\sco-plugin-check.c.obj'
            r' /FdCMakeFiles\sco-plugin-check.dir\ /FS -c "..\kits\selected kit\tools\sco-plugin-check.c"')
        entry['file'] = r'..\kits\selected kit\tools\sco-plugin-check.c'
        good = entry['command']
        self.check()
        entry['command'] = good.replace(r'..\kits\selected kit\include', r'..\private\include')
        with self.assertRaisesRegex(ValueError, 'sco-plugin-check: unexpected compiler include/search path'):
            self.check()
        entry['command'] = good.replace('sco-plugin-check.c.obj', 'unrecorded.c.obj')
        with self.assertRaisesRegex(ValueError, 'unexpected Ninja dependency output'):
            self.check()

    def test_relative_ninja_paths_and_absolute_mixed_case_output(self):
        output = self.commands[0]['output']
        paths = self.records.pop(output)
        self.records[r'c:\TEST\ENGINE\archive-build' + '\\' + output.replace('/', '\\')] = [
            paths[0], '../plugins/mp_chat/src/local.h', r'..\KiTs\selected kit\other\..\include\SCO_API.H',
            'generated.h',  # build-relative compiler dependency is allowed for plugins
            'C:/test/engine-external/system/include/extra.h',  # not under the workspace
        ]
        self.check()

    def test_relative_workspace_dependencies_rejected_even_with_selected_header(self):
        output = self.commands[0]['output']
        dependencies = self.records[output].copy()
        for path in ('../private/unexpected.h', r'..\PRIVATE\unexpected.h',
                     '../plugins/org_social/src/unexpected.h', '../kits/unselected/include/sco_api.h'):
            with self.subTest(path=path):
                self.records[output] = [*dependencies, path]
                with self.assertRaisesRegex(ValueError, 'mp_chat: unexpected compiler dependency'):
                    self.check()

    def test_invocation_paths_use_compile_directory_not_ninja_build_root(self):
        entry = self.commands[0]
        output = entry['output']
        entry.update(directory='commands/subdir', output=f'../../{output}',
                     file='../../../plugins/mp_chat/src/mp_chat.c')
        for msvc, options, compiler, safe, bad in (
            (False, ('-I', '-isystem', '-iquote', '-include', '-imacros', '-idirafter',
                     '-isysroot', '--sysroot'), 'cc',
             '../../../kits/selected kit/include', '../../../private/include space'),
            (True, ('-I', '/I', '/FI', '/external:I'), 'cl',
             r'..\..\..\kits\selected kit\include', r'..\..\..\private\include space'),
        ):
            for option in options:
                for joined in (True, False):
                    for field in ('command', 'arguments'):
                        with self.subTest(option=option, joined=joined, field=field):
                            entry.pop('command', None)
                            entry.pop('arguments', None)
                            for path in (safe, bad):
                                flag = [option + path] if joined else [option, path]
                                out = ['/Fo' + entry['output']] if msvc else ['-o', entry['output']]
                                args = [compiler, *flag, *out, '-c', entry['file']]
                                entry[field] = (' '.join(f'"{arg}"' for arg in args)
                                                if field == 'command' else args)
                                if path == safe:
                                    self.check()
                                else:
                                    with self.assertRaisesRegex(
                                            ValueError, 'mp_chat: unexpected compiler include/search path'):
                                        self.check()

    def test_unexpanded_or_escaped_compiler_search_paths_rejected(self):
        for invocation, error in (
            (['cc', '-iprefix', '../', '-iwithprefix', 'private'], 'composed compiler prefix'),
            ('cl @"flags with spaces.rsp"', 'response-file'),
            (['cc', '-I', '@include.rsp'], 'response-file'),
            (r'cc -I../priva\te/include', 'POSIX command escaping'),
            (r'cc -I../private/include\ space', 'POSIX command escaping'),
            (['cc', '-I', 'C:private/include'], 'drive-relative'),
        ):
            with self.subTest(invocation=invocation):
                entry = self.commands[0]
                entry.pop('arguments', None)
                entry.pop('command', None)
                entry['command' if isinstance(invocation, str) else 'arguments'] = invocation
                with self.assertRaisesRegex(ValueError, error):
                    self.check()

    def test_kit_checker_source_and_includes_cannot_come_from_other_roots(self):
        entry = self.commands[-1]
        source = entry['file']
        entry['file'] = '../tools/sco-plugin-check.c'
        with self.assertRaisesRegex(ValueError, 'expected checker C source from the selected SDK'):
            self.check()
        entry['file'] = source
        output = entry['output']
        self.records[output].append('../plugins/mp_chat/src/local.h')
        with self.assertRaisesRegex(ValueError, 'sco-plugin-check: unexpected compiler dependency'):
            self.check()
        self.records[output].pop()
        entry['command'] += ' /Igenerated'
        with self.assertRaisesRegex(ValueError, 'sco-plugin-check: unexpected compiler include/search path'):
            self.check()

    def test_public_header_required_independently_for_each_plugin(self):
        output = self.commands[4]['output']
        for header in ('C:/Program Files/Windows Kits/Include/sc_loadout.h',
                       self.sdk + '/include/README.txt', self.sdk + '/include-extra/sc_loadout.h'):
            with self.subTest(header=header):
                self.records[output][-1] = header
                with self.assertRaisesRegex(ValueError, 'missing public SDK-header dependencies: diegetic_shop_inv'):
                    self.check()

    def test_missing_stale_empty_duplicate_or_malformed_ninja_evidence(self):
        # These mutations affect only chat_model.c, so finding the SDK header for
        # mp_chat.c alone must not accidentally validate the whole target.
        output = self.commands[1]['output']
        paths = self.records.pop(output)
        complete = self.dependency_text()
        record = ninja_record(output, paths)
        for tail, error in (
            ('', 'missing Ninja dependency records'),
            (record.replace('(VALID)', '(STALE)'), 'stale Ninja dependency evidence'),
            (ninja_record(output, []), 'missing actual compiler dependencies'),
            (record.replace('#deps 2', '#deps 3'), 'missing actual compiler dependencies'),
            (record.replace('#deps 2', '#deps 1'), 'invalid or stale Ninja dependency evidence'),
            (record + record, 'duplicate Ninja dependency record'),
        ):
            with self.subTest(tail=tail), self.assertRaisesRegex(ValueError, error):
                self.check(complete + tail)

    def test_link_depfiles_do_not_stand_in_for_compile_records(self):
        link = 'runtime/mp_chat/mp_chat.dll'
        self.records[link] = ['CMakeFiles/mp_chat.dir/mp_chat.c.obj']
        self.check()
        del self.records[self.commands[0]['output']]
        with self.assertRaisesRegex(ValueError, 'missing Ninja dependency records'):
            self.check()

    def test_cli_reads_build_database_and_requested_ninja_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary).resolve()
            build = workspace / 'archive-build'
            build.mkdir()
            deps = workspace / 'ninja-deps.txt'
            sdk = workspace / 'kits' / 'selected kit'
            commands = json.dumps(self.commands).replace(self.workspace, workspace.as_posix())
            (build / 'compile_commands.json').write_text(commands, encoding='utf-8')
            evidence = self.dependency_text().replace(self.workspace, workspace.as_posix())
            deps.write_text(evidence, encoding='utf-8')
            args = [sys.executable, str(TOOLS / 'check_plugin_dependencies.py'),
                    '--workspace', str(workspace), '--sdk', str(sdk), '--build', str(build),
                    '--dependencies', str(deps)]
            good = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            deps.write_text(evidence.replace('(VALID)', '(STALE)'), encoding='utf-8')
            bad = subprocess.run(args, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('invalid or stale Ninja dependency evidence', bad.stderr)


if __name__ == '__main__':
    unittest.main()
