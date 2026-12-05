"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

import json

from baysoz_nathist.rules import finding
from baysoz_nathist.sarif import build_sarif


def test_empty_sarif_is_valid():
    payload = build_sarif([], source_uri="input.json", tool_version="0.1.0")
    assert payload["version"] == "2.1.0"
    assert payload["runs"][0]["tool"]["driver"]["name"] == "baysoz-nathist"
    assert payload["runs"][0]["results"] == []
    assert payload["runs"][0]["invocations"][0]["executionSuccessful"] is True
    json.dumps(payload)


def test_sarif_rules_results_and_attribution():
    findings = [
        finding("NATHIST007", "count mismatch", series="x", sample=0, path="$.x"),
        finding("NATHIST005", "overlap", series="x", sample=0, path="$.y"),
    ]
    payload = build_sarif(findings, source_uri="input.json", tool_version="0.1.0")
    run = payload["runs"][0]
    rules = [rule["id"] for rule in run["tool"]["driver"]["rules"]]
    assert rules == ["NATHIST005", "NATHIST007"]
    assert run["results"][0]["ruleId"] == "NATHIST005"
    assert run["results"][0]["level"] == "error"
    assert run["results"][0]["locations"][0]["physicalLocation"][
        "artifactLocation"
    ]["uri"] == "input.json"
    assert run["tool"]["driver"]["properties"]["attribution"].startswith("Baysöz Labs")
    assert run["invocations"][0]["executionSuccessful"] is False
    json.dumps(payload)


def test_sarif_is_deterministic():
    findings = [
        finding("NATHIST007", "b", series="y", sample=1),
        finding("NATHIST007", "a", series="x", sample=0),
    ]
    first = build_sarif(findings, source_uri="i.json", tool_version="0.1.0")
    second = build_sarif(list(reversed(findings)), source_uri="i.json", tool_version="0.1.0")
    assert first == second
