import tempfile
import unittest
from pathlib import Path

from src.main.bug_introducing import (
    _parse_blame,
    analyze_repository,
    build_demo_repository,
    is_code_line,
)
from src.main.bug_introducing import _demo_commit, _demo_git


class TestBugIntroducing(unittest.TestCase):

    def test_code_line_filter_skips_punctuation(self):
        self.assertTrue(is_code_line("    return left - right"))
        self.assertFalse(is_code_line("    }"))
        self.assertFalse(is_code_line("   "))

    def test_blame_parser_reads_porcelain_groups(self):
        sample = "\n".join([
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 1 1 2",
            "author Test",
            "filename calc.py",
            "\tfirst",
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 2 2",
            "\tsecond",
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb 4 3 1",
            "author Test",
            "filename calc.py",
            "\tthird",
        ])
        blamed = _parse_blame(sample)
        self.assertEqual(blamed[1], "a" * 40)
        self.assertEqual(blamed[2], "a" * 40)
        self.assertEqual(blamed[3], "b" * 40)

    def test_demo_history_finds_the_introducing_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            labels = build_demo_repository(directory)
            analysis = analyze_repository(directory)

        by_path = {link.path: link for link in analysis.links}
        self.assertEqual(set(by_path), {"calc.py", "area.py", "scaled.py"})

        calc = by_path["calc.py"]
        area = by_path["area.py"]
        scaled = by_path["scaled.py"]
        self.assertEqual(calc.origin_sha, labels["introduce"])
        self.assertEqual(area.origin_sha, labels["introduce"])
        self.assertEqual(scaled.origin_sha, labels["introduce"])
        self.assertNotEqual(calc.origin_sha, labels["reformat"])
        self.assertIn("return left - right", calc.text)
        self.assertIn("return Left - Right", calc.origin_text)
        self.assertFalse(calc.agrees_with_blame)
        self.assertEqual(calc.blame_sha, labels["reformat"])
        self.assertTrue(area.agrees_with_blame)
        self.assertTrue(scaled.agrees_with_blame)
        self.assertTrue(all(link.validated for link in analysis.links))

        fix_subjects = {fix.subject for fix in analysis.fixes}
        self.assertIn("fix subtraction bug in add", fix_subjects)
        self.assertIn("fix typo in changelog", fix_subjects)
        self.assertNotIn("add changelog", fix_subjects)
        self.assertNotIn("reorder helpers and adjust formatting", fix_subjects)
        changelog_fixes = [fix for fix in analysis.fixes if fix.subject == "fix typo in changelog"]
        self.assertEqual(len(changelog_fixes), 1)
        self.assertNotIn(changelog_fixes[0].sha, {link.fix_sha for link in analysis.links})

    def test_rename_is_followed_back_to_the_original_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _demo_git(root, ["init", "-b", "main"])
            _demo_git(root, ["config", "user.email", "test@example.com"])
            _demo_git(root, ["config", "user.name", "Test User"])
            introduced = _demo_commit(
                root,
                "2020-02-01T00:00:00+00:00",
                "introduce buggy helper",
                {"old_name.py": "def value():\n    return 1 - 2\n"},
            )
            _demo_git(root, ["mv", "old_name.py", "new_name.py"])
            _demo_git(root, ["commit", "-m", "move helper module"], date="2020-02-02T00:00:00+00:00")
            _demo_commit(
                root,
                "2020-02-03T00:00:00+00:00",
                "fix helper result",
                {"new_name.py": "def value():\n    return 1 + 2\n"},
            )
            analysis = analyze_repository(root)

        self.assertEqual(len(analysis.links), 1)
        link = analysis.links[0]
        self.assertEqual(link.path, "new_name.py")
        self.assertEqual(link.origin_sha, introduced)
        self.assertEqual(link.origin_path, "old_name.py")
        self.assertTrue(link.validated)
        self.assertIn("return 1 - 2", link.text)

    def test_explicit_fix_list_does_not_require_a_keyword(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _demo_git(root, ["init", "-b", "main"])
            _demo_git(root, ["config", "user.email", "test@example.com"])
            _demo_git(root, ["config", "user.name", "Test User"])
            introduced = _demo_commit(
                root,
                "2020-03-01T00:00:00+00:00",
                "add offset",
                {"offset.py": "def offset(value):\n    return value - 1\n"},
            )
            repair = _demo_commit(
                root,
                "2020-03-02T00:00:00+00:00",
                "correct the offset",
                {"offset.py": "def offset(value):\n    return value + 1\n"},
            )
            keyword_analysis = analyze_repository(root)
            explicit = analyze_repository(root, fix_shas=[repair])

        self.assertEqual(keyword_analysis.links, [])
        self.assertEqual(len(explicit.links), 1)
        self.assertEqual(explicit.links[0].origin_sha, introduced)
        self.assertEqual(explicit.fixes[0].sha, repair)


if __name__ == "__main__":
    unittest.main()
