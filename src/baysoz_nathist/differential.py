"""Differential checks between dual-encoded native and classic samples.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import math

from .model import ClassicHistogram, NativeHistogram
from .quantile import project_to_classic
from .rules import Finding, finding

SUM_REL_TOL = 1e-6


def _has_distribution(hist: NativeHistogram) -> bool:
    return any(bucket.count > 0 for bucket in hist.buckets)


def _finite_boundaries(hist: ClassicHistogram) -> list[float]:
    return sorted(
        bucket.le for bucket in hist.buckets if math.isfinite(bucket.le) and bucket.le >= 0.0
    )


def audit_pair(
    native: NativeHistogram,
    classic: ClassicHistogram,
    *,
    series: str,
    sample: int,
    path: str,
    sum_rel_tol: float = SUM_REL_TOL,
) -> list[Finding]:
    findings: list[Finding] = []
    label = f"{series}[{sample}]" if series else f"sample[{sample}]"

    if native.count != classic.count:
        findings.append(
            finding(
                "NATHIST101",
                f"{label}: native count {native.count} != classic count {classic.count}",
                series=series,
                sample=sample,
                path=path,
                native_count=native.count,
                classic_count=classic.count,
            )
        )

    if classic.sum is not None and not math.isnan(native.sum):
        scale = max(abs(native.sum), abs(classic.sum), 1.0)
        if abs(native.sum - classic.sum) > sum_rel_tol * scale:
            findings.append(
                finding(
                    "NATHIST102",
                    f"{label}: native sum {native.sum!r} != classic sum {classic.sum!r}",
                    series=series,
                    sample=sample,
                    path=path,
                    native_sum=native.sum,
                    classic_sum=classic.sum,
                )
            )

    finite = _finite_boundaries(classic)
    if not finite and _has_distribution(native):
        findings.append(
            finding(
                "NATHIST103",
                (
                    f"{label}: classic view has no finite buckets although the native "
                    "histogram carries distribution data"
                ),
                series=series,
                sample=sample,
                path=f"{path}.classic",
                native_buckets=len(native.buckets),
            )
        )
        return findings

    if finite:
        projection = project_to_classic(native, finite)
        tolerance = max(2.0, 0.02 * max(1, native.count))
        declared = {
            bucket.le: float(bucket.count)
            for bucket in classic.buckets
            if math.isfinite(bucket.le)
        }
        for boundary, projected in projection:
            if math.isinf(boundary) or boundary not in declared:
                continue
            if abs(projected - declared[boundary]) > tolerance:
                findings.append(
                    finding(
                        "NATHIST104",
                        (
                            f"{label}: projected cumulative {projected:.6g} at le={boundary:g} "
                            f"drifts from declared {declared[boundary]:g}"
                        ),
                        series=series,
                        sample=sample,
                        path=f"{path}.classic.buckets",
                        le=boundary,
                        projected=projected,
                        declared=declared[boundary],
                    )
                )
                break
    return findings
