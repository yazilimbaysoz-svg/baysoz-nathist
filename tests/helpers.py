"""Baysöz Labs <baysozlabs@proton.me> test suite."""

from __future__ import annotations

from typing import Any


def native_sample(
    buckets: list[list[float]],
    *,
    schema: int = 0,
    zero_threshold: float = 0.0,
    zero_count: int = 0,
    count: int | None = None,
    total_sum: float = 1.0,
) -> dict[str, Any]:
    if count is None:
        count = zero_count + sum(int(bucket[2]) for bucket in buckets)
    return {
        "native": {
            "schema": schema,
            "zero_threshold": zero_threshold,
            "zero_count": zero_count,
            "count": count,
            "sum": total_sum,
            "buckets": buckets,
        }
    }
