import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import update_core


def git(path, *args):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True,
                                   stderr=subprocess.PIPE).strip()


class CoreUpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.origin = self.base / 'core origin'
        self.consumer = self.base / 'consumer'
        for path in (self.origin, self.consumer):
            path.mkdir()
            git(path, 'init', '-b', 'main')
            git(path, 'config', 'user.name', 'Core Fixture')
            git(path, 'config', 'user.email', 'fixture@example.invalid')
        (self.origin / 'sdk').mkdir()
        self.first = self.publish('2.5.0', '2.5.0-dev.1')
        allow_file = patch.dict(os.environ, GIT_ALLOW_PROTOCOL='file')
        allow_file.start()
        self.addCleanup(allow_file.stop)
        git(self.consumer, 'submodule', 'add', '-b', 'main', str(self.origin), update_core.CORE.as_posix())
        git(self.consumer, 'commit', '-m', 'Record initial Core')
        self.core = self.consumer / update_core.CORE
        self.second = self.publish('2.6.0', '2.6.0-dev.1')

    def publish(self, version, development):
        (self.origin / 'sdk/VERSION').write_text(version, encoding='utf-8')
        (self.origin / 'sdk/DEVELOPMENT_VERSION').write_text(development, encoding='utf-8')
        git(self.origin, 'add', 'sdk')
        git(self.origin, 'commit', '-m', development)
        return git(self.origin, 'rev-parse', 'HEAD')

    def test_updates_initialized_or_uninitialized_submodule_then_selects_commit(self):
        git(self.consumer, 'submodule', 'deinit', '--', update_core.CORE.as_posix())
        old, new = update_core.update(self.consumer, 'origin/main')
        self.assertTrue(self.first.startswith(old[0]))
        self.assertTrue(self.second.startswith(new[0]))
        self.assertEqual(new[1:], ('2.6.0', '2.6.0-dev.1'))
        self.assertEqual(git(self.core, 'rev-parse', 'HEAD'), self.second)
        self.assertIn(self.first, git(self.consumer, 'ls-tree', 'HEAD', update_core.CORE.as_posix()))
        _, restored = update_core.update(self.consumer, self.first)
        self.assertEqual(restored, old)
        self.assertEqual(git(self.core, 'rev-parse', 'HEAD'), self.first)

    def test_refuses_to_displace_a_dirty_submodule(self):
        version = self.core / 'sdk/VERSION'
        version.write_text('local', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'local changes'):
            update_core.update(self.consumer, 'origin/main')
        self.assertEqual(version.read_text(encoding='utf-8'), 'local')
        self.assertEqual(git(self.core, 'rev-parse', 'HEAD'), self.first)
