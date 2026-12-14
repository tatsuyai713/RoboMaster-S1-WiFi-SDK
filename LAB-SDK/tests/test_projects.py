from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from robomaster_lab_sdk.projects import ProjectStore, read_project
from robomaster_lab_sdk.robot import Robot


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = ProjectStore(Path(tmp.name) / "programs")
        self.source = 'def start():\n    print("日本語 & ]]>")\n'

    def test_save_edit_delete(self):
        name = "テスト & Lab"
        self.store.save(name, self.source)
        self.assertEqual(self.store.names(), [name])
        identity, source = read_project(self.store.load(name))
        self.assertEqual((identity.title, source), (name, self.source))
        with self.assertRaises(FileExistsError):
            self.store.save(name, self.source)
        self.store.save(name, self.source + "# revision", overwrite=True)
        updated, code = read_project(self.store.load(name))
        self.assertEqual(updated.guid, identity.guid)
        self.assertNotEqual(updated.sign, identity.sign)
        self.assertTrue(code.endswith("# revision"))
        self.store.delete(name)
        self.assertEqual(self.store.names(), [])

    def test_bad_names_and_code_do_not_write_files(self):
        for name in ("", "..", "../test", "a\\b", "NUL", "x:y"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.store.save(name, self.source)
        for code in ("def start(:", "return 1"):
            with self.assertRaises(ValueError):
                self.store.save("sample", code)
        self.assertEqual(self.store.names(), [])

    def test_selected_dsp_is_transferred_without_bridge_generation(self):
        source = 'message = "Hello S1"\nprint(message)\n'
        self.store.save("Example", source)
        dsp = self.store.load("Example")
        identity, saved_source = read_project(dsp)
        self.assertEqual(saved_source, source)
        robot = Robot()
        robot.base = Mock(connected=True)
        robot._upload_dsp = Mock()
        robot._register_dsp = Mock()
        robot.upload_python_project(dsp)
        robot._upload_dsp.assert_called_once_with(dsp, identity)
        robot._register_dsp.assert_not_called()
        robot.upload_python_project(dsp, autonomous=True)
        robot._register_dsp.assert_called_once_with(dsp.encode(), identity.guid, identity.sign)
