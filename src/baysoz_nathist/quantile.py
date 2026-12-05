"""Native quantiles, classic projection, and quantile-fidelity arithmetic.

The native interpolation is logarithmic inside exponential buckets, matching
the intent of Prometheus native histograms. Classic interpolation is linear,
matching ``histogram_quantile`` for explicit ``le`` buckets.

Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TypeAlias

from .model import Bucket, ClassicBucket, ClassicHistogram, NativeHistogram

INF = math.inf
TINY = 1e-300
LeCount: TypeAlias = tuple[float, float]


@dataclass(frozen=True, slots=True)
class QuantileRow:
    quantile: float
    native: float | None
    classic: float | None
    absolute_delta: float | None
    relative_delta: float | None
    bucket_lower: float | None
    bucket_upper: float | None
    bucket_relative_width: float | None

    def as_dict(self) -> dict[str, float | None]:
        return {
            "quantile": self.quantile,
            "native": self.native,
            "classic": self.classic,
            "absolute_delta": self.absolute_delta,
            "relative_delta": self.relative_delta,
            "bucket_lower": self.bucket_lower,
            "bucket_upper": self.bucket_upper,
            "bucket_relative_width": self.bucket_relative_width,
        }


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


def _interpolate(lower: float, upper: float, fraction: float) -> float:
    fraction = _clamp01(fraction)
    if lower < 0.0 and upper <= 0.0:
        magnitude_lower = -lower
        magnitude_upper = -upper
        if magnitude_lower <= 0.0 or magnitude_upper <= 0.0:
            return lower + (upper - lower) * fraction
        return -(magnitude_lower * (magnitude_upper / magnitude_lower) ** fraction)
    if lower > 0.0 and upper > 0.0:
        return lower * (upper / lower) ** fraction
    return lower + (upper - lower) * fraction


def _split_buckets(hist: NativeHistogram) -> tuple[list[Bucket], list[Bucket]]:
    negative = sorted(
        (bucket for bucket in hist.buckets if bucket.upper <= 0.0),
        key=lambda bucket: bucket.lower,
    )
    positive = sorted(
        (bucket for bucket in hist.buckets if bucket.lower >= 0.0),
        key=lambda bucket: bucket.lower,
    )
    return negative, positive


def _bucket_at_rank(hist: NativeHistogram, rank: float) -> Bucket | None:
    if hist.count <= 0 or rank < 0:
        return None
    negative, positive = _split_buckets(hist)
    remaining = rank
    for bucket in negative:
        if bucket.count > 0 and remaining <= bucket.count:
            return bucket
        remaining -= max(0, bucket.count)
    if hist.zero_count > 0 and remaining <= hist.zero_count:
        return Bucket(-hist.zero_threshold, hist.zero_threshold, hist.zero_count)
    remaining -= max(0, hist.zero_count)
    for bucket in positive:
        if bucket.count > 0 and remaining <= bucket.count:
            return bucket
        remaining -= max(0, bucket.count)
    return None


def native_quantile(hist: NativeHistogram, quantile: float) -> float:
    """Estimate a quantile from a native histogram.

    Returns ``nan`` for empty histograms. Zero-bucket interpolation is linear;
    exponential bucket interpolation is logarithmic in magnitude.
    """
    q = _clamp01(quantile)
    if hist.count <= 0:
        return math.nan
    rank = q * hist.count
    negative, positive = _split_buckets(hist)

    remaining = rank
    for bucket in negative:
        if bucket.count <= 0:
            continue
        if remaining <= bucket.count:
            return _interpolate(bucket.lower, bucket.upper, remaining / bucket.count)
        remaining -= bucket.count

    if hist.zero_count > 0 and remaining <= hist.zero_count:
        fraction = remaining / hist.zero_count
        if hist.zero_threshold == 0.0:
            return 0.0
        return -hist.zero_threshold + fraction * (2.0 * hist.zero_threshold)
    remaining -= max(0, hist.zero_count)

    for bucket in positive:
        if bucket.count <= 0:
            continue
        if remaining <= bucket.count:
            return _interpolate(bucket.lower, bucket.upper, remaining / bucket.count)
        remaining -= bucket.count

    if positive:
        return positive[-1].upper
    if negative:
        return negative[-1].upper
    if hist.zero_threshold > 0.0:
        return hist.zero_threshold
    return 0.0


def _normalize_layout(layout: Iterable[float]) -> list[float]:
    finite = sorted(
        {
            float(boundary)
            for boundary in layout
            if not math.isnan(boundary) and boundary >= 0.0 and not math.isinf(boundary)
        }
    )
    return finite


def _mass_at_or_below(hist: NativeHistogram, boundary: float) -> float:
    zero_threshold = hist.zero_threshold
    total = 0.0
    if hist.zero_count > 0:
        if boundary >= zero_threshold:
            total += hist.zero_count
        elif boundary > -zero_threshold:
            width = 2.0 * zero_threshold
            if width > 0.0:
                total += hist.zero_count * (boundary + zero_threshold) / width
    for bucket in hist.buckets:
        if boundary <= bucket.lower:
            continue
        if boundary >= bucket.upper:
            total += bucket.count
            continue
        width = bucket.upper - bucket.lower
        if width > 0.0:
            total += bucket.count * (boundary - bucket.lower) / width
    return total


def project_to_classic(
    hist: NativeHistogram, layout: Iterable[float]
) -> list[LeCount]:
    """Project a native histogram onto classic cumulative ``le`` buckets.

    Counts are returned as floats to preserve fidelity arithmetic. Empty and
    elided native buckets contribute zero, and a final ``+Inf`` boundary is
    always present with the exact total count.
    """
    finite = _normalize_layout(layout)
    projection: list[LeCount] = [
        (boundary, _mass_at_or_below(hist, boundary)) for boundary in finite
    ]
    projection.append((INF, float(hist.count)))
    return projection


def _as_le_count_buckets(
    buckets: Sequence[ClassicBucket] | Sequence[LeCount],
) -> list[LeCount]:
    result: list[LeCount] = []
    for bucket in buckets:
        if isinstance(bucket, ClassicBucket):
            result.append((bucket.le, float(bucket.count)))
        else:
            result.append((float(bucket[0]), float(bucket[1])))
    return result


def classic_quantile(
    buckets: Sequence[ClassicBucket] | Sequence[LeCount], quantile: float
) -> float:
    """Linear-interpolated classic bucket quantile (Prometheus semantics)."""
    series = _as_le_count_buckets(buckets)
    if not series:
        return math.nan
    total = series[-1][1]
    if total <= 0.0:
        return math.nan
    rank = _clamp01(quantile) * total

    previous_boundary = 0.0
    previous_count = 0.0
    for boundary, count in series:
        if count >= rank and count > previous_count:
            if math.isinf(boundary):
                return previous_boundary if previous_boundary > 0.0 else boundary
            width = count - previous_count
            fraction = 0.0 if width <= 0.0 else (rank - previous_count) / width
            return previous_boundary + fraction * (boundary - previous_boundary)
        previous_boundary = boundary
        previous_count = count
    return previous_boundary


def bucket_resolution(hist: NativeHistogram, quantile: float) -> tuple[float, float, float] | None:
    """Return (lower, upper, relative_width) for the bucket holding a quantile."""
    if hist.count <= 0:
        return None
    bucket = _bucket_at_rank(hist, _clamp01(quantile) * hist.count)
    if bucket is None:
        return None
    midpoint = (bucket.lower + bucket.upper) / 2.0
    width = bucket.upper - bucket.lower
    relative = width / abs(midpoint) if midpoint != 0.0 else INF
    return bucket.lower, bucket.upper, relative


def quantile_fidelity(
    hist: NativeHistogram,
    layout: Sequence[float],
    quantiles: Sequence[float],
) -> list[QuantileRow]:
    projection = project_to_classic(hist, layout)
    rows: list[QuantileRow] = []
    for quantile in quantiles:
        native_value = native_quantile(hist, quantile)
        classic_value = classic_quantile(projection, quantile)
        resolution = bucket_resolution(hist, quantile)
        if math.isnan(native_value):
            absolute = None
            relative = None
        else:
            absolute = abs(classic_value - native_value)
            if abs(native_value) > TINY:
                relative = absolute / abs(native_value)
            else:
                relative = 0.0 if absolute <= TINY else INF
        rows.append(
            QuantileRow(
                quantile=quantile,
                native=None if math.isnan(native_value) else native_value,
                classic=None if math.isnan(classic_value) else classic_value,
                absolute_delta=absolute,
                relative_delta=relative,
                bucket_lower=None if resolution is None else resolution[0],
                bucket_upper=None if resolution is None else resolution[1],
                bucket_relative_width=None if resolution is None else resolution[2],
            )
        )
    return rows


def classic_from_layout(
    hist: NativeHistogram, layout: Iterable[float]
) -> list[ClassicBucket]:
    """Project and round to the integer cumulative buckets of a classic view."""
    projection = project_to_classic(hist, layout)
    rounded: list[ClassicBucket] = []
    previous = 0
    for boundary, count in projection:
        if math.isinf(boundary):
            rounded.append(ClassicBucket(le=INF, count=int(hist.count)))
            continue
        value = max(previous, min(hist.count, int(round(count))))
        rounded.append(ClassicBucket(le=boundary, count=value))
        previous = value
    return rounded


def classic_from_histogram(hist: ClassicHistogram) -> list[LeCount]:
    return _as_le_count_buckets(hist.buckets)
