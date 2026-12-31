import tempfile
import unittest
from pathlib import Path

from dev_secrets import make_missing


class MakeMissing(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "postgres_password"

    def test_a_missing_file_is_made_and_only_its_name_is_shown(self) -> None:
        self.assertEqual(make_missing(self.folder), ["made postgres_password"])
        value = self.file.read_text()
        self.assertGreaterEqual(len(value), 40)
        self.assertEqual(value, value.strip())

    def test_two_folders_get_different_secrets(self) -> None:
        make_missing(self.folder)
        with tempfile.TemporaryDirectory() as other:
            make_missing(Path(other))
            self.assertNotEqual(self.file.read_text(), (Path(other) / "postgres_password").read_text())

    def test_a_file_that_is_there_never_changes(self) -> None:
        self.file.write_text("mine")
        self.assertEqual(make_missing(self.folder), ["kept postgres_password"])
        self.assertEqual(self.file.read_text(), "mine")

    def test_the_empty_folder_that_docker_makes_for_a_missing_file_is_replaced(self) -> None:
        self.file.mkdir()
        self.assertEqual(make_missing(self.folder), ["made postgres_password"])
        self.assertTrue(self.file.is_file())

    def test_a_folder_with_something_in_it_is_never_deleted(self) -> None:
        self.file.mkdir()
        (self.file / "note").write_text("mine")
        with self.assertRaises(OSError):
            make_missing(self.folder)
        self.assertEqual((self.file / "note").read_text(), "mine")

    def test_the_database_can_read_it_as_its_own_user(self) -> None:
        make_missing(self.folder)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o644)


if __name__ == "__main__":
    unittest.main()
