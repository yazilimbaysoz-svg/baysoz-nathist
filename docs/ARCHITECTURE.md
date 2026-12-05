# Architecture

Baysöz Labs <baysozlabs@proton.me>

## 1. Design principles

1. **Offline and deterministic.** No network, no clocks, no randomness, no ambient
   state. The same bytes always produce the same findings in the same order.
2. **Zero runtime dependencies.** Python 3.11+ standard library only. This keeps the
   oracle deployable in minimal CI images and air-gapped runners.
3. **Canonical model first.** Parsing produces immutable dataclasses; every validator
   operates on the model, never on raw JSON.
4. **Rules are data.** Findings carry registered rule metadata, which makes text, JSON
   and SARIF rendering a pure function of the finding list.
5. **Honest arithmetic.** Empty histograms return `null`/`nan`, not zero. Conversion
   assumptions are explicit and documented.

## 2. Package layout

```text
src/baysoz_nathist/
  __init__.py        public API and attribution
  __main__.py        python -m entry point
  errors.py          NathistInputError (code, message, JSON path)
  model.py           immutable document model + strict parser
  rules.py           rule registry, Finding, deterministic sort
  geometry.py        native/classic geometry and invariant validation
  reset.py           schema-aware counter-reset classification
  quantile.py        native quantiles, classic projection, fidelity
  differential.py    native-vs-classic dual-encoding checks
  validate.py        document-level orchestration
  sarif.py           SARIF 2.1.0 renderer
  cli.py             argparse CLI, text/JSON/SARIF rendering
```

The test tree mirrors the modules and adds adversarial fixtures under `tests/fixtures`.

## 3. Data model

```text
Document
  format: "baysoz.nathist/v1"
  bucket_layout: tuple[float]
  series: tuple[Series]
    name, labels, samples
      timestamp
      native: NativeHistogram | None
        schema, zero_threshold, zero_count, count, sum, buckets
      classic: ClassicHistogram | None
        count, sum, buckets (cumulative le)
```

Native buckets are explicit `(lower, upper, count)` values. This avoids depending on
protobuf spans while still allowing the validator to reconstruct the exponential
lattice from the declared schema. Classic buckets are cumulative `(le, count)`.

Parsing is strict on types (numbers are not strings, counts are integral) but tolerant
of two common authoring conveniences: a top-level series array, and dictionary bucket
entries.

## 4. Geometry

For schema `s`, the exponential growth factor is

```text
g(s) = 2 ** (2 ** -s)
```

For every native bucket, the validator checks that the measured growth matches `g(s)`
within `1e-6` relative tolerance. Positive buckets use `upper / lower`; negative
buckets use `lower / upper` (both are positive). This catches mislabelled schemas,
corrupted spans and custom-bucket histograms presented as exponential.

Additional invariants:

- schema in `[-4, 8]`;
- `lower < upper` and both finite;
- strictly increasing lower bounds with no overlap (gaps are legal: empty buckets are
  elided);
- no bucket overlaps `[-zero_threshold, +zero_threshold]`;
- `count == zero_count + sum(bucket.count)` exactly.

Classic validation enforces finite/non-negative `le`, strict ordering, no duplicates,
non-decreasing cumulative counts, no bucket after `+Inf`, and `+Inf == count`.

## 5. Schema-aware reset classification

A native histogram may change schema between scrapes. Downscaling merges buckets;
upscaling subdivides them. Comparing bucket arrays directly produces false resets.

Algorithm:

1. If total `count` decreased, classify `true_reset`.
2. If schema is unchanged, compare same-index bucket counts. Any decrease is a
   `true_reset`; otherwise `monotonic`.
3. If schema changed and zero thresholds are compatible:
   - choose `target = min(previous.schema, current.schema)` (the coarser lattice);
   - merge both samples onto `target`;
   - union the merged bucket keys and compare counts;
   - if any merged count decreased, classify `true_reset`;
   - otherwise classify `scale_down_compatible` or `scale_up_compatible` and set
     `false_reset_avoided = true`.
4. If zero thresholds are incompatible, classify `ambiguous_zero_threshold` rather than
   guessing.

Bucket index reconstruction uses `round(log2(boundary) / 2**-schema)` and floor
division by `2**(source_schema - target_schema)`, which is exact for nested lattices.

This directly addresses the class of bug described in
`opentelemetry-collector-contrib#53271`.

## 6. Quantiles and projection

### 6.1 Native quantile

Rank is `q * count`, walked from negative buckets, through the zero bucket, into
positive buckets. Within an exponential bucket the estimator interpolates
logarithmically in magnitude:

```text
positive:  lower * (upper/lower) ** fraction
negative:  -( |lower| * (|upper|/|lower|) ** fraction )
zero:      -zt + fraction * 2zt
```

This reflects the log-spaced geometry that native histograms encode.

### 6.2 Classic projection

For each classic boundary `le`, cumulative mass is:

- zero bucket: linear fraction of `[-zt, zt]` at or below `le`;
- each native bucket: 0 below, full count above, linear overlap in between.

The projection always ends with `+Inf = count`, which prevents fabricated tails.
Integer output is rounded and clamped to be monotonic; fidelity arithmetic keeps floats.

### 6.3 Fidelity budget

For each requested quantile `q`:

```text
native  = native_quantile(hist, q)
classic = classic_quantile(project_to_classic(hist, layout), q)
rel     = |classic - native| / |native|
```

`--max-rel-delta` turns this into a CI gate (`NATHIST301`). The tool also reports the
relative width of the native bucket that contains `q`, so teams can reason about the
resolution limit independently of the point estimate.

## 7. Differential checks

When a sample carries both native and classic encodings:

- total count must match (`NATHIST101`);
- sums must match within `1e-6` relative tolerance (`NATHIST102`);
- a classic view with no finite buckets while the native view has distribution data is
  a fabricated `+Inf`-only view (`NATHIST103`);
- projected cumulative counts must not drift from declared classic buckets by more than
  `max(2, 2% of count)` (`NATHIST104`, warning).

The fabricated-`+Inf` rule mirrors `prometheus/prometheus#20646`.

## 8. Rendering and exit semantics

- Text: human-readable lines with attribution, source, findings and a verdict.
- JSON: tool metadata, findings, severity summary, and command-specific observations.
- SARIF 2.1.0: only used rules are emitted, rules are sorted by id, results preserve
  deterministic ordering, and every result carries a stable partial fingerprint.

Exit codes: `0` pass, `1` error/warning-as-error/true-reset-under-flag, `2` input or
usage failure.

## 9. Determinism and performance

- All collections that reach output are sorted with explicit keys.
- Floating-point operations are pure and platform-stable for the operations used.
- No file, clock, locale, environment or network input affects verdicts.
- The model is O(buckets) per sample; reset analysis is O(samples × buckets).
- The full test suite runs in under a second on a standard runner.

## 10. Security posture

- No `eval`, `exec`, `pickle`, `subprocess`, `socket` or dynamic import.
- JSON only; no YAML alias or deserialization gadget surface.
- Findings never include raw secrets; they include counts, schemas, boundaries and
  labels supplied by the caller.
- CI runs lint, test and Semgrep gates. See `SECURITY.md`.

## 11. Extensibility

- New rules: add a `Rule` to `rules.py`, emit via `finding(code, ...)`, and the SARIF
  renderer picks it up automatically.
- New output formats: consume `sort_findings()`; do not re-order results.
- New input encodings: extend `model.py` into the same immutable model so every
  validator and rule remains shared.
