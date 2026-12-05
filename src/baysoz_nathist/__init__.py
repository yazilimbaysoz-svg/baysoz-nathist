"""baysoz-nathist: native-histogram conformance and quantile-fidelity oracle.

Baysöz Labs <baysozlabs@proton.me>
"""

from __future__ import annotations

from .model import (
    Bucket,
    ClassicBucket,
    ClassicHistogram,
    Document,
    NativeHistogram,
    Sample,
    Series,
    parse_document,
)
from .quantile import classic_quantile, native_quantile, project_to_classic
from .validate import validate_document

__all__ = [
    "Bucket",
    "ClassicBucket",
    "ClassicHistogram",
    "Document",
    "NativeHistogram",
    "Sample",
    "Series",
    "__version__",
    "classic_quantile",
    "native_quantile",
    "parse_document",
    "project_to_classic",
    "validate_document",
]

__version__ = "0.1.0"
__author__ = "Baysöz Labs"
__email__ = "baysozlabs@proton.me"
__attribution__ = "Baysöz Labs <baysozlabs@proton.me>"
