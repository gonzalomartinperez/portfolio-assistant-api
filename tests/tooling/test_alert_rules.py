"""Alert rules only reference metrics the API really exposes; promtool runs the rule unit tests in CI."""

import re
from types import SimpleNamespace

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from portfolio_assistant.presentation.operations import router
from tests.support import ROOT
from tests.support_operations import OPS_KEY, example

RULES = ROOT / "deploy/prometheus/alerts.yml"
TESTS = ROOT / "deploy/prometheus/alerts.test.yml"


def exposed_text():
    app = FastAPI()
    app.include_router(router)
    app.state.config = SimpleNamespace(ops_read_token=OPS_KEY)
    app.state.operations = SimpleNamespace(snapshot=example)
    app.state.ready = lambda: None
    app.state.observer = SimpleNamespace(dropped=0)
    return (
        TestClient(app)
        .get("/internal/ops/v1/metrics", headers={"Authorization": "Bearer " + OPS_KEY})
        .text
    )


def exposed_metrics():
    return set(re.findall(r"^(assistant_[a-z0-9_]+)", exposed_text(), re.MULTILINE))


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


def test_label_selectors_use_exposed_label_values():
    text = exposed_text()
    for rule in rules():
        for name, label, value in re.findall(
            r'(assistant_[a-z0-9_]+)\{(\w+)="([^"]*)"\}', rule["expr"]
        ):
            assert f'{name}{{{label}="{value}"}}' in text, (rule["alert"], name, label, value)


def test_alerts_are_unique_labelled_and_annotated():
    names = [rule["alert"] for rule in rules()]
    assert len(names) == len(set(names)) >= 6
    for rule in rules():
        assert rule["labels"]["severity"] in {"page", "ticket"}
        assert rule["annotations"]["summary"]
        path, _, anchor = rule["annotations"]["runbook"].partition("#")
        document = (ROOT / path).read_text()
        headings = {
            re.sub(r"[^a-z0-9 -]", "", line.lstrip("# ").lower()).replace(" ", "-")
            for line in document.splitlines()
            if line.startswith("#")
        }
        assert anchor in headings, (rule["alert"], anchor)
        assert rule["for"]


def test_every_alert_has_a_promtool_unit_test():
    tested = {
        case["alertname"]
        for group in yaml.safe_load(TESTS.read_text())["tests"]
        for case in group["alert_rule_test"]
    }
    assert {rule["alert"] for rule in rules()} <= tested
