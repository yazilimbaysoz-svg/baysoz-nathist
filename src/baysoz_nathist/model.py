"""Canonical, immutable model for native and classic histogram documents.

The model is deliberately small and dependency-free so the oracle can run in
air-gapped CI runners and inside minimal observability sidecars.

Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .errors import NathistInputError

FORMAT_ID = "baysoz.nathist/v1"
INF = math.inf


@dataclass(frozen=True, slots=True)
class Bucket:
    lower: float
    upper: float
    count: int


@dataclass(frozen=True, slots=True)
class ClassicBucket:
    le: float
    count: int


@dataclass(frozen=True, slots=True)
class NativeHistogram:
    schema: int
    zero_threshold: float
    zero_count: int
    count: int
    sum: float
    buckets: tuple[Bucket, ...]


@dataclass(frozen=True, slots=True)
class ClassicHistogram:
    count: int
    sum: float | None
    buckets: tuple[ClassicBucket, ...]


@dataclass(frozen=True, slots=True)
class Sample:
    timestamp: float | None
    native: NativeHistogram | None
    classic: ClassicHistogram | None


@dataclass(frozen=True, slots=True)
class Series:
    name: str
    labels: dict[str, str]
    samples: tuple[Sample, ...]


@dataclass(frozen=True, slots=True)
class Document:
    series: tuple[Series, ...]
    bucket_layout: tuple[float, ...]
    format: str = FORMAT_ID


def _input_error(code: str, message: str, path: str) -> NathistInputError:
    return NathistInputError(code=code, message=message, path=path)


def _require_mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _input_error("NATHIST000", "expected a JSON object", path)
    return value


def _require_list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise _input_error("NATHIST000", "expected a JSON array", path)
    return value


def _number(
    value: Any, path: str, *, allow_inf: bool = False, allow_nan: bool = False
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _input_error("NATHIST000", "expected a number", path)
    result = float(value)
    if (math.isnan(result) and not allow_nan) or (math.isinf(result) and not allow_inf):
        raise _input_error("NATHIST000", "expected a finite number", path)
    return result


def _integer(value: Any, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _input_error("NATHIST000", "expected an integer count", path)
    if isinstance(value, float):
        if not value.is_integer():
            raise _input_error("NATHIST000", "expected an integral count", path)
    return int(value)


def _string(value: Any, path: str) -> str:
    if not isinstance(value, str):
        raise _input_error("NATHIST000", "expected a string", path)
    return value


def _optional_sum(data: dict[str, Any], path: str) -> float | None:
    if "sum" not in data or data["sum"] is None:
        return None
    return _number(data["sum"], f"{path}.sum", allow_inf=True, allow_nan=True)


def _parse_bucket_entry(entry: Any, path: str) -> Bucket:
    if isinstance(entry, dict):
        required = ("lower", "upper", "count")
        for key in required:
            if key not in entry:
                raise _input_error("NATHIST000", f"bucket missing '{key}'", path)
        return Bucket(
            lower=_number(entry["lower"], f"{path}.lower", allow_inf=True),
            upper=_number(entry["upper"], f"{path}.upper", allow_inf=True),
            count=_integer(entry["count"], f"{path}.count"),
        )
    if isinstance(entry, (list, tuple)) and len(entry) == 3:
        return Bucket(
            lower=_number(entry[0], f"{path}[0]", allow_inf=True),
            upper=_number(entry[1], f"{path}[1]", allow_inf=True),
            count=_integer(entry[2], f"{path}[2]"),
        )
    raise _input_error("NATHIST000", "bucket must be [lower, upper, count] or an object", path)


def _parse_classic_entry(entry: Any, path: str) -> ClassicBucket:
    if isinstance(entry, dict):
        if "le" not in entry or "count" not in entry:
            raise _input_error("NATHIST000", "classic bucket requires 'le' and 'count'", path)
        le = entry["le"]
        return ClassicBucket(
            le=_parse_le(le, f"{path}.le"),
            count=_integer(entry["count"], f"{path}.count"),
        )
    if isinstance(entry, (list, tuple)) and len(entry) == 2:
        return ClassicBucket(
            le=_parse_le(entry[0], f"{path}[0]"),
            count=_integer(entry[1], f"{path}[1]"),
        )
    raise _input_error("NATHIST000", "classic bucket must be [le, count] or an object", path)


def _parse_le(value: Any, path: str) -> float:
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"+inf", "inf", "infinity", "+infinity"}:
            return INF
        raise _input_error("NATHIST000", "only '+Inf' is accepted as a string boundary", path)
    return _number(value, path, allow_inf=True)


def parse_native(data: Any, path: str) -> NativeHistogram:
    obj = _require_mapping(data, path)
    if "schema" not in obj:
        raise _input_error("NATHIST000", "native histogram requires 'schema'", path)
    if "count" not in obj:
        raise _input_error("NATHIST000", "native histogram requires 'count'", path)
    if "buckets" not in obj:
        raise _input_error("NATHIST000", "native histogram requires 'buckets'", path)

    raw_buckets = _require_list(obj["buckets"], f"{path}.buckets")
    buckets = tuple(
        _parse_bucket_entry(entry, f"{path}.buckets[{index}]")
        for index, entry in enumerate(raw_buckets)
    )
    zero_threshold = (
        0.0
        if "zero_threshold" not in obj
        else _number(obj["zero_threshold"], f"{path}.zero_threshold", allow_inf=True)
    )
    zero_count = (
        0 if "zero_count" not in obj else _integer(obj["zero_count"], f"{path}.zero_count")
    )
    return NativeHistogram(
        schema=_integer(obj["schema"], f"{path}.schema"),
        zero_threshold=zero_threshold,
        zero_count=zero_count,
        count=_integer(obj["count"], f"{path}.count"),
        sum=_number(
            obj.get("sum", math.nan), f"{path}.sum", allow_inf=True, allow_nan=True
        ),
        buckets=buckets,
    )


def parse_classic(data: Any, path: str) -> ClassicHistogram:
    obj = _require_mapping(data, path)
    if "count" not in obj:
        raise _input_error("NATHIST000", "classic histogram requires 'count'", path)
    if "buckets" not in obj:
        raise _input_error("NATHIST000", "classic histogram requires 'buckets'", path)
    raw_buckets = _require_list(obj["buckets"], f"{path}.buckets")
    return ClassicHistogram(
        count=_integer(obj["count"], f"{path}.count"),
        sum=_optional_sum(obj, path),
        buckets=tuple(
            _parse_classic_entry(entry, f"{path}.buckets[{index}]")
            for index, entry in enumerate(raw_buckets)
        ),
    )


def _parse_sample(data: Any, path: str) -> Sample:
    obj = _require_mapping(data, path)
    native = None
    classic = None
    if "native" in obj and obj["native"] is not None:
        native = parse_native(obj["native"], f"{path}.native")
    if "classic" in obj and obj["classic"] is not None:
        classic = parse_classic(obj["classic"], f"{path}.classic")
    if native is None and classic is None:
        raise _input_error("NATHIST000", "sample requires 'native' or 'classic'", path)
    timestamp = None
    if "timestamp" in obj and obj["timestamp"] is not None:
        timestamp = _number(obj["timestamp"], f"{path}.timestamp", allow_inf=True)
    return Sample(timestamp=timestamp, native=native, classic=classic)


def _parse_series(data: Any, path: str) -> Series:
    obj = _require_mapping(data, path)
    name = ""
    for key in ("name", "metric"):
        if key in obj and obj[key] is not None:
            name = _string(obj[key], f"{path}.{key}")
            break
    labels: dict[str, str] = {}
    if "labels" in obj and obj["labels"] is not None:
        raw_labels = _require_mapping(obj["labels"], f"{path}.labels")
        labels = {
            _string(key, f"{path}.labels.<key>"): _string(value, f"{path}.labels.{key}")
            for key, value in raw_labels.items()
        }
    if "samples" not in obj:
        raise _input_error("NATHIST000", "series requires 'samples'", path)
    raw_samples = _require_list(obj["samples"], f"{path}.samples")
    samples = tuple(
        _parse_sample(sample, f"{path}.samples[{index}]")
        for index, sample in enumerate(raw_samples)
    )
    return Series(name=name, labels=labels, samples=samples)


def parse_document(raw: Any) -> Document:
    """Decode a JSON-compatible object into the canonical immutable document."""
    if isinstance(raw, list):
        raw = {"series": raw}
    obj = _require_mapping(raw, "$")
    declared_format = obj.get("format", FORMAT_ID)
    if not isinstance(declared_format, str):
        raise _input_error("NATHIST000", "'format' must be a string", "$.format")
    if declared_format not in {FORMAT_ID, "baysoz.nathist"}:
        raise _input_error(
            "NATHIST000",
            f"unsupported format '{declared_format}', expected '{FORMAT_ID}'",
            "$.format",
        )
    if "series" not in obj:
        raise _input_error("NATHIST000", "document requires a 'series' array", "$")
    raw_series = _require_list(obj["series"], "$.series")
    series = tuple(
        _parse_series(item, f"$.series[{index}]") for index, item in enumerate(raw_series)
    )
    layout: list[float] = []
    if "bucket_layout" in obj and obj["bucket_layout"] is not None:
        raw_layout = _require_list(obj["bucket_layout"], "$.bucket_layout")
        layout = [
            _number(value, f"$.bucket_layout[{index}]", allow_inf=True)
            for index, value in enumerate(raw_layout)
        ]
    return Document(series=series, bucket_layout=tuple(layout), format=declared_format)
