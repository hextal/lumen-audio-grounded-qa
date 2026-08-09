"""Guards against the hand-written spec drifting away from the real app.

openapi.yaml is authored by hand rather than generated, which keeps it readable
and dependency-free but means nothing stops it describing endpoints that no
longer exist (or missing ones that do). These tests close that gap.
"""

import os

import pytest
import yaml

import app as app_module

SPEC_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "openapi.yaml")

# GET / and GET /support serve the frontend build, not part of the JSON API.
UNDOCUMENTED_ROUTES = {"/", "/support", "/openapi.yaml", "/static/<path:filename>"}


@pytest.fixture(scope="module")
def spec():
    with open(SPEC_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_spec_is_valid_yaml_and_openapi_3(spec):
    assert spec["openapi"].startswith("3.")
    assert spec["info"]["title"]
    assert spec["paths"]


def test_documented_paths_and_methods_exist_on_the_app(spec):
    real = {
        (rule.rule, method.lower())
        for rule in app_module.app.url_map.iter_rules()
        for method in rule.methods
        if method not in {"HEAD", "OPTIONS"}
    }
    documented = {
        (path, method) for path, ops in spec["paths"].items() for method in ops
    }
    assert documented <= real, f"documented but not routed: {documented - real}"


def test_every_json_endpoint_is_documented(spec):
    real = {
        rule.rule
        for rule in app_module.app.url_map.iter_rules()
        if rule.rule not in UNDOCUMENTED_ROUTES
    }
    assert real <= set(spec["paths"]), f"routed but undocumented: {real - set(spec['paths'])}"


def test_ask_documents_every_status_the_endpoint_can_return(spec):
    # 200 grounded/refusal, 400 empty question, 429 rate limited, 502 upstream.
    assert set(spec["paths"]["/ask"]["post"]["responses"]) == {"200", "400", "429", "502"}


def test_refusal_contract_is_documented_as_empty_sources(spec):
    example = spec["paths"]["/ask"]["post"]["responses"]["200"]["content"][
        "application/json"
    ]["examples"]["refusal"]["value"]
    assert example["sources"] == []
    assert example["answer"]


def test_health_response_matches_the_real_shape(spec):
    documented = set(spec["components"]["schemas"]["Health"]["properties"])
    actual = set(app_module.app.test_client().get("/health").get_json())
    assert documented == actual
