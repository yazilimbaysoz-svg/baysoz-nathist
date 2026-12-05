"""Command-line interface for the native-histogram conformance oracle.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from . import __version__
from .errors import NathistInputError
from .model import ClassicBucket, Document, Series, parse_document
from .quantile import (
    classic_from_layout,
    quantile_fidelity,
)
from .reset import classify_series, reset_findings, summarize
from .rules import ATTRIBUTION, REPOSITORY, Finding, sort_findings
from .sarif import build_sarif
from .validate import validate_document

PROGRAM = "nathist"
DESCRIPTION = (
    "Offline Prometheus/OpenTelemetry native-histogram geometry, reset and "
    "native-to-classic quantile-fidelity oracle."
)
EPILOG = (
    f"{ATTRIBUTION} | {REPOSITORY}\n"
    "Deterministic, dependency-free, and safe for air-gapped CI runners."
)
DEFAULT_QUANTILES = "0.5,0.9,0.99"


def version_string() -> str:
    return f"{PROGRAM} {__version__} - {ATTRIBUTION}"


def _dump_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False))


def _tool_block() -> dict[str, str]:
    return {
        "name": "baysoz-nathist",
        "version": __version__,
        "attribution": ATTRIBUTION,
        "repository": REPOSITORY,
    }


def _load_document(path: str) -> Document:
    try:
        if path == "-":
            text = sys.stdin.read()
        else:
            text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise NathistInputError("NATHIST000", f"cannot read input: {exc}", path) from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NathistInputError(
            "NATHIST000",
            f"invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}",
            path,
        ) from exc
    return parse_document(raw)


def _source_uri(path: str) -> str:
    return "stdin" if path == "-" else path


def _severity_counts(findings: list[Finding]) -> dict[str, int]:
    counts = Counter(finding.severity for finding in findings)
    return {
        "errors": counts.get("error", 0),
        "warnings": counts.get("warning", 0),
        "notes": counts.get("note", 0),
        "total": len(findings),
    }


def _exit_code(findings: list[Finding], *, strict: bool, force: bool = False) -> int:
    if force:
        return 1
    if any(finding.severity == "error" for finding in findings):
        return 1
    if strict and findings:
        return 1
    return 0


def _finding_json(findings: list[Finding]) -> dict[str, Any]:
    return {
        "tool": _tool_block(),
        "findings": [finding.as_dict() for finding in sort_findings(findings)],
        "summary": _severity_counts(findings),
    }


def _print_text_findings(
    findings: list[Finding], *, source: str, strict: bool, extra: list[str] | None = None
) -> None:
    print(version_string())
    print(f"Source: {source}")
    if extra:
        for line in extra:
            print(line)
    ordered = sort_findings(findings)
    for finding in ordered:
        location = f" at {finding.path}" if finding.path else ""
        print(f"[{finding.severity.upper()}] {finding.code} {finding.message}{location}")
    summary = _severity_counts(ordered)
    verdict = "PASS" if _exit_code(ordered, strict=strict) == 0 else "FAIL"
    print(
        f"Result: {verdict} ({summary['errors']} errors, "
        f"{summary['warnings']} warnings, {summary['notes']} notes)"
    )


def _render_validate(
    document: Document, *, path: str, strict: bool, fmt: str, include_reset: bool
) -> int:
    findings = validate_document(document, include_reset=include_reset)
    samples = sum(len(series.samples) for series in document.series)
    if fmt == "sarif":
        _dump_json(build_sarif(findings, source_uri=_source_uri(path), tool_version=__version__))
    elif fmt == "json":
        payload = _finding_json(findings)
        payload["series"] = len(document.series)
        payload["samples"] = samples
        payload["source"] = _source_uri(path)
        _dump_json(payload)
    else:
        _print_text_findings(
            findings,
            source=_source_uri(path),
            strict=strict,
            extra=[f"Series: {len(document.series)} | Samples: {samples}"],
        )
    return _exit_code(findings, strict=strict)


def _parse_quantiles(raw: str) -> list[float]:
    quantiles: list[float] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            value = float(token)
        except ValueError as exc:
            raise NathistInputError(
                "NATHIST000", f"invalid quantile {token!r}", "--quantiles"
            ) from exc
        if not 0.0 <= value <= 1.0 or math.isnan(value):
            raise NathistInputError(
                "NATHIST000", f"quantile {value} is outside [0, 1]", "--quantiles"
            )
        quantiles.append(value)
    if not quantiles:
        raise NathistInputError("NATHIST000", "at least one quantile is required", "--quantiles")
    return quantiles


def _parse_layout(raw: str) -> list[float]:
    layout: list[float] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            value = float(token)
        except ValueError as exc:
            raise NathistInputError(
                "NATHIST000", f"invalid bucket boundary {token!r}", "--layout"
            ) from exc
        if math.isnan(value) or math.isinf(value) or value < 0.0:
            raise NathistInputError(
                "NATHIST000", f"bucket boundary {value} must be finite and >= 0", "--layout"
            )
        layout.append(value)
    if not layout:
        raise NathistInputError(
            "NATHIST000", "at least one bucket boundary is required", "--layout"
        )
    return sorted(set(layout))


def _layout_for(document: Document, series: Series, override: str | None) -> list[float]:
    if override:
        return _parse_layout(override)
    if document.bucket_layout:
        return list(document.bucket_layout)
    boundaries: set[float] = set()
    for sample in series.samples:
        if sample.classic is not None:
            boundaries.update(
                bucket.le
                for bucket in sample.classic.buckets
                if math.isfinite(bucket.le) and bucket.le > 0.0
            )
    if not boundaries:
        raise NathistInputError(
            "NATHIST000",
            "no bucket layout supplied and no finite classic boundaries available",
            "--layout",
        )
    return sorted(boundaries)


def _fmt_number(value: float | None) -> str:
    if value is None:
        return "null"
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return f"{value:.6g}"


def _quantile_observations(
    document: Document, quantiles: list[float], override: str | None
) -> tuple[list[dict[str, Any]], list[Finding]]:
    observations: list[dict[str, Any]] = []
    findings: list[Finding] = []
    for series in document.series:
        layout = _layout_for(document, series, override)
        for index, sample in enumerate(series.samples):
            if sample.native is None:
                continue
            hist = sample.native
            rows = quantile_fidelity(hist, layout, quantiles)
            if hist.count == 0:
                findings.append(
                    _empty_finding(series.name, index)
                )
            observations.append(
                {
                    "series": series.name,
                    "labels": series.labels,
                    "sample": index,
                    "schema": hist.schema,
                    "count": hist.count,
                    "layout": layout,
                    "rows": [row.as_dict() for row in rows],
                }
            )
    return observations, findings


def _empty_finding(series: str, sample: int) -> Finding:
    return Finding(
        code="NATHIST302",
        message=f"{series}[{sample}]: histogram has zero observations",
        series=series,
        sample=sample,
        path=f"$.series[*].samples[{sample}]",
    )


def _render_quantile(
    document: Document,
    *,
    path: str,
    quantiles: list[float],
    layout: str | None,
    max_rel_delta: float | None,
    strict: bool,
    fmt: str,
) -> int:
    observations, findings = _quantile_observations(document, quantiles, layout)
    for observation in observations:
        for row in observation["rows"]:
            relative = row["relative_delta"]
            if max_rel_delta is not None and relative is not None:
                exceeded = relative > max_rel_delta
            else:
                exceeded = False
            if exceeded:
                findings.append(
                    Finding(
                        code="NATHIST301",
                        message=(
                            f"{observation['series']}[{observation['sample']}] q="
                            f"{row['quantile']:g}: relative delta {relative:.6g} exceeds "
                            f"budget {max_rel_delta:.6g}"
                        ),
                        series=observation["series"],
                        sample=observation["sample"],
                        path=f"$.series[*].samples[{observation['sample']}]",
                        details={
                            "quantile": row["quantile"],
                            "relative_delta": relative,
                            "budget": max_rel_delta,
                        },
                    )
                )
    if fmt == "sarif":
        _dump_json(build_sarif(findings, source_uri=_source_uri(path), tool_version=__version__))
    elif fmt == "json":
        payload = _finding_json(findings)
        payload["source"] = _source_uri(path)
        payload["observations"] = observations
        _dump_json(payload)
    else:
        print(version_string())
        print(f"Source: {_source_uri(path)}")
        print(
            f"{'series':<32} {'q':>5} {'native':>13} {'classic':>13} "
            f"{'rel_delta':>11} {'bucket_width':>13}"
        )
        for observation in observations:
            for row in observation["rows"]:
                print(
                    f"{observation['series'][:32]:<32} {row['quantile']:>5g} "
                    f"{_fmt_number(row['native']):>13} {_fmt_number(row['classic']):>13} "
                    f"{_fmt_number(row['relative_delta']):>11} "
                    f"{_fmt_number(row['bucket_relative_width']):>13}"
                )
        summary = _severity_counts(findings)
        verdict = "PASS" if _exit_code(findings, strict=strict) == 0 else "FAIL"
        print(
            f"Result: {verdict} ({summary['errors']} errors, "
            f"{summary['warnings']} warnings)"
        )
    return _exit_code(findings, strict=strict)


def _fmt_le(value: float) -> str:
    if math.isinf(value):
        return "+Inf"
    if value.is_integer():
        return str(int(value))
    return repr(value)


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _labels(labels: dict[str, str], le: float | None = None) -> str:
    items = sorted(labels.items())
    if le is not None:
        items.append(("le", _fmt_le(le)))
    if not items:
        return ""
    body = ",".join(f'{key}="{_escape_label(value)}"' for key, value in items)
    return "{" + body + "}"


def _metric_name(name: str) -> str:
    candidate = name.strip() or "nathist_histogram"
    sanitized = "".join(char if char.isalnum() or char in "_:" else "_" for char in candidate)
    if not sanitized or sanitized[0].isdigit():
        sanitized = f"nathist_{sanitized}"
    return sanitized


def _openmetrics(
    document: Document, layout: str | None
) -> tuple[str, int]:
    lines = [
        f"# Generated by {PROGRAM} {__version__} - {ATTRIBUTION}",
    ]
    emitted = 0
    for series in document.series:
        series_layout = _layout_for(document, series, layout)
        metric = _metric_name(series.name)
        for index, sample in enumerate(series.samples):
            if sample.native is None:
                continue
            buckets = classic_from_layout(sample.native, series_layout)
            lines.append(f"# TYPE {metric} histogram")
            lines.append(f"# HELP {metric} Native histogram projected by baysoz-nathist.")
            for bucket in buckets:
                lines.append(
                    f"{metric}_bucket{_labels(series.labels, bucket.le)} {bucket.count}"
                )
            lines.append(f"{metric}_count{_labels(series.labels)} {sample.native.count}")
            if not math.isnan(sample.native.sum):
                lines.append(f"{metric}_sum{_labels(series.labels)} {sample.native.sum!r}")
            lines.append(f"# sample_index {index}")
            emitted += 1
    return "\n".join(lines) + "\n", emitted


def _render_convert(
    document: Document, *, path: str, layout: str | None, output: str, series_selector: str | None
) -> int:
    selected = document
    if series_selector is not None:
        filtered = _select_series(document, series_selector)
        selected = Document(series=(filtered,), bucket_layout=document.bucket_layout)
    if output == "openmetrics":
        text, emitted = _openmetrics(selected, layout)
        if emitted == 0:
            print(f"{PROGRAM}: no native samples to convert", file=sys.stderr)
            return 2
        sys.stdout.write(text)
        return 0
    histograms: list[dict[str, Any]] = []
    for series in selected.series:
        series_layout = _layout_for(selected, series, layout)
        for index, sample in enumerate(series.samples):
            if sample.native is None:
                continue
            buckets = classic_from_layout(sample.native, series_layout)
            histograms.append(
                {
                    "series": series.name,
                    "labels": series.labels,
                    "sample": index,
                    "count": sample.native.count,
                    "sum": None if math.isnan(sample.native.sum) else sample.native.sum,
                    "buckets": [
                        [_json_le(bucket), bucket.count] for bucket in buckets
                    ],
                }
            )
    if not histograms:
        print(f"{PROGRAM}: no native samples to convert", file=sys.stderr)
        return 2
    payload = {
        "tool": _tool_block(),
        "source": _source_uri(path),
        "histograms": histograms,
    }
    _dump_json(payload)
    return 0


def _json_le(bucket: ClassicBucket) -> Any:
    if math.isinf(bucket.le):
        return "+Inf"
    return bucket.le


def _select_series(document: Document, selector: str) -> Series:
    for index, series in enumerate(document.series):
        if str(index) == selector or series.name == selector:
            return series
    raise NathistInputError(
        "NATHIST000", f"no series matches selector {selector!r}", "--series"
    )


def _render_reset(
    document: Document,
    *,
    path: str,
    strict: bool,
    fail_on_reset: bool,
    fmt: str,
) -> int:
    transitions = []
    for series in document.series:
        transitions.extend(classify_series(series))
    findings = reset_findings(transitions)
    true_resets = sum(1 for transition in transitions if transition.classification == "true_reset")
    if fmt == "sarif":
        _dump_json(build_sarif(findings, source_uri=_source_uri(path), tool_version=__version__))
    elif fmt == "json":
        payload = _finding_json(findings)
        payload["source"] = _source_uri(path)
        payload["transitions"] = [transition.as_dict() for transition in transitions]
        payload["summary"]["classifications"] = summarize(transitions)
        _dump_json(payload)
    else:
        print(version_string())
        print(f"Source: {_source_uri(path)}")
        if not transitions:
            print("No multi-sample native series to classify.")
        for transition in transitions:
            marker = "FALSE-RESET-AVOIDED" if transition.false_reset_avoided else ""
            print(
                f"{transition.series}[{transition.sample}] "
                f"schema {transition.previous_schema}->{transition.current_schema} "
                f"count {transition.previous_count}->{transition.current_count} "
                f"{transition.classification} {marker}".rstrip()
            )
        summary = summarize(transitions)
        print(
            f"Result: true_resets={true_resets} "
            f"false_resets_avoided={summary['false_resets_avoided']}"
        )
    return _exit_code(findings, strict=strict, force=fail_on_reset and true_resets > 0)


def _add_format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat warnings as failures",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=f"{DESCRIPTION} {ATTRIBUTION}",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=version_string(),
        help="print version and attribution",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate",
        help="validate geometry, invariants and native/classic differentials",
        description="Validate native-histogram geometry and dual-encoding invariants.",
    )
    validate.add_argument("file", help="input JSON document or '-' for stdin")
    validate.add_argument(
        "--no-reset", action="store_true", help="skip scale-aware reset classification"
    )
    _add_format(validate)

    quantile = subparsers.add_parser(
        "quantile",
        help="measure native-to-classic quantile fidelity",
        description="Compare native and classic-projected quantiles against an error budget.",
    )
    quantile.add_argument("file", help="input JSON document or '-' for stdin")
    quantile.add_argument(
        "--quantiles", default=DEFAULT_QUANTILES, help="comma-separated quantiles in [0,1]"
    )
    quantile.add_argument(
        "--layout", default=None, help="comma-separated classic bucket boundaries"
    )
    quantile.add_argument(
        "--max-rel-delta",
        type=float,
        default=None,
        help="maximum relative quantile delta before failing",
    )
    _add_format(quantile)

    convert = subparsers.add_parser(
        "convert",
        help="project native histograms onto classic cumulative buckets",
        description="Project native exponential histograms onto explicit classic buckets.",
    )
    convert.add_argument("file", help="input JSON document or '-' for stdin")
    convert.add_argument(
        "--layout", default=None, help="comma-separated classic bucket boundaries"
    )
    convert.add_argument(
        "--series", default=None, help="series name or zero-based index to convert"
    )
    convert.add_argument(
        "--output",
        choices=("json", "openmetrics"),
        default="json",
        help="projection output format (default: json)",
    )

    reset = subparsers.add_parser(
        "reset",
        help="classify counter resets with schema-aware merging",
        description="Distinguish true resets from schema downscale/upscale artifacts.",
    )
    reset.add_argument("file", help="input JSON document or '-' for stdin")
    reset.add_argument(
        "--fail-on-reset", action="store_true", help="exit non-zero when a true reset is found"
    )
    _add_format(reset)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        document = _load_document(args.file)
        if args.command == "validate":
            return _render_validate(
                document,
                path=args.file,
                strict=args.strict,
                fmt=args.format,
                include_reset=not args.no_reset,
            )
        if args.command == "quantile":
            quantiles = _parse_quantiles(args.quantiles)
            return _render_quantile(
                document,
                path=args.file,
                quantiles=quantiles,
                layout=args.layout,
                max_rel_delta=args.max_rel_delta,
                strict=args.strict,
                fmt=args.format,
            )
        if args.command == "convert":
            return _render_convert(
                document,
                path=args.file,
                layout=args.layout,
                output=args.output,
                series_selector=args.series,
            )
        if args.command == "reset":
            return _render_reset(
                document,
                path=args.file,
                strict=args.strict,
                fail_on_reset=args.fail_on_reset,
                fmt=args.format,
            )
    except NathistInputError as exc:
        print(f"{PROGRAM}: {exc}", file=sys.stderr)
        return 2
    print(f"{PROGRAM}: unsupported command", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
