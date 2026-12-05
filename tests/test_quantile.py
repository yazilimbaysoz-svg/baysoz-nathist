"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

import math

import pytest

from baysoz_nathist.model import parse_document
from baysoz_nathist.quantile import (
    bucket_resolution,
    classic_from_layout,
    classic_quantile,
    native_quantile,
    project_to_classic,
    quantile_fidelity,
)


def _hist(load_fixture):
    document = parse_document(load_fixture("valid_native.json"))
    return document.series[0].samples[0].native


def test_native_quantile_logarithmic_interpolation(load_fixture):
    hist = _hist(load_fixture)
    value = native_quantile(hist, 0.25)
    assert value == pytest.approx(2.0 * 2.0**0.25, rel=1e-12)


def test_classic_projection_is_exact(load_fixture):
    hist = _hist(load_fixture)
    projection = project_to_classic(hist, [1.0, 2.0, 4.0, 8.0])
    assert projection[:4] == [(1.0, 0.0), (2.0, 10.0), (4.0, 30.0), (8.0, 60.0)]
    assert math.isinf(projection[-1][0])
    assert projection[-1][1] == 60.0


def test_classic_quantile_linear(load_fixture):
    hist = _hist(load_fixture)
    projection = project_to_classic(hist, [1.0, 2.0, 4.0, 8.0])
    assert classic_quantile(projection, 0.25) == pytest.approx(2.5)


def test_quantile_fidelity_row(load_fixture):
    hist = _hist(load_fixture)
    row = quantile_fidelity(hist, [1.0, 2.0, 4.0, 8.0], [0.25])[0]
    assert row.native == pytest.approx(2.0 * 2.0**0.25)
    assert row.classic == pytest.approx(2.5)
    assert row.relative_delta == pytest.approx(0.051118, rel=1e-4)
    assert row.bucket_lower == 2.0
    assert row.bucket_upper == 4.0


def test_bucket_resolution(load_fixture):
    hist = _hist(load_fixture)
    lower, upper, relative = bucket_resolution(hist, 0.25)
    assert (lower, upper) == (2.0, 4.0)
    assert relative == pytest.approx(2.0 / 3.0)


def test_classic_from_layout_rounds_and_keeps_inf(load_fixture):
    hist = _hist(load_fixture)
    buckets = classic_from_layout(hist, [1.0, 2.0, 4.0, 8.0])
    assert [(bucket.le, bucket.count) for bucket in buckets] == [
        (1.0, 0),
        (2.0, 10),
        (4.0, 30),
        (8.0, 60),
        (math.inf, 60),
    ]


def test_empty_histogram_returns_nan(load_fixture):
    hist = _hist(load_fixture)
    empty = type(hist)(
        schema=0,
        zero_threshold=0.0,
        zero_count=0,
        count=0,
        sum=0.0,
        buckets=(),
    )
    assert math.isnan(native_quantile(empty, 0.5))
    assert math.isnan(classic_quantile([], 0.5))


def test_negative_bucket_interpolation(write_doc):
    document = parse_document(
        {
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
                                "sum": -1.0,
                                "buckets": [[-4.0, -2.0, 10], [-2.0, -1.0, 10]],
                            }
                        }
                    ],
                }
            ]
        }
    )
    hist = document.series[0].samples[0].native
    value = native_quantile(hist, 0.25)
    assert value == pytest.approx(-(4.0 * (2.0 / 4.0) ** 0.5))


def test_zero_bucket_interpolation(write_doc):
    document = parse_document(
        {
            "series": [
                {
                    "name": "x",
                    "samples": [
                        {
                            "native": {
                                "schema": 0,
                                "zero_threshold": 1.0,
                                "zero_count": 10,
                                "count": 10,
                                "sum": 0.0,
                                "buckets": [],
                            }
                        }
                    ],
                }
            ]
        }
    )
    hist = document.series[0].samples[0].native
    assert native_quantile(hist, 0.5) == pytest.approx(0.0)


def test_classic_quantile_in_plus_inf_bucket():
    buckets = [(1.0, 0), (2.0, 5), (math.inf, 10)]
    assert classic_quantile(buckets, 0.9) == pytest.approx(2.0)
