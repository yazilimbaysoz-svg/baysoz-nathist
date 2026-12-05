"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

from baysoz_nathist.model import parse_document
from baysoz_nathist.reset import (
    classify_series,
    merge_to_schema,
    reset_findings,
    summarize,
)


def test_scale_down_is_not_a_reset(load_fixture):
    document = parse_document(load_fixture("reset_scale_down.json"))
    transitions = classify_series(document.series[0])
    assert len(transitions) == 1
    transition = transitions[0]
    assert transition.classification == "scale_down_compatible"
    assert transition.false_reset_avoided is True
    assert reset_findings(transitions) == []
    assert summarize(transitions)["false_resets_avoided"] == 1


def test_true_reset_is_detected(load_fixture):
    document = parse_document(load_fixture("reset_true.json"))
    transitions = classify_series(document.series[0])
    assert transitions[0].classification == "true_reset"
    assert transitions[0].false_reset_avoided is False
    findings = reset_findings(transitions)
    assert len(findings) == 1
    assert findings[0].code == "NATHIST201"


def test_scale_up_is_compatible(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "timestamp": 1,
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 40,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 20], [2.0, 4.0, 20]],
                        },
                    },
                    {
                        "timestamp": 2,
                        "native": {
                            "schema": 1,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 40,
                            "sum": 1.0,
                            "buckets": [
                                [1.0, 1.4142135623730951, 8],
                                [1.4142135623730951, 2.0, 12],
                                [2.0, 2.8284271247461903, 9],
                                [2.8284271247461903, 4.0, 11],
                            ],
                        },
                    },
                ],
            }
        ]
    }
    document = parse_document(payload)
    transition = classify_series(document.series[0])[0]
    assert transition.classification == "scale_up_compatible"
    assert transition.false_reset_avoided is True


def test_monotonic_same_schema(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 20,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 10], [2.0, 4.0, 10]],
                        }
                    },
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 22,
                            "sum": 2.0,
                            "buckets": [[1.0, 2.0, 12], [2.0, 4.0, 10]],
                        }
                    },
                ],
            }
        ]
    }
    document = parse_document(payload)
    assert classify_series(document.series[0])[0].classification == "monotonic"


def test_total_decrease_is_true_reset(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 40,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 20], [2.0, 4.0, 20]],
                        }
                    },
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.0,
                            "zero_count": 0,
                            "count": 30,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 15], [2.0, 4.0, 15]],
                        }
                    },
                ],
            }
        ]
    }
    document = parse_document(payload)
    transition = classify_series(document.series[0])[0]
    assert transition.classification == "true_reset"
    assert transition.details["reason"] == "total_decreased"


def test_zero_threshold_change_is_ambiguous(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "native": {
                            "schema": 1,
                            "zero_threshold": 0.001,
                            "zero_count": 0,
                            "count": 20,
                            "sum": 1.0,
                            "buckets": [
                                [1.0, 1.4142135623730951, 10],
                                [1.4142135623730951, 2.0, 10],
                            ],
                        }
                    },
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 0.01,
                            "zero_count": 0,
                            "count": 20,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 20]],
                        }
                    },
                ],
            }
        ]
    }
    document = parse_document(payload)
    transition = classify_series(document.series[0])[0]
    assert transition.classification == "ambiguous_zero_threshold"


def test_merge_to_schema_keys(load_fixture):
    document = parse_document(load_fixture("reset_scale_down.json"))
    merged = merge_to_schema(document.series[0].samples[0].native, 0)
    assert merged[("pos", 0)] == 20
    assert merged[("pos", 1)] == 20


def test_zero_count_decrease_is_true_reset(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 1.0,
                            "zero_count": 10,
                            "count": 20,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 10]],
                        }
                    },
                    {
                        "native": {
                            "schema": 0,
                            "zero_threshold": 1.0,
                            "zero_count": 5,
                            "count": 20,
                            "sum": 1.0,
                            "buckets": [[1.0, 2.0, 15]],
                        }
                    },
                ],
            }
        ]
    }
    document = parse_document(payload)
    transition = classify_series(document.series[0])[0]
    assert transition.classification == "true_reset"
