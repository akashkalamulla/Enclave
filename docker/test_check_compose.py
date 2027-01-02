import copy
import unittest
from typing import Any

from check_compose import problems

GOOD: dict[str, Any] = {
    "name": "enclave-dev",
    "services": {
        "api": {
            "build": {"context": "."},
            "environment": {"PUBLIC_ORIGIN": "http://localhost:5173"},
            "secrets": [
                {"source": "db_app_url", "target": "/run/secrets/db_app_url"},
                {"source": "server_master_key"},
                {"source": "redis_url"},
            ],
        },
        "web": {
            "build": {"context": "."},
            "ports": [{"host_ip": "127.0.0.1", "target": 5173, "published": "5173"}],
        },
        "worker": {
            "build": {"context": "."},
            "restart": "on-failure",
            "secrets": [{"source": name} for name in ("db_app_url", "redis_url", "smtp_url")],
        },
        "redis": {"image": "redis:8.12@sha256:" + "a" * 64, "secrets": [{"source": "redis_url"}]},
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
            text = self.only_problem({"environment": {name: "geheim"}}, "migrate")
            self.assertIn(f"migrate: {name}", text)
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
            for service in ("migrate", "postgres", "db-roles", "worker"):
                text = self.only_problem({"secrets": [{"source": "server_master_key"}]}, service, project)
                self.assertIn(f"{service}: it gets the secret server_master_key", text)

    def test_only_the_worker_can_send_emails(self) -> None:
        for project in ("enclave-dev", "enclave-check"):
            for service in ("api", "web", "migrate", "redis"):
                text = self.only_problem({"secrets": [{"source": "smtp_url"}]}, service, project)
                self.assertIn(f"{service}: it gets the secret smtp_url", text)

    def test_the_password_of_redis_is_only_for_who_needs_redis(self) -> None:
        for service in ("web", "migrate", "postgres", "db-roles"):
            text = self.only_problem({"secrets": [{"source": "redis_url"}]}, service)
            self.assertIn(f"{service}: it gets the secret redis_url", text)

    def test_a_secret_without_a_rule(self) -> None:
        text = self.only_problem({"secrets": [{"source": "brand_new"}]}, "web")
        self.assertIn("web: it gets the secret brand_new, and no rule says who may have it", text)

    def test_while_building_the_tests_in_api_need_that_key(self) -> None:
        config = copy.deepcopy(GOOD)
        config["services"]["api"]["secrets"].append({"source": "db_migrate_url"})
        self.assertEqual(problems(config), [])

    def test_a_secret_under_another_name_is_still_the_same_secret(self) -> None:
        secret = {"source": "postgres_password", "target": "/run/secrets/something"}
        self.assertIn("postgres_password", self.only_problem({"secrets": [secret]}, "api"))

    def test_the_address_of_the_page_has_the_port_where_the_page_is_open(self) -> None:
        for wrong in ("http://localhost:5174", "http://localhost", "https://localhost"):
            text = self.only_problem({"environment": {"PUBLIC_ORIGIN": wrong}}, "api")
            self.assertIn("api: PUBLIC_ORIGIN", text)
            self.assertIn("5173", text)
        self.assertIn("api: PUBLIC_ORIGIN", self.only_problem({"environment": {}}, "api"))

    def test_in_the_real_build_caddy_shows_the_page(self) -> None:
        config = copy.deepcopy(GOOD) | {"name": "enclave-check"}
        config["services"]["caddy"] = config["services"].pop("web")
        self.assertEqual(problems(config), [])
        config["services"]["caddy"]["ports"][0]["published"] = "8090"
        [problem] = problems(config)
        self.assertIn("8090", problem)

    def test_nobody_reaches_the_server_past_caddy(self) -> None:
        port = {"host_ip": "127.0.0.1", "target": 8000, "published": "8000"}
        for project in ("enclave-dev", "enclave-check"):
            self.assertIn("api: it has an open port", self.only_problem({"ports": [port]}, "api", project))

    def test_docker_must_start_a_dead_worker_again(self) -> None:
        for change in ({"restart": "no"}, {"restart": "always"}, {"restart": None}):
            self.assertIn("worker: it needs restart: on-failure", self.only_problem(change, "worker"))

    def test_the_real_build_has_no_test_database(self) -> None:
        change = {"environment": {"ENCLAVE_TEST_DB": "yes"}}
        self.assertIn("db-roles: ENCLAVE_TEST_DB", self.only_problem(change, "db-roles", "enclave-check"))


if __name__ == "__main__":
    unittest.main()
