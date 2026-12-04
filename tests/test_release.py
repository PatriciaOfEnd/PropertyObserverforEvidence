import os
import plistlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog

from macviewer.app import ToolSettings, Window
from macviewer.tsk_backend import TOOLS, ViewerError, decode_attr, tool_directory


class PublicInstallation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.config = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.window = Window(self.config, autostart=False)
        self.addCleanup(self.window.close)

    def test_first_run_and_relocated_tools(self):
        self.assertEqual(self.window.tools, "")
        self.assertEqual(self.window.image, "")
        self.assertFalse(self.config.allKeys())
        folder = self.root / "自定义目录 with spaces" / "bin"
        folder.mkdir(parents=True)
        for tool in TOOLS:
            (folder / (tool + ".exe")).touch()
        self.assertEqual(tool_directory(folder.parent), folder)
        self.assertEqual(tool_directory(folder), folder)
        with self.assertRaises(ViewerError):
            tool_directory("")
        dialog = ToolSettings(self.window, "")
        dialog.location.setText(str(folder.parent))
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

        with patch("macviewer.app.ToolSettings", return_value=dialog), \
             patch.object(dialog, "exec", return_value=QDialog.DialogCode.Accepted), \
             patch("macviewer.app.Job.run", return_value=(b"The Sleuth Kit ver 4.14.0", 0, "")) as run, \
             patch.object(self.window, "open_image") as opened:
            pending = str(self.root / "selected-image.E01")
            self.window.configure_tools(pending)
            deadline = time.monotonic() + 8
            while self.window.job and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertIsNone(self.window.job)
            self.assertEqual([c.args for c in run.call_args_list], [(name, ["-V"]) for name in TOOLS])
            opened.assert_called_once_with(pending)
        self.assertEqual(self.config.value("source/tools"), str(folder))
        (folder / "istat.exe").unlink()
        reopened = Window(self.config, autostart=False)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.tools, "")

    def test_invalid_path_does_not_accept_dialog(self):
        dialog = ToolSettings(self.window, "")
        dialog.location.setText(str(self.root))
        dialog.accept()
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertTrue(dialog.feedback.text())
        self.assertFalse(self.config.contains("source/tools"))


class ExtendedAttributes(unittest.TestCase):
    def test_synthetic_quarantine(self):
        fmt, value = decode_attr("com.apple.quarantine", b"0081;6553f100;Example Browser;")
        self.assertEqual(fmt, "quarantine")
        self.assertEqual(value["agent"], "Example Browser")
        self.assertEqual(value["time_utc"], "2023-11-14T22:13:20+00:00")
        self.assertEqual(value["event_uuid"], "")

    def test_binary_wherefroms(self):
        urls = ["https://example.org/sample"]
        data = plistlib.dumps(urls, fmt=plistlib.FMT_BINARY)
        self.assertEqual(decode_attr("com.apple.metadata:kMDItemWhereFroms", data), ("plist", urls))
