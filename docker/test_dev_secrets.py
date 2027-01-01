import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dev_secrets import make_missing

NAMES = ["postgres_password", "db_app_url", "db_migrate_url", "server_master_key", "redis_url", "smtp_url"]
ADDRESS = r"^postgresql\+asyncpg://%s:[A-Za-z0-9_-]{40,}@postgres:5432/enclave$"


class MakeMissing(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "postgres_password"

    def test_missing_files_are_made_and_only_their_names_are_shown(self) -> None:
        self.assertEqual(make_missing(self.folder), [f"made {name}" for name in NAMES])
        value = self.file.read_text()
        self.assertGreaterEqual(len(value), 40)
        self.assertEqual(value, value.strip())

    def test_each_role_gets_its_own_address_and_password(self) -> None:
        make_missing(self.folder)
        app = (self.folder / "db_app_url").read_text()
        migrate = (self.folder / "db_migrate_url").read_text()
        self.assertRegex(app, ADDRESS % "enclave_app")
        self.assertRegex(migrate, ADDRESS % "enclave_migrate")
        self.assertNotEqual(app.split(":")[2], migrate.split(":")[2])

    def test_the_key_of_the_server_has_32_bytes(self) -> None:
        make_missing(self.folder)
        self.assertEqual(len(base64.b64decode((self.folder / "server_master_key").read_text(), validate=True)), 32)

    def test_redis_gets_a_password_and_the_test_mailbox_needs_none(self) -> None:
        make_missing(self.folder)
        self.assertRegex((self.folder / "redis_url").read_text(), r"^redis://:[A-Za-z0-9_-]{40,}@redis:6379/0$")
        self.assertEqual((self.folder / "smtp_url").read_text(), "smtp://mailpit:1025")

    def test_two_folders_get_different_secrets(self) -> None:
        make_missing(self.folder)
        with tempfile.TemporaryDirectory() as other:
            make_missing(Path(other))
            # The address of the test mailbox is the same for everybody
            for name in set(NAMES) - {"smtp_url"}:
                self.assertNotEqual((self.folder / name).read_text(), (Path(other) / name).read_text())

    def test_a_file_that_is_there_never_changes(self) -> None:
        self.file.write_text("mine")
        self.assertIn("kept postgres_password", make_missing(self.folder))
        self.assertEqual(self.file.read_text(), "mine")

    def test_the_empty_folder_that_docker_makes_for_a_missing_file_is_replaced(self) -> None:
        self.file.mkdir()
        self.assertIn("made postgres_password", make_missing(self.folder))
        self.assertTrue(self.file.is_file())

    def test_a_folder_with_something_in_it_is_never_deleted(self) -> None:
        self.file.mkdir()
        (self.file / "note").write_text("mine")
        with self.assertRaises(OSError):
            make_missing(self.folder)
        self.assertEqual((self.file / "note").read_text(), "mine")

    def test_a_file_that_docker_still_holds_says_what_to_do(self) -> None:
        # Docker Desktop: a deleted file can be neither read nor written while a running container uses it
        with mock.patch.object(Path, "write_text", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(SystemExit, "secrets/postgres_password.*docker compose down"):
                make_missing(self.folder)
        make_missing(self.folder)
        with mock.patch.object(Path, "read_bytes", side_effect=OSError):
            with self.assertRaisesRegex(SystemExit, "secrets/postgres_password.*docker compose down"):
                make_missing(self.folder)

    def test_the_containers_can_read_them_without_admin_rights(self) -> None:
        make_missing(self.folder)
        for name in NAMES:
            self.assertEqual((self.folder / name).stat().st_mode & 0o777, 0o644)


if __name__ == "__main__":
    unittest.main()
