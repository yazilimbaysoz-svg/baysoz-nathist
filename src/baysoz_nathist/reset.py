"""Scale-aware counter-reset classification.

A schema downscale merges buckets. Naive detectors that compare bucket arrays
or treat any schema change as a reset produce false positives. This module
merges both samples onto the coarser schema before asserting monotonicity.

Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .model import NativeHistogram, Series
from .rules import Finding, finding

ZERO_TOL = 1e-12


@dataclass(frozen=True, slots=True)
class Transition:
    series: str
    sample: int
    previous_timestamp: float | None
    current_timestamp: float | None
    previous_schema: int
    current_schema: int
    previous_count: int
    current_count: int
    classification: str
    false_reset_avoided: bool
    details: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "series": self.series,
            "sample": self.sample,
            "previous_timestamp": self.previous_timestamp,
            "current_timestamp": self.current_timestamp,
            "previous_schema": self.previous_schema,
            "current_schema": self.current_schema,
            "previous_count": self.previous_count,
            "current_count": self.current_count,
            "delta_count": self.current_count - self.previous_count,
            "classification": self.classification,
            "false_reset_avoided": self.false_reset_avoided,
            "details": self.details,
        }


def _split_counts(hist: NativeHistogram) -> dict[tuple[str, int], int]:
    step = 2.0 ** (-hist.schema)
    counts: dict[tuple[str, int], int] = {}
    for bucket in hist.buckets:
        if bucket.count == 0:
            continue
        if bucket.upper < 0.0:
            magnitude = -bucket.upper
            index = int(round(math.log2(magnitude) / step))
            key = ("neg", index)
        elif bucket.lower > 0.0:
            index = int(round(math.log2(bucket.lower) / step))
            key = ("pos", index)
        else:
            continue
        counts[key] = counts.get(key, 0) + bucket.count
    return counts


def merge_to_schema(hist: NativeHistogram, target_schema: int) -> dict[tuple[str, int], int]:
    """Merge a native histogram onto a coarser (or equal) schema."""
    if target_schema > hist.schema:
        raise ValueError("target schema must be equal to or coarser than the source schema")
    ratio = 2 ** (hist.schema - target_schema)
    merged: dict[tuple[str, int], int] = {}
    for (side, index), count in _split_counts(hist).items():
        key = (side, index // ratio)
        merged[key] = merged.get(key, 0) + count
    return merged


def _compare(previous: NativeHistogram, current: NativeHistogram) -> tuple[bool, float]:
    target = min(previous.schema, current.schema)
    before = merge_to_schema(previous, target)
    after = merge_to_schema(current, target)
    if _zero_threshold_compatible(previous, current):
        before[("zero", 0)] = previous.zero_count
        after[("zero", 0)] = current.zero_count
    worst = 0.0
    decreased = False
    for key in sorted(set(before) | set(after)):
        delta = float(after.get(key, 0) - before.get(key, 0))
        worst = min(worst, delta)
        if delta < 0:
            decreased = True
    return decreased, worst


def _zero_threshold_compatible(previous: NativeHistogram, current: NativeHistogram) -> bool:
    scale = max(abs(previous.zero_threshold), abs(current.zero_threshold), 1.0)
    return abs(previous.zero_threshold - current.zero_threshold) <= ZERO_TOL * scale


def classify_series(series: Series, *, series_index: int = 0) -> list[Transition]:
    transitions: list[Transition] = []
    previous = None
    previous_index = -1
    for index, sample in enumerate(series.samples):
        current = sample.native
        if current is None:
            continue
        if previous is not None:
            transitions.append(
                _classify_pair(
                    series.name,
                    index,
                    series.samples[previous_index],
                    previous,
                    sample,
                    current,
                )
            )
        previous = current
        previous_index = index
    return transitions


def _classify_pair(
    name: str,
    index: int,
    previous_sample,
    previous: NativeHistogram,
    current_sample,
    current: NativeHistogram,
) -> Transition:
    zero_ok = _zero_threshold_compatible(previous, current)
    if current.count < previous.count:
        return _transition(
            name,
            index,
            previous_sample,
            previous,
            current_sample,
            current,
            "true_reset",
            False,
            {"reason": "total_decreased"},
        )

    if previous.schema == current.schema:
        decreased, worst = _compare(previous, current)
        if decreased:
            return _transition(
                name,
                index,
                previous_sample,
                previous,
                current_sample,
                current,
                "true_reset",
                False,
                {"reason": "bucket_decreased", "worst_delta": worst},
            )
        return _transition(
            name,
            index,
            previous_sample,
            previous,
            current_sample,
            current,
            "monotonic",
            False,
            {},
        )

    if not zero_ok:
        return _transition(
            name,
            index,
            previous_sample,
            previous,
            current_sample,
            current,
            "ambiguous_zero_threshold",
            False,
            {},
        )

    decreased, worst = _compare(previous, current)
    if decreased:
        return _transition(
            name,
            index,
            previous_sample,
            previous,
            current_sample,
            current,
            "true_reset",
            False,
            {"reason": "merged_bucket_decreased", "worst_delta": worst},
        )

    if current.schema < previous.schema:
        classification = "scale_down_compatible"
    else:
        classification = "scale_up_compatible"
    return _transition(
        name,
        index,
        previous_sample,
        previous,
        current_sample,
        current,
        classification,
        True,
        {"merged_schema": min(previous.schema, current.schema)},
    )


def _transition(
    name: str,
    index: int,
    previous_sample,
    previous: NativeHistogram,
    current_sample,
    current: NativeHistogram,
    classification: str,
    false_reset_avoided: bool,
    details: dict[str, float],
) -> Transition:
    return Transition(
        series=name,
        sample=index,
        previous_timestamp=previous_sample.timestamp,
        current_timestamp=current_sample.timestamp,
        previous_schema=previous.schema,
        current_schema=current.schema,
        previous_count=previous.count,
        current_count=current.count,
        classification=classification,
        false_reset_avoided=false_reset_avoided,
        details=details,
    )


def reset_findings(transitions: list[Transition]) -> list[Finding]:
    findings: list[Finding] = []
    for transition in transitions:
        if transition.classification != "true_reset":
            continue
        findings.append(
            finding(
                "NATHIST201",
                (
                    f"{transition.series}[{transition.sample}]: true reset detected "
                    f"({transition.previous_count} -> {transition.current_count})"
                ),
                series=transition.series,
                sample=transition.sample,
                path=f"$.series[*].samples[{transition.sample}]",
                details=transition.details,
            )
        )
    return findings


def reset_report(series: Series) -> list[Transition]:
    return classify_series(series)


def summarize(transitions: list[Transition]) -> dict[str, int]:
    summary = {
        "monotonic": 0,
        "scale_down_compatible": 0,
        "scale_up_compatible": 0,
        "true_reset": 0,
        "ambiguous_zero_threshold": 0,
    }
    for transition in transitions:
        summary[transition.classification] = summary.get(transition.classification, 0) + 1
    summary["false_resets_avoided"] = sum(
        1 for transition in transitions if transition.false_reset_avoided
    )
    return summary
