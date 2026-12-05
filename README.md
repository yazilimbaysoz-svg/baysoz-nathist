# baysoz-nathist

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-nathist/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-nathist/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![SARIF 2.1.0](https://img.shields.io/badge/SARIF-2.1.0-blueviolet)](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
[![Zero runtime deps](https://img.shields.io/badge/runtime%20deps-0-brightgreen)](pyproject.toml)

**Offline native-histogram geometry, counter-reset and quantile-fidelity oracle for
Prometheus and OpenTelemetry pipelines.**

Baysöz Labs · <baysozlabs@proton.me> · <https://github.com/yazilimbaysoz-svg/baysoz-nathist>

`baysoz-nathist` answers the questions that native histograms make hard:

- Is this exponential histogram geometrically valid for its declared schema?
- Did a schema downscale/upscale look like a counter reset to a naive detector?
- Did a native-to-classic conversion silently fabricate a `+Inf`-only distribution?
- Does a classic bucket layout preserve the quantile precision your SLOs promise?

It is deterministic, dependency-free at runtime, and designed for air-gapped CI.
No network calls, no telemetry, no services, no local models.

## Why this exists

Native histograms are moving from opt-in to default across the observability stack.
Kubernetes is graduating native histogram support for `k/k` metrics through KEP
[#5808](https://github.com/kubernetes/enhancements/issues/5808), while Prometheus and the
OpenTelemetry Collector are still closing correctness gaps around span offsets
([#20505](https://github.com/prometheus/prometheus/issues/20505)), fabricated `+Inf`
buckets ([#20646](https://github.com/prometheus/prometheus/issues/20646)), and false
resets during schema scale changes
([#53271](https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53271)).
Existing observability oracles validate semantic conventions or wire formats; none
provide a scale-aware, quantile-aware native-histogram interop gate. See
[docs/MARKET_RESEARCH.md](docs/MARKET_RESEARCH.md) for the full evidence trail.

## Install

```bash
uv venv
uv pip install -e .
# or, from a wheel/sdist
uv pip install .
```

Runtime requires Python 3.11+ and **zero third-party packages**.

## Quick start

```bash
# Geometry, invariants, dual-encoding and reset classification
nathist validate fixtures/valid_native.json

# Machine-readable gates
nathist validate fixtures/invalid_native.json --format json
nathist validate fixtures/invalid_native.json --format sarif > nathist.sarif

# Native vs classic quantile fidelity against an SLO error budget
nathist quantile fixtures/valid_native.json --layout 1,2,4,8 --max-rel-delta 0.10

# Project native histograms onto explicit classic buckets
nathist convert fixtures/valid_native.json --layout 1,2,4,8 --output openmetrics

# Prove that a schema downscale is not a counter reset
nathist reset fixtures/reset_scale_down.json
```

## Real CLI output

```text
$ nathist validate tests/fixtures/invalid_native.json
nathist 0.1.0 - Baysöz Labs <baysozlabs@proton.me>
Source: tests/fixtures/invalid_native.json
Series: 1 | Samples: 1
[ERROR] NATHIST005 broken_latency_seconds[0] bucket[1]: overlaps previous bucket at 2.0 at $.series[0].samples[0].native.buckets[1]
[ERROR] NATHIST005 broken_latency_seconds[0] bucket[3]: buckets are not sorted by lower bound at $.series[0].samples[0].native.buckets[3]
[ERROR] NATHIST006 broken_latency_seconds[0] bucket[0]: growth 3 != expected 2 for schema 0 at $.series[0].samples[0].native.buckets[0]
[ERROR] NATHIST006 broken_latency_seconds[0] bucket[3]: growth 9 != expected 2 for schema 0 at $.series[0].samples[0].native.buckets[3]
[ERROR] NATHIST007 broken_latency_seconds[0]: zero_count 5 + bucket counts 62 != total count 100 at $.series[0].samples[0].native
[ERROR] NATHIST008 broken_latency_seconds[0] bucket[3]: overlaps zero bucket [-0.5, 0.5] at $.series[0].samples[0].native.buckets[3]
Result: FAIL (6 errors, 0 warnings, 0 notes)
```

```text
$ nathist reset tests/fixtures/reset_scale_down.json
nathist 0.1.0 - Baysöz Labs <baysozlabs@proton.me>
Source: tests/fixtures/reset_scale_down.json
batch_duration_seconds[1] schema 1->0 count 40->40 scale_down_compatible FALSE-RESET-AVOIDED
Result: true_resets=0 false_resets_avoided=1
```

```text
$ nathist quantile tests/fixtures/valid_native.json --layout 1,2,4,8 --max-rel-delta 0.10
nathist 0.1.0 - Baysöz Labs <baysozlabs@proton.me>
Source: tests/fixtures/valid_native.json
series                               q        native       classic   rel_delta  bucket_width
http_request_duration_seconds      0.5             4             4           0      0.666667
http_request_duration_seconds      0.9        6.9644           7.2   0.0338285      0.666667
http_request_duration_seconds     0.99       7.88986          7.92  0.00381988      0.666667
http_request_duration_seconds      0.5       3.87594       3.90909  0.00855355      0.666667
http_request_duration_seconds      0.9        6.9343         7.175   0.0347117      0.666667
http_request_duration_seconds     0.99       7.88644        7.9175  0.00393785      0.666667
Result: PASS (0 errors, 0 warnings)
```

## Architecture at a glance

```text
JSON document (native + optional classic)
        |
        v
  src/baysoz_nathist/model.py        immutable, validated data model
        |
        +--> geometry.py             schema lattice, spans, counts, zero bucket
        +--> reset.py                coarsest-schema merge before monotonicity
        +--> quantile.py             log interpolation, classic projection, fidelity
        +--> differential.py         native-vs-classic count/sum/+Inf/drift
        |
        v
  validate.py  ->  sarif.py / cli.py  ->  text | JSON | SARIF 2.1.0
```

Detailed design, formulas and invariants are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Input format

```json
{
  "attribution": "Baysöz Labs <baysozlabs@proton.me>",
  "format": "baysoz.nathist/v1",
  "bucket_layout": [0.005, 0.01, 0.025, 0.05],
  "series": [
    {
      "name": "http_request_duration_seconds",
      "labels": {"service": "checkout"},
      "samples": [
        {
          "timestamp": 1700000000,
          "native": {
            "schema": 2,
            "zero_threshold": 0.001,
            "zero_count": 0,
            "count": 60,
            "sum": 2.5,
            "buckets": [[0.005, 0.005946, 10], [0.005946, 0.007071, 50]]
          },
          "classic": {
            "count": 60,
            "sum": 2.5,
            "buckets": [[0.005, 10], [0.01, 60], ["+Inf", 60]]
          }
        }
      ]
    }
  ]
}
```

- Native buckets are `[lower, upper, count]` (or objects) and must match the declared
  exponential schema.
- Classic buckets are cumulative `[le, count]` (or objects); use `"+Inf"` for the tail.
- A sample may carry native, classic, or both. Dual encoding activates differential rules.
- Series may contain multiple timestamped samples; reset classification runs across them.

## Rule catalogue

| Code | Severity | Meaning |
| --- | --- | --- |
| NATHIST001 | error | Schema outside `[-4, 8]` |
| NATHIST002 | error | Negative or non-finite zero threshold |
| NATHIST003 | error | Negative or non-integral count |
| NATHIST004 | error | Non-finite or inverted bucket bounds |
| NATHIST005 | error | Overlap, duplicate boundary, or unsorted buckets |
| NATHIST006 | error | Bucket growth violates the exponential schema |
| NATHIST007 | error | `zero_count + bucket counts != count` |
| NATHIST008 | error | Bucket overlaps the zero bucket |
| NATHIST009 | error | Classic bucket ordering or monotonicity violation |
| NATHIST010 | error | Classic `+Inf` or cumulative count mismatch |
| NATHIST011 | error | Invalid classic boundary |
| NATHIST101 | error | Native/classic total count mismatch |
| NATHIST102 | error | Native/classic sum mismatch |
| NATHIST103 | error | Fabricated `+Inf`-only classic view |
| NATHIST104 | warning | Native projection and classic distribution drift |
| NATHIST201 | warning | True counter reset after schema-aware merge |
| NATHIST301 | error | Quantile relative-error budget exceeded |
| NATHIST302 | warning | Quantile requested on an empty histogram |

## Verdict semantics

- Exit `0`: no errors (warnings only, unless `--strict`).
- Exit `1`: at least one error, a warning under `--strict`, or a true reset with
  `reset --fail-on-reset`.
- Exit `2`: input or usage failure (missing file, invalid JSON, bad quantile/layout).

## Quality gates

```bash
uv venv && uv pip install -e . && uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

The test suite covers geometry, reset merging, quantile arithmetic, differential
conversion, SARIF structure and every CLI exit path, including live adversarial fixtures.

## Security

Offline by design. See [SECURITY.md](SECURITY.md) for the threat model and reporting
process. No credentials, no network, no shell execution, no `eval`.

## License

MIT © 2026 Baysöz Labs <baysozlabs@proton.me>. See [LICENSE](LICENSE).
