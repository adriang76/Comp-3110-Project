import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from src.main.main import main


class TestEnsembleCli(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.old_file = root / "old.txt"
        self.new_file = root / "new.txt"
        self.old_file.write_text("A\nB\nC\nD\n", encoding="utf-8")
        self.new_file.write_text("C\nD\nA\nB\n", encoding="utf-8")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_default_cli_prints_one_based_movement_mapping(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([str(self.old_file), str(self.new_file)])
        self.assertEqual(status, 0)
        self.assertIn("Old file line    New file line", output.getvalue())
        self.assertIn("1                3", output.getvalue())
        self.assertIn("4                2", output.getvalue())

    def test_verbose_cli_shows_judges_votes_status_and_runtime(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([str(self.old_file), str(self.new_file), "--verbose"])
        self.assertEqual(status, 0)
        text = output.getvalue()
        self.assertIn("Myers-Line", text)
        self.assertIn("Candidate votes:", text)
        self.assertIn("Confidence:", text)
        self.assertIn("Status:", text)
        self.assertIn("Final mapping:", text)
        self.assertIn("Total execution time:", text)

    def test_no_movement_flag_disables_shared_movement_stage(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([str(self.old_file), str(self.new_file), "--no-movement"])
        self.assertEqual(status, 0)
        self.assertIn("Old file line    New file line", output.getvalue())

    def test_missing_input_path_returns_cli_error(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            status = main([str(self.old_file), str(self.old_file.with_name("missing.txt"))])
        self.assertEqual(status, 2)
        self.assertIn("does not exist", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
