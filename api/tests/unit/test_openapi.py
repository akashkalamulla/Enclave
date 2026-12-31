import json

import pytest
import save_routes


def test_the_saved_list_of_all_routes_is_up_to_date() -> None:
    if save_routes.FILE.read_text(encoding="utf-8") != save_routes.all_routes():
        # Not an assert: it would print the whole file
        pytest.fail("api/openapi.json is old. Run: docker compose exec api python tests/save_routes.py")


def test_the_list_names_the_bad_answer_of_the_health_check_too() -> None:
    answers = json.loads(save_routes.all_routes())["paths"]["/api/v1/healthz"]["get"]["responses"]
    assert answers.keys() == {"200", "503"}
