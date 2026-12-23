import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import config
from src.qt.app import MainWindow, create_application


class AutoUpdateTest(unittest.TestCase):
    def test_default_and_reopen(self):
        app = create_application()
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / 'data'
            with patch.multiple(config, DATA_DIR=data, SETTINGS_PATH=data / 'settings.json'):
                window = MainWindow(autoload=False)
                self.assertFalse(window.auto_check.isEnabled())
                self.assertTrue(window.auto_check.isChecked())
                window.close()
                config.save_urls('https://example.invalid/catalog', 'https://example.invalid/prices')
                for expected in (True, False, True):
                    window = MainWindow(autoload=False)
                    self.assertTrue(window.auto_check.isEnabled())
                    self.assertEqual(window.auto_check.isChecked(), expected)
                    window.schedule_auto()
                    self.assertEqual(window.auto_timer.isActive(), expected)
                    window.auto_check.click()
                    self.assertEqual(window.auto_timer.isActive(), not expected)
                    window.close()
                    app.processEvents()


if __name__ == '__main__':
    unittest.main()
