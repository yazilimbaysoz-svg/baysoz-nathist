"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

from baysoz_nathist.geometry import growth_factor, validate_classic, validate_native
from baysoz_nathist.model import parse_document
from baysoz_nathist.validate import validate_document

from helpers import native_sample


def _codes(findings):
    return {finding.code for finding in findings}


def test_growth_factor_matches_schema():
    assert growth_factor(0) == 2.0
    assert growth_factor(1) == 2.0**0.5
    assert growth_factor(3) == 2.0**0.125


def test_valid_native_has_no_findings(load_fixture):
    document = parse_document(load_fixture("valid_native.json"))
    assert validate_document(document) == []


def test_invalid_fixture_exposes_geometry_failures(load_fixture):
    document = parse_document(load_fixture("invalid_native.json"))
    codes = _codes(validate_document(document))
    assert {"NATHIST005", "NATHIST006", "NATHIST007", "NATHIST008"} <= codes


def test_schema_out_of_range():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[1.0, 3.0, 4]], schema=9),
                    ],
                }
            ]
        }
    )
    assert "NATHIST001" in _codes(validate_document(document))


def test_negative_zero_threshold():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[1.0, 2.0, 4]], zero_threshold=-1.0),
                    ],
                }
            ]
        }
    )
    assert "NATHIST002" in _codes(validate_document(document))


def test_negative_bucket_count():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[1.0, 2.0, -1]], count=1),
                    ],
                }
            ]
        }
    )
    assert "NATHIST003" in _codes(validate_document(document))


def test_inverted_bounds():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[2.0, 1.0, 1]], count=1),
                    ],
                }
            ]
        }
    )
    assert "NATHIST004" in _codes(validate_document(document))


def test_count_invariant_mismatch():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[1.0, 2.0, 3]], count=5),
                    ],
                }
            ]
        }
    )
    assert "NATHIST007" in _codes(validate_document(document))


def test_classic_monotonic_and_inf_checks():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        {
                            "classic": {
                                "count": 10,
                                "buckets": [[1.0, 5], [2.0, 4], ["+Inf", 9]],
                            }
                        }
                    ],
                }
            ]
        }
    )
    findings = validate_classic(
        document.series[0].samples[0].classic,
        series="x",
        sample=0,
        path="$.x",
    )
    codes = _codes(findings)
    assert "NATHIST009" in codes
    assert "NATHIST010" in codes


def test_classic_duplicate_and_invalid_boundary():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        {
                            "classic": {
                                "count": 10,
                                "buckets": [[1.0, 2], [1.0, 4], [-2.0, 5], ["+Inf", 10]],
                            }
                        }
                    ],
                }
            ]
        }
    )
    findings = validate_classic(
        document.series[0].samples[0].classic,
        series="x",
        sample=0,
        path="$.x",
    )
    codes = _codes(findings)
    assert "NATHIST009" in codes
    assert "NATHIST011" in codes


def test_native_validate_direct_path():
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        native_sample([[1.0, 2.0, 4]]),
                    ],
                }
            ]
        }
    )
    findings = validate_native(
        document.series[0].samples[0].native,
        series="x",
        sample=0,
        path="$.x",
    )
    assert findings == []
