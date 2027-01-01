import copy
import unittest
from typing import Any

from check_compose import problems

GOOD: dict[str, Any] = {
    "name": "enclave-dev",
    "services": {
        "api": {
            "build": {"context": "."},
            "environment": {"ENCLAVE_ENV": "dev"},
            "secrets": [
                {"source": "db_app_url", "target": "/run/secrets/db_app_url"},
                {"source": "server_master_key"},
            ],
        },
        "db-roles": {
            "image": "postgres:18.7@sha256:" + "a" * 64,
            "secrets": [{"source": name} for name in ("postgres_password", "db_app_url", "db_migrate_url")],
        },
        "migrate": {"build": {"context": "."}, "secrets": [{"source": "db_migrate_url"}]},
        "postgres": {
            "secrets": [{"source": "postgres_password"}],
            "image": "postgres:18.7@sha256:" + "a" * 64,
            "environment": {"POSTGRES_PASSWORD_FILE": "/run/secrets/postgres_password"},
            "ports": [{"host_ip": "127.0.0.1", "target": 5432, "published": "5434"}],
        },
    },
}


class Problems(unittest.TestCase):
    def only_problem(self, change: dict[str, Any], service: str | None = None, name: str = "enclave-dev") -> str:
        config = copy.deepcopy(GOOD) | {"name": name}
        (config["services"][service] if service else config).update(change)
        found = problems(config)
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_good_files_have_none(self) -> None:
        self.assertEqual(problems(GOOD), [])
        self.assertEqual(problems(GOOD | {"name": "enclave-check"}), [])

    def test_the_name_of_the_real_enclave(self) -> None:
        self.assertIn("'enclave'", self.only_problem({"name": "enclave"}))

    def test_a_port_that_other_devices_can_reach(self) -> None:
        for port in ({"target": 5432, "published": "5434"}, {"host_ip": "0.0.0.0", "target": 5432, "published": "5434"}):
            self.assertIn("postgres: port 5434", self.only_problem({"ports": [port]}, "postgres"))

    def test_an_image_without_a_fingerprint(self) -> None:
        self.assertIn("postgres: the image", self.only_problem({"image": "postgres:18.7"}, "postgres"))

    def test_a_secret_in_an_environment_variable(self) -> None:
        for name in ("POSTGRES_PASSWORD", "MASTER_SECRET", "GITHUB_TOKEN", "server_master_key"):
            text = self.only_problem({"environment": {name: "geheim"}}, "api")
            self.assertIn(f"api: {name}", text)
            self.assertNotIn("geheim", text)

    def test_the_admin_password_is_only_for_the_database_and_its_helper(self) -> None:
        for project in ("enclave-dev", "enclave-check"):
            text = self.only_problem({"secrets": [{"source": "postgres_password"}]}, "api", project)
            self.assertIn("api: it gets the secret postgres_password", text)

    def test_the_real_build_never_gives_the_server_the_key_that_changes_tables(self) -> None:
        change = {"secrets": [{"source": "db_app_url"}, {"source": "db_migrate_url"}]}
        text = self.only_problem(change, "api", "enclave-check")
        self.assertIn("api: it gets the secret db_migrate_url", text)

    def test_only_the_server_gets_its_key(self) -> None:
        for project in ("enclave-dev", "enclave-check"):
            for service in ("migrate", "postgres", "db-roles"):
                text = self.only_problem({"secrets": [{"source": "server_master_key"}]}, service, project)
                self.assertIn(f"{service}: it gets the secret server_master_key", text)

    def test_while_building_the_tests_in_api_need_that_key(self) -> None:
        config = copy.deepcopy(GOOD)
        config["services"]["api"]["secrets"].append({"source": "db_migrate_url"})
        self.assertEqual(problems(config), [])

    def test_a_secret_under_another_name_is_still_the_same_secret(self) -> None:
        secret = {"source": "postgres_password", "target": "/run/secrets/something"}
        self.assertIn("postgres_password", self.only_problem({"secrets": [secret]}, "api"))

    def test_the_real_build_has_no_test_database(self) -> None:
        change = {"environment": {"ENCLAVE_TEST_DB": "yes"}}
        self.assertIn("db-roles: ENCLAVE_TEST_DB", self.only_problem(change, "db-roles", "enclave-check"))


if __name__ == "__main__":
    unittest.main()
