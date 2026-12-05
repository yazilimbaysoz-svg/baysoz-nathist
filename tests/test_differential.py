"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

from baysoz_nathist.model import parse_document
from baysoz_nathist.validate import validate_document

from helpers import native_sample


def _codes(findings):
    return {finding.code for finding in findings}


def test_dual_valid_has_no_findings(load_fixture):
    document = parse_document(load_fixture("dual_valid.json"))
    assert validate_document(document) == []


def test_count_mismatch(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        **native_sample([[1.0, 2.0, 10], [2.0, 4.0, 20], [4.0, 8.0, 30]]),
                        "classic": {
                            "count": 59,
                            "sum": 255.0,
                            "buckets": [["+Inf", 59]],
                        },
                    }
                ],
            }
        ]
    }
    document = parse_document(payload)
    assert "NATHIST101" in _codes(validate_document(document))


def test_sum_mismatch(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        **native_sample([[1.0, 2.0, 10], [2.0, 4.0, 20], [4.0, 8.0, 30]]),
                        "classic": {
                            "count": 60,
                            "sum": 999.0,
                            "buckets": [
                                [1.0, 0],
                                [2.0, 10],
                                [4.0, 30],
                                [8.0, 60],
                                ["+Inf", 60],
                            ],
                        },
                    }
                ],
            }
        ]
    }
    document = parse_document(payload)
    assert "NATHIST102" in _codes(validate_document(document))


def test_fabricated_inf(load_fixture):
    document = parse_document(load_fixture("fabricated_inf.json"))
    codes = _codes(validate_document(document))
    assert "NATHIST103" in codes


def test_distribution_drift_is_warning(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        **native_sample([[1.0, 2.0, 10], [2.0, 4.0, 20], [4.0, 8.0, 30]]),
                        "classic": {
                            "count": 60,
                            "sum": 255.0,
                            "buckets": [
                                [1.0, 0],
                                [2.0, 10],
                                [4.0, 20],
                                [8.0, 60],
                                ["+Inf", 60],
                            ],
                        },
                    }
                ],
            }
        ]
    }
    document = parse_document(payload)
    findings = validate_document(document)
    drift = [finding for finding in findings if finding.code == "NATHIST104"]
    assert len(drift) == 1
    assert drift[0].severity == "warning"
