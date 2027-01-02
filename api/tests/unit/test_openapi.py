import json
from collections.abc import Iterator
from typing import Any

import pytest
import save_routes

LIST: dict[str, Any] = json.loads(save_routes.all_routes())
ROUTES: dict[str, dict[str, Any]] = {
    f"{method.upper()} {path}": route
    for path, methods in LIST["paths"].items()
    for method, route in methods.items()
}


def test_the_saved_list_of_all_routes_is_up_to_date() -> None:
    if save_routes.FILE.read_text(encoding="utf-8") != save_routes.all_routes():
        # Not an assert: it would print the whole file
        pytest.fail("api/openapi.json is old. Run: docker compose exec api python tests/save_routes.py")


def test_the_list_names_the_bad_answer_of_the_health_check_too() -> None:
    assert ROUTES["GET /api/v1/healthz"]["responses"].keys() == {"200", "503"}


def test_wrong_input_has_our_shape_and_not_the_one_of_fastapi() -> None:
    assert "HTTPValidationError" not in json.dumps(LIST)
    for name, route in ROUTES.items():
        if "requestBody" in route or "parameters" in route:
            body = route["responses"]["422"]["content"]["application/json"]["schema"]
            assert body == {"$ref": "#/components/schemas/ErrorBody"}, name


def texts_in(schema: dict[str, Any], name: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every text inside of this shape, with the names of the fields that lead to it."""
    if reference := schema.get("$ref"):
        yield from texts_in(LIST["components"]["schemas"][reference.rsplit("/", 1)[1]], name)
    for field, inner in schema.get("properties", {}).items():
        yield from texts_in(inner, f"{name}.{field}")
    for inner in (*schema.get("anyOf", ()), *schema.get("allOf", ()), *schema.get("oneOf", ())):
        yield from texts_in(inner, name)
    for part in ("items", "additionalProperties"):
        if isinstance(inner := schema.get(part), dict):
            yield from texts_in(inner, f"{name}[]")
    if schema.get("type") == "string":
        yield name, schema


def test_everything_that_somebody_types_has_a_longest_length() -> None:
    # Otherwise one very long text keeps the server busy. Lists of fixed words, times and ids are short anyway
    short_anyway = {"uuid", "date", "date-time"}
    found = []
    for name, route in ROUTES.items():
        shapes = [one["schema"] for one in route.get("parameters", ())]
        if body := route.get("requestBody"):
            shapes += [one["schema"] for one in body["content"].values()]
        for place, text in (found_text for shape in shapes for found_text in texts_in(shape, name)):
            found.append(place)
            fixed = "enum" in text or "const" in text or text.get("format") in short_anyway
            assert fixed or "maxLength" in text, f"{place} can be as long as somebody likes"
    assert "POST /api/v1/setup.password" in found


def test_a_route_that_takes_a_body_also_says_that_it_can_be_too_long() -> None:
    for name, route in ROUTES.items():
        if "requestBody" in route:
            assert "413" in route["responses"], name
