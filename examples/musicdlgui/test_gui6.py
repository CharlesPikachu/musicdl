import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from musicdlgui6 import MusicdlGUI, QApplication, QTableWidgetItem
from PyQt6.QtTest import QTest


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MusicdlGUI()
        self.addCleanup(self.window.close)

    def test_late_result(self):
        w = self.window
        job = w.serial
        w.stop()
        w.finish(job, None, [{}], "")
        self.assertEqual(w.results_table.rowCount(), 0)

    def test_short_transfer_leaves_no_file(self):
        w = self.window
        with TemporaryDirectory() as folder, patch("musicdlgui6.requests.get") as get:
            response = get.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {"Content-Length": "4"}
            response.iter_content.return_value = [b"abc"]
            w.music_client = SimpleNamespace(
                music_clients={"test": SimpleNamespace(default_download_headers={})}
            )
            w.music_records["0"] = {
                "source": "test",
                "work_dir": folder,
                "song_name": "sample",
                "ext": "bin",
                "download_url": "https://example.invalid",
            }
            w.results_table.setRowCount(1)
            w.results_table.setItem(0, 0, QTableWidgetItem("1"))
            w.results_table.selectRow(0)
            w.download_button.click()
            for _ in range(200):
                if w.active is None:
                    break
                QTest.qWait(10)
            get.assert_called_once()
            self.assertIsNone(w.active)
            self.assertEqual(list(Path(folder).iterdir()), [])
