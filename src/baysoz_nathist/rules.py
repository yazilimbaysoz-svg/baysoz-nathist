"""Rule registry and finding model.

Every rule is deterministic, offline, and attributable to Baysöz Labs.

Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ATTRIBUTION = "Baysöz Labs <baysozlabs@proton.me>"
REPOSITORY = "https://github.com/yazilimbaysoz-svg/baysoz-nathist"

SEVERITIES = ("error", "warning", "note")


@dataclass(frozen=True, slots=True)
class Rule:
    code: str
    name: str
    short_description: str
    full_description: str
    severity: str
    tags: tuple[str, ...] = ()


RULES: dict[str, Rule] = {
    rule.code: rule
    for rule in (
        Rule(
            "NATHIST001",
            "schema-range",
            "Native histogram schema is outside the supported range.",
            "Prometheus native histograms use an integer schema in [-4, 8]. A schema outside "
            "that range cannot be interpreted as an exponential histogram lattice.",
            "error",
            ("geometry", "schema"),
        ),
        Rule(
            "NATHIST002",
            "zero-threshold",
            "Zero threshold is negative or non-finite.",
            "The zero bucket must be a finite, non-negative interval [-zero_threshold, "
            "+zero_threshold].",
            "error",
            ("geometry", "zero-bucket"),
        ),
        Rule(
            "NATHIST003",
            "count-domain",
            "A histogram or bucket count is negative or non-integral.",
            "Native and classic histogram counts are unsigned integer observations. Negative or "
            "fractional counts corrupt cumulative arithmetic and downstream quantiles.",
            "error",
            ("geometry", "counts"),
        ),
        Rule(
            "NATHIST004",
            "bucket-bounds",
            "A bucket has non-finite or inverted bounds.",
            "Each bucket must satisfy lower < upper with finite bounds. The zero bucket is "
            "represented separately by zero_threshold and zero_count.",
            "error",
            ("geometry", "bounds"),
        ),
        Rule(
            "NATHIST005",
            "bucket-order",
            "Buckets overlap, are unsorted, or duplicate a boundary.",
            "Canonical native buckets must be strictly ordered by lower bound and must not "
            "overlap. Gaps are legal because empty buckets are elided on the wire.",
            "error",
            ("geometry", "ordering"),
        ),
        Rule(
            "NATHIST006",
            "exponential-geometry",
            "Bucket bounds violate the declared exponential schema.",
            "For schema s, each exponential bucket must satisfy upper/lower == "
            "2**(2**-s) within numerical tolerance. Violations indicate a mislabelled schema, "
            "corrupted spans, or a custom-bucket histogram presented as exponential.",
            "error",
            ("geometry", "spans"),
        ),
        Rule(
            "NATHIST007",
            "count-invariant",
            "zero_count plus bucket counts does not equal the declared total count.",
            "The total observation count must equal zero_count + sum(bucket counts). A mismatch "
            "produces phantom or missing observations in every quantile calculation.",
            "error",
            ("geometry", "counts", "invariant"),
        ),
        Rule(
            "NATHIST008",
            "zero-bucket-overlap",
            "A bucket overlaps or crosses the zero bucket.",
            "Exponential buckets must lie strictly on one side of zero. A bucket that crosses "
            "zero double-counts observations already represented by zero_count.",
            "error",
            ("geometry", "zero-bucket", "ordering"),
        ),
        Rule(
            "NATHIST009",
            "classic-monotonicity",
            "Classic cumulative buckets are unsorted, duplicated, or non-monotonic.",
            "Classic histogram buckets are cumulative and must be strictly increasing in le "
            "with non-decreasing counts. Violations make histogram_quantile undefined.",
            "error",
            ("classic", "ordering", "invariant"),
        ),
        Rule(
            "NATHIST010",
            "classic-count",
            "Classic +Inf bucket count does not equal the declared total count.",
            "When a +Inf bucket is present its cumulative count must equal the histogram count. "
            "This catches truncated and fabricated tail buckets.",
            "error",
            ("classic", "counts", "invariant"),
        ),
        Rule(
            "NATHIST011",
            "classic-bound",
            "A classic bucket boundary is invalid.",
            "Classic bucket boundaries must be finite or exactly +Inf and must be non-negative.",
            "error",
            ("classic", "bounds"),
        ),
        Rule(
            "NATHIST101",
            "native-classic-count",
            "Native and classic representations disagree on total count.",
            "A dual-encoded sample must report the same total observation count in both "
            "representations. Divergence invalidates differential conclusions.",
            "error",
            ("differential", "counts"),
        ),
        Rule(
            "NATHIST102",
            "native-classic-sum",
            "Native and classic representations disagree on the observation sum.",
            "Both encodings must report the same sum within a relative tolerance. Divergence "
            "indicates lossy conversion or a mixed-generation recording.",
            "error",
            ("differential", "sum"),
        ),
        Rule(
            "NATHIST103",
            "fabricated-inf",
            "Classic view is a fabricated +Inf-only series.",
            "A native histogram with distribution buckets was flattened to a classic view that "
            "only exposes the +Inf bucket (le=+Inf) equal to count. All distribution information "
            "is lost, matching the scrape_native_histograms:false failure class.",
            "error",
            ("differential", "fabricated-inf", "loss"),
        ),
        Rule(
            "NATHIST104",
            "distribution-drift",
            "Native projection and declared classic distribution drift materially.",
            "Cumulative counts projected from the native lattice differ from the declared classic "
            "buckets beyond the configured tolerance. This is emitted as a warning because "
            "producers may use a different documented projection.",
            "warning",
            ("differential", "distribution"),
        ),
        Rule(
            "NATHIST201",
            "counter-reset",
            "A true cumulative counter reset was detected.",
            "After merging both samples onto the coarser schema, a bucket or the total count "
            "decreased. This is a genuine reset, not a schema-scale artifact.",
            "warning",
            ("reset", "monotonicity"),
        ),
        Rule(
            "NATHIST301",
            "quantile-fidelity",
            "Classic projection exceeds the quantile relative-error budget.",
            "The quantile estimated from the native histogram differs from the quantile estimated "
            "from the classic projection by more than the configured budget. The bucket layout "
            "does not preserve the requested SLO precision.",
            "error",
            ("quantile", "fidelity", "slo"),
        ),
        Rule(
            "NATHIST302",
            "empty-histogram",
            "Histogram has no observations for quantile estimation.",
            "A quantile cannot be estimated from a zero-count histogram. The result is reported "
            "as null rather than a fabricated zero.",
            "warning",
            ("quantile", "empty"),
        ),
    )
}


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    message: str
    series: str = ""
    sample: int | None = None
    path: str = "$"
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def severity(self) -> str:
        return RULES[self.code].severity

    @property
    def rule(self) -> Rule:
        return RULES[self.code]

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.rule.name,
            "severity": self.severity,
            "message": self.message,
            "series": self.series,
            "sample": self.sample,
            "path": self.path,
            "details": self.details,
        }


def finding(
    code: str,
    message: str,
    *,
    series: str = "",
    sample: int | None = None,
    path: str = "$",
    **details: Any,
) -> Finding:
    """Create a finding, validating that the rule code is registered."""
    if code not in RULES:
        raise KeyError(f"unregistered rule code: {code}")
    return Finding(
        code=code,
        message=message,
        series=series,
        sample=sample,
        path=path,
        details=details,
    )


def sort_findings(findings: list[Finding]) -> list[Finding]:
    severity_rank = {"error": 0, "warning": 1, "note": 2}
    return sorted(
        findings,
        key=lambda f: (
            severity_rank.get(f.severity, 9),
            f.code,
            f.series,
            -1 if f.sample is None else f.sample,
            f.path,
            f.message,
        ),
    )
