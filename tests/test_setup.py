import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('setup_bridge', ROOT / 'installer/setup_bridge.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='意桥 setup ')
        self.root = Path(self.temp.name)
        self.app = self.root / '程序 目录'
        self.base = self.root / 'Codex 数据'
        (self.app / 'source').mkdir(parents=True)
        self.base.mkdir()
        shutil.copy2(ROOT / 'install_hook.py', self.app / 'source/install_hook.py')
        shutil.copytree(ROOT / 'plugins', self.app / 'source/plugins',
                        ignore=shutil.ignore_patterns('progress-data', '__pycache__'))
        self.config = self.base / 'hooks.json'
        self.original = {'trust': {'external': True}, 'hooks': {
            'Stop': [{'hooks': [{'type': 'command', 'command': 'other-stop'}]}],
            'UserPromptSubmit': [{'matcher': 'keep-this', 'hooks': [
                {'type': 'command', 'command': 'other-hook', 'statusMessage': 'Other'}]}]}}
        setup.write_json(self.config, self.original)
        self.data = self.base / 'hooks/codex-task-intake/progress-data/saved-answer.json'
        self.data.parent.mkdir(parents=True)
        self.data.write_text('真实草稿', encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_install_reinstall_and_uninstall_preserve_other_data(self):
        setup.install(self.app, self.base)
        once = self.config.read_bytes()
        setup.install(self.app, self.base)
        self.assertEqual(once, self.config.read_bytes())
        doc = setup.read_json(self.config)
        self.assertEqual(doc['trust'], self.original['trust'])
        self.assertEqual(doc['hooks']['Stop'], self.original['hooks']['Stop'])
        self.assertEqual(doc['hooks']['UserPromptSubmit'][0], self.original['hooks']['UserPromptSubmit'][0])
        self.assertEqual(len(doc['hooks']['UserPromptSubmit']), 2)
        setup.uninstall(self.app)
        self.assertEqual(setup.read_json(self.config), self.original)
        self.assertEqual(self.data.read_text(encoding='utf-8'), '真实草稿')

    def test_malformed_configuration_remains_unchanged(self):
        for invalid in ('{broken', '[]', '{"hooks":{"UserPromptSubmit":[{}]}}'):
            with self.subTest(invalid=invalid):
                self.config.write_text(invalid)
                with self.assertRaises((ValueError, KeyError)):
                    setup.install(self.app, self.base)
                self.assertEqual(self.config.read_text(), invalid)
                self.assertFalse((self.app / setup.STATE).exists())

    def test_failed_verification_restores_registration(self):
        before = self.config.read_bytes()
        with patch.object(setup, 'verify_hook', side_effect=ValueError('test failure')):
            with self.assertRaisesRegex(ValueError, 'test failure'):
                setup.install(self.app, self.base)
        self.assertEqual(before, self.config.read_bytes())
        self.assertFalse((self.app / setup.STATE).exists())

    def test_uninstall_does_not_remove_newer_registration(self):
        setup.install(self.app, self.base)
        doc = setup.read_json(self.config)
        doc['hooks']['UserPromptSubmit'][-1]['hooks'][0]['command'] = 'another-installation.exe'
        setup.write_json(self.config, doc)
        setup.uninstall(self.app)
        self.assertEqual(setup.read_json(self.config), doc)

    def test_changed_home_and_overlapping_directories_rejected(self):
        setup.install(self.app, self.base)
        with self.assertRaisesRegex(ValueError, '升级必须'):
            setup.preflight(self.app, self.root / 'other')
        for base in (self.app, self.app / '.codex', self.root):
            with self.subTest(base=base), self.assertRaisesRegex(ValueError, '互相包含'):
                setup.preflight(self.app, base)

    def test_uninstall_invalid_config_aborts_without_data_loss(self):
        setup.install(self.app, self.base)
        self.config.write_text('{broken')
        with self.assertRaises(ValueError):
            setup.uninstall(self.app)
        self.assertTrue((self.app / setup.STATE).exists())
        self.assertTrue(self.data.exists())


if __name__ == '__main__':
    unittest.main()
