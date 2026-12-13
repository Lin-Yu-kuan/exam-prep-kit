"""Tests for ensure_md_reader.py (check & isolated install without modifying user registry)."""

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ensure_md_reader


class EnsureMdReaderTests(unittest.TestCase):
    def test_check_missing_target_returns_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = ensure_md_reader.check_reader(target=Path(tmp))
            self.assertFalse(res["installed"])
            self.assertIsNone(res["reader_dir"])

    def test_install_to_temp_compiles_exe_and_passes_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "MdHtmlReader"
            inst = ensure_md_reader.install_reader(target=dest, skip_registry=True)
            self.assertTrue(inst["ok"])
            self.assertTrue((dest / "md-reader.html").is_file())
            if sys.platform == "win32":
                self.assertTrue(inst["compiled"])
                self.assertTrue((dest / "MdHtmlReader.exe").is_file())

            chk = ensure_md_reader.check_reader(target=dest)
            self.assertTrue(chk["installed"])
            self.assertEqual(Path(chk["reader_dir"]).resolve(), dest.resolve())


if __name__ == "__main__":
    unittest.main(verbosity=2)
