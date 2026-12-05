"""Deterministic SARIF 2.1.0 rendering for CI security and quality gates.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from typing import Any

from .rules import ATTRIBUTION, REPOSITORY, RULES, Finding, sort_findings

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"


def _rule_descriptor(code: str, index: int) -> dict[str, Any]:
    rule = RULES[code]
    return {
        "id": rule.code,
        "name": rule.name,
        "shortDescription": {"text": rule.short_description},
        "fullDescription": {"text": rule.full_description},
        "helpUri": f"{REPOSITORY}/blob/main/docs/MARKET_RESEARCH.md#7-rules-and-rationale",
        "defaultConfiguration": {"level": rule.severity},
        "properties": {
            "tags": list(rule.tags),
            "attribution": ATTRIBUTION,
            "ruleIndex": index,
        },
    }


def _location(source_uri: str, finding: Finding) -> list[dict[str, Any]]:
    properties: dict[str, Any] = {"path": finding.path}
    if finding.series:
        properties["series"] = finding.series
    if finding.sample is not None:
        properties["sample"] = finding.sample
    if finding.details:
        properties["details"] = finding.details
    return [
        {
            "physicalLocation": {
                "artifactLocation": {"uri": source_uri},
                "region": {"startLine": 1, "startColumn": 1},
            },
            "properties": properties,
        }
    ]


def build_sarif(
    findings: list[Finding],
    *,
    source_uri: str,
    tool_version: str,
) -> dict[str, Any]:
    ordered = sort_findings(findings)
    used_codes: list[str] = []
    for finding in ordered:
        if finding.code not in used_codes:
            used_codes.append(finding.code)
    rule_index = {code: index for index, code in enumerate(sorted(used_codes))}
    descriptors = [_rule_descriptor(code, rule_index[code]) for code in sorted(used_codes)]
    results: list[dict[str, Any]] = []
    for finding in ordered:
        results.append(
            {
                "ruleId": finding.code,
                "ruleIndex": rule_index[finding.code],
                "level": finding.severity,
                "message": {"text": finding.message},
                "locations": _location(source_uri, finding),
                "partialFingerprints": {
                    "baysoz/v1": f"{finding.code}:{finding.series}:{finding.sample}:{finding.path}"
                },
                "properties": {
                    "attribution": ATTRIBUTION,
                    "details": finding.details,
                },
            }
        )
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-nathist",
                        "version": tool_version,
                        "informationUri": REPOSITORY,
                        "rules": descriptors,
                        "properties": {"attribution": ATTRIBUTION},
                    }
                },
                "invocations": [
                    {
                        "executionSuccessful": not any(
                            finding.severity == "error" for finding in ordered
                        ),
                        "properties": {"attribution": ATTRIBUTION},
                    }
                ],
                "automationDetails": {"id": "baysoz-nathist/ci"},
                "results": results,
                "properties": {
                    "attribution": ATTRIBUTION,
                    "organization": "Baysöz Labs",
                },
            }
        ],
    }
