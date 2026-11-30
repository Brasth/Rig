"""Generated-input properties of file-scope and check-cwd normalization."""
import os
import tempfile
import unittest
from pathlib import Path

import property_support as support
import change_evidence as evidence

PARTS = ("app.py", "lib", "util.py", "deep", "core.py", "tests", "test_app.py", "notes [draft].txt",
         "new.py", ".", "..", "", ".git", ".GIT", ".rig", "config", "*", "a?.py", "[x]", "escape",
         "outside.txt", "file-link", "loop", "n" * 300, "a\0b", "https://example.invalid", " ", "~")
OTHER = (None, 0, 1.5, True, b"app.py", ["app.py"], {"path": "app.py"})


def candidate(rng, root):
    if rng.random() < 0.05:
        return rng.choice(OTHER)
    text = "/".join(rng.choice(PARTS) for _ in range(rng.randint(1, 4)))
    roll = rng.random()
    if roll < 0.1:
        return str(root / text)
    if roll < 0.15:
        return "/" + text
    return text


class ScopeProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        base = Path(cls.temporary.name).resolve()
        cls.repo = support.make_repo(base / "repo")
        (base / "outside.txt").write_text("outside\n")
        os.symlink(base, cls.repo / "escape")
        os.symlink(base / "outside.txt", cls.repo / "file-link")
        os.symlink("loop", cls.repo / "loop")
        cls.before = support.tree(cls.repo)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def attempt(self, label, call, *arguments):
        try:
            return call(self.repo, *arguments)
        except evidence.EvidenceError:
            return None
        except Exception as error:  # the property: only EvidenceError escapes
            self.fail(f"{label} {arguments!r}: unexpected {type(error).__name__}: {error}")

    def test_file_scopes_are_refused_or_stay_inside_the_repository(self):
        accepted = 0
        for label, rng in support.cases(5 * support.CASES):
            files = [candidate(rng, self.repo) for _ in range(rng.randint(0, 4))]
            with self.subTest(label):
                result = self.attempt(label, evidence.normalize_files, files)
                if result is None:
                    continue
                accepted += 1
                self.assertTrue(result, label)
                self.assertEqual(result, sorted(set(result)), label)
                for name in result:
                    path = Path(name)
                    self.assertFalse(path.is_absolute(), f"{label} {name!r}")
                    self.assertNotIn("..", path.parts, f"{label} {name!r}")
                    self.assertNotEqual(path.parts[0], ".git", f"{label} {name!r}")
                    # Ancestors are resolved; a leaf symlink is itself the subject.
                    parent = (self.repo / path).parent.resolve()
                    self.assertTrue(parent.is_relative_to(self.repo), f"{label} {name!r}")
                    self.assertFalse((self.repo / path).is_dir() and not (self.repo / path).is_symlink(),
                                     f"{label} {name!r}")
                self.assertEqual(self.attempt(label, evidence.normalize_files, result), result, label)
        self.assertGreater(accepted, support.CASES // 20, "generator rarely produces accepted scopes")
        self.assertEqual(support.tree(self.repo), self.before, "normalization wrote to the repository")

    def test_check_cwd_is_refused_or_an_existing_inside_directory(self):
        accepted = 0
        for label, rng in support.cases(5 * support.CASES):
            cwd = candidate(rng, self.repo)
            with self.subTest(label):
                result = self.attempt(label, evidence.normalize_cwd, cwd)
                if result is None:
                    continue
                accepted += 1
                path = Path(result)
                self.assertFalse(path.is_absolute(), f"{label} {cwd!r}")
                self.assertNotIn("..", path.parts, f"{label} {cwd!r}")
                self.assertNotEqual(path.parts[:1], (".git",), f"{label} {cwd!r}")
                resolved = (self.repo / path).resolve()
                self.assertTrue(resolved.is_dir() and resolved.is_relative_to(self.repo), f"{label} {cwd!r}")
                self.assertEqual(self.attempt(label, evidence.normalize_cwd, result), result, label)
        self.assertGreater(accepted, support.CASES // 20, "generator rarely produces accepted directories")


if __name__ == "__main__":
    unittest.main()
