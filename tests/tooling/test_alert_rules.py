"""Alert rules only reference metrics the API really exposes; promtool runs the rule unit tests in CI."""

import re
from types import SimpleNamespace

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from portfolio_assistant.presentation.operations import router
from tests.support import ROOT
from tests.unit.test_private_observability import OPS_KEY, example

RULES = ROOT / "deploy/prometheus/alerts.yml"
TESTS = ROOT / "deploy/prometheus/alerts.test.yml"


def exposed_metrics():
    app = FastAPI()
    app.include_router(router)
    app.state.config = SimpleNamespace(ops_read_token=OPS_KEY)
    app.state.operations = SimpleNamespace(snapshot=example)
    app.state.ready = lambda: None
    app.state.observer = SimpleNamespace(dropped=0)
    text = (
        TestClient(app)
        .get("/internal/ops/v1/metrics", headers={"Authorization": "Bearer " + OPS_KEY})
        .text
    )
    return set(re.findall(r"^(assistant_[a-z0-9_]+)", text, re.MULTILINE))


def rules():
    return [
        rule for group in yaml.safe_load(RULES.read_text())["groups"] for rule in group["rules"]
    ]


def test_every_alert_expression_uses_an_exposed_metric():
    exposed = exposed_metrics()
    assert exposed  # the endpoint really produced metrics
    for rule in rules():
        used = set(re.findall(r"\bassistant_[a-z0-9_]+", rule["expr"]))
        assert used, rule["alert"]
        assert used <= exposed, (rule["alert"], used - exposed)


def test_alerts_are_unique_labelled_and_annotated():
    names = [rule["alert"] for rule in rules()]
    assert len(names) == len(set(names)) >= 6
    for rule in rules():
        assert rule["labels"]["severity"] in {"page", "ticket"}
        assert rule["annotations"]["summary"]
        assert (ROOT / rule["annotations"]["runbook"].split("#")[0]).is_file()
        assert rule["for"]


def test_every_alert_has_a_promtool_unit_test():
    tested = {
        case["alertname"]
        for group in yaml.safe_load(TESTS.read_text())["tests"]
        for case in group["alert_rule_test"]
    }
    assert {rule["alert"] for rule in rules()} <= tested
