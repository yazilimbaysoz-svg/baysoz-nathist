"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

import math

import pytest

from baysoz_nathist.errors import NathistInputError
from baysoz_nathist.model import parse_document


def test_parse_valid_document(load_fixture):
    document = parse_document(load_fixture("valid_native.json"))
    assert len(document.series) == 1
    assert document.series[0].name == "http_request_duration_seconds"
    assert document.bucket_layout == (1.0, 2.0, 4.0, 8.0)
    sample = document.series[0].samples[0]
    assert sample.native is not None
    assert sample.native.count == 60
    assert sample.native.buckets[1].upper == 4.0


def test_top_level_list_is_accepted(load_fixture):
    document = parse_document(load_fixture("valid_native.json")["series"])
    assert len(document.series) == 1


def test_unsupported_format_is_rejected():
    with pytest.raises(NathistInputError) as excinfo:
        parse_document({"format": "other/v9", "series": []})
    assert "unsupported format" in excinfo.value.message


def test_missing_series_is_rejected():
    with pytest.raises(NathistInputError):
        parse_document({"format": "baysoz.nathist/v1"})


def test_bucket_object_and_classic_inf(write_doc):
    payload = {
        "series": [
            {
                "name": "x",
                "samples": [
                    {
                        "native": {
                            "schema": 0,
                            "count": 3,
                            "buckets": [{"lower": 1.0, "upper": 2.0, "count": 3}],
                        },
                        "classic": {
                            "count": 3,
                            "buckets": [{"le": "+Inf", "count": 3}],
                        },
                    }
                ],
            }
        ]
    }
    document = parse_document(payload)
    sample = document.series[0].samples[0]
    assert sample.native.buckets[0].count == 3
    assert math.isinf(sample.classic.buckets[0].le)


def test_missing_count_is_rejected():
    with pytest.raises(NathistInputError):
        parse_document(
            {
                "series": [
                    {
                        "name": "x",
                        "samples": [
                            {"native": {"schema": 0, "buckets": []}},
                        ],
                    }
                ]
            }
        )


def test_fractional_count_is_rejected():
    with pytest.raises(NathistInputError):
        parse_document(
            {
                "series": [
                    {
                        "name": "x",
                        "samples": [
                            {"native": {"schema": 0, "count": 1.5, "buckets": []}},
                        ],
                    }
                ]
            }
        )
