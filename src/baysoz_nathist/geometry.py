"""Geometry and invariant validation for native and classic histograms.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import math

from .model import ClassicHistogram, NativeHistogram
from .rules import Finding, finding

SCHEMA_MIN = -4
SCHEMA_MAX = 8
GROWTH_REL_TOL = 1e-6
BOUND_EPSILON = 1e-12


def growth_factor(schema: int) -> float:
    """Return the exponential growth factor for a Prometheus native schema."""
    return 2.0 ** (2.0 ** (-schema))


def _label(series: str, sample: int) -> str:
    if series:
        return f"{series}[{sample}]"
    return f"sample[{sample}]"


def validate_native(
    hist: NativeHistogram,
    *,
    series: str,
    sample: int,
    path: str,
) -> list[Finding]:
    findings: list[Finding] = []
    label = _label(series, sample)

    schema_valid = SCHEMA_MIN <= hist.schema <= SCHEMA_MAX
    if not schema_valid:
        findings.append(
            finding(
                "NATHIST001",
                f"{label}: schema {hist.schema} is outside [{SCHEMA_MIN}, {SCHEMA_MAX}]",
                series=series,
                sample=sample,
                path=f"{path}.schema",
                schema=hist.schema,
            )
        )

    if not math.isfinite(hist.zero_threshold) or hist.zero_threshold < 0:
        findings.append(
            finding(
                "NATHIST002",
                f"{label}: zero_threshold {hist.zero_threshold!r} must be finite and >= 0",
                series=series,
                sample=sample,
                path=f"{path}.zero_threshold",
                zero_threshold=hist.zero_threshold,
            )
        )

    if hist.count < 0:
        findings.append(
            finding(
                "NATHIST003",
                f"{label}: total count {hist.count} is negative",
                series=series,
                sample=sample,
                path=f"{path}.count",
                count=hist.count,
            )
        )
    if hist.zero_count < 0:
        findings.append(
            finding(
                "NATHIST003",
                f"{label}: zero_count {hist.zero_count} is negative",
                series=series,
                sample=sample,
                path=f"{path}.zero_count",
                count=hist.zero_count,
            )
        )

    previous: tuple[float, float] | None = None
    seen_lower: set[float] = set()
    bucket_total = 0
    for index, bucket in enumerate(hist.buckets):
        bucket_path = f"{path}.buckets[{index}]"
        label_bucket = f"{label} bucket[{index}]"
        if bucket.count < 0:
            findings.append(
                finding(
                    "NATHIST003",
                    f"{label_bucket}: count {bucket.count} is negative",
                    series=series,
                    sample=sample,
                    path=f"{bucket_path}.count",
                    count=bucket.count,
                )
            )
        bucket_total += bucket.count

        if (
            not math.isfinite(bucket.lower)
            or not math.isfinite(bucket.upper)
            or bucket.lower >= bucket.upper
        ):
            findings.append(
                finding(
                    "NATHIST004",
                    f"{label_bucket}: invalid bounds [{bucket.lower!r}, {bucket.upper!r}]",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                    lower=bucket.lower,
                    upper=bucket.upper,
                )
            )
            previous = (bucket.lower, bucket.upper)
            continue

        if bucket.lower in seen_lower:
            findings.append(
                finding(
                    "NATHIST005",
                    f"{label_bucket}: duplicate lower boundary {bucket.lower!r}",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                    lower=bucket.lower,
                )
            )
        seen_lower.add(bucket.lower)

        if previous is not None:
            previous_lower, previous_upper = previous
            if bucket.lower < previous_lower:
                findings.append(
                    finding(
                        "NATHIST005",
                        f"{label_bucket}: buckets are not sorted by lower bound",
                        series=series,
                        sample=sample,
                        path=bucket_path,
                    )
                )
            elif bucket.lower < previous_upper - BOUND_EPSILON:
                findings.append(
                    finding(
                        "NATHIST005",
                        f"{label_bucket}: overlaps previous bucket at {bucket.lower!r}",
                        series=series,
                        sample=sample,
                        path=bucket_path,
                    )
                )
        previous = (bucket.lower, bucket.upper)

        zero_threshold = abs(hist.zero_threshold)
        if bucket.upper > -zero_threshold and bucket.lower < zero_threshold:
            findings.append(
                finding(
                    "NATHIST008",
                    f"{label_bucket}: overlaps zero bucket [-{zero_threshold}, {zero_threshold}]",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                    lower=bucket.lower,
                    upper=bucket.upper,
                    zero_threshold=zero_threshold,
                )
            )

        if schema_valid:
            expected = growth_factor(hist.schema)
            measured = (
                bucket.upper / bucket.lower
                if bucket.lower > 0
                else bucket.lower / bucket.upper
            )
            if not math.isclose(measured, expected, rel_tol=GROWTH_REL_TOL):
                findings.append(
                    finding(
                        "NATHIST006",
                        (
                            f"{label_bucket}: growth {measured:.12g} != expected "
                            f"{expected:.12g} for schema {hist.schema}"
                        ),
                        series=series,
                        sample=sample,
                        path=bucket_path,
                        measured=measured,
                        expected=expected,
                        schema=hist.schema,
                    )
                )

    if bucket_total + hist.zero_count != hist.count:
        findings.append(
            finding(
                "NATHIST007",
                (
                    f"{label}: zero_count {hist.zero_count} + bucket counts {bucket_total} "
                    f"!= total count {hist.count}"
                ),
                series=series,
                sample=sample,
                path=path,
                zero_count=hist.zero_count,
                bucket_count=bucket_total,
                count=hist.count,
            )
        )
    return findings


def validate_classic(
    hist: ClassicHistogram,
    *,
    series: str,
    sample: int,
    path: str,
) -> list[Finding]:
    findings: list[Finding] = []
    label = _label(series, sample)
    if hist.count < 0:
        findings.append(
            finding(
                "NATHIST003",
                f"{label}: total count {hist.count} is negative",
                series=series,
                sample=sample,
                path=f"{path}.count",
                count=hist.count,
            )
        )

    previous_le: float | None = None
    previous_count: int | None = None
    seen_le: set[float] = set()
    saw_inf = False
    for index, bucket in enumerate(hist.buckets):
        bucket_path = f"{path}.buckets[{index}]"
        label_bucket = f"{label} classic bucket[{index}]"
        if math.isnan(bucket.le) or (math.isinf(bucket.le) and bucket.le < 0) or bucket.le < 0:
            findings.append(
                finding(
                    "NATHIST011",
                    f"{label_bucket}: invalid le {bucket.le!r}",
                    series=series,
                    sample=sample,
                    path=f"{bucket_path}.le",
                    le=bucket.le,
                )
            )
        if bucket.count < 0:
            findings.append(
                finding(
                    "NATHIST003",
                    f"{label_bucket}: count {bucket.count} is negative",
                    series=series,
                    sample=sample,
                    path=f"{bucket_path}.count",
                    count=bucket.count,
                )
            )
        if bucket.le in seen_le:
            findings.append(
                finding(
                    "NATHIST009",
                    f"{label_bucket}: duplicate le {bucket.le!r}",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                    le=bucket.le,
                )
            )
        seen_le.add(bucket.le)

        if saw_inf:
            findings.append(
                finding(
                    "NATHIST009",
                    f"{label_bucket}: bucket appears after +Inf",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                )
            )
        if math.isinf(bucket.le):
            saw_inf = True

        if previous_le is not None and bucket.le <= previous_le:
            findings.append(
                finding(
                    "NATHIST009",
                    f"{label_bucket}: le {bucket.le!r} is not greater than {previous_le!r}",
                    series=series,
                    sample=sample,
                    path=bucket_path,
                    previous_le=previous_le,
                    le=bucket.le,
                )
            )
        if previous_count is not None and bucket.count < previous_count:
            findings.append(
                finding(
                    "NATHIST009",
                    f"{label_bucket}: cumulative count {bucket.count} < previous {previous_count}",
                    series=series,
                    sample=sample,
                    path=f"{bucket_path}.count",
                    previous_count=previous_count,
                    count=bucket.count,
                )
            )
        if bucket.count > hist.count:
            findings.append(
                finding(
                    "NATHIST010",
                    f"{label_bucket}: cumulative count {bucket.count} exceeds total {hist.count}",
                    series=series,
                    sample=sample,
                    path=f"{bucket_path}.count",
                    count=bucket.count,
                    total=hist.count,
                )
            )
        previous_le = bucket.le
        previous_count = bucket.count

    inf_buckets = [bucket for bucket in hist.buckets if math.isinf(bucket.le)]
    for bucket in inf_buckets:
        if bucket.count != hist.count:
            findings.append(
                finding(
                    "NATHIST010",
                    f"{label}: +Inf bucket {bucket.count} != total count {hist.count}",
                    series=series,
                    sample=sample,
                    path=f"{path}.buckets",
                    inf_count=bucket.count,
                    count=hist.count,
                )
            )
    return findings
