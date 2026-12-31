import copy
import unittest
from typing import Any

from check_compose import problems

GOOD: dict[str, Any] = {
    "name": "enclave-dev",
    "services": {
        "api": {"build": {"context": "."}, "environment": {"ENCLAVE_ENV": "dev"}},
        "postgres": {
            "image": "postgres:18.7@sha256:" + "a" * 64,
            "environment": {"POSTGRES_PASSWORD_FILE": "/run/secrets/postgres_password"},
            "ports": [{"host_ip": "127.0.0.1", "target": 5432, "published": "5434"}],
        },
    },
}


class Problems(unittest.TestCase):
    def only_problem(self, change: dict[str, Any], service: str | None = None) -> str:
        config = copy.deepcopy(GOOD)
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


if __name__ == "__main__":
    unittest.main()
