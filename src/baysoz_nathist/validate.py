"""Document-level validation orchestrator.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from .differential import audit_pair
from .geometry import validate_classic, validate_native
from .model import Document
from .reset import classify_series, reset_findings
from .rules import Finding, sort_findings


def validate_document(document: Document, *, include_reset: bool = True) -> list[Finding]:
    """Return every deterministic finding for a parsed document."""
    findings: list[Finding] = []
    for series_index, series in enumerate(document.series):
        for sample_index, sample in enumerate(series.samples):
            path = f"$.series[{series_index}].samples[{sample_index}]"
            if sample.native is not None:
                findings.extend(
                    validate_native(
                        sample.native,
                        series=series.name,
                        sample=sample_index,
                        path=f"{path}.native",
                    )
                )
            if sample.classic is not None:
                findings.extend(
                    validate_classic(
                        sample.classic,
                        series=series.name,
                        sample=sample_index,
                        path=f"{path}.classic",
                    )
                )
            if sample.native is not None and sample.classic is not None:
                findings.extend(
                    audit_pair(
                        sample.native,
                        sample.classic,
                        series=series.name,
                        sample=sample_index,
                        path=path,
                    )
                )
        if include_reset:
            findings.extend(reset_findings(classify_series(series)))
    return sort_findings(findings)
