# PLAN

Baysöz Labs <baysozlabs@proton.me>

## Mission

Make native-histogram migrations provably safe in offline CI by shipping a
deterministic geometry, reset and quantile-fidelity oracle for Prometheus and
OpenTelemetry data.

## Release 0.1.0 — shipped

- [x] Evidence-based project selection from live GitHub issues and KEPs
- [x] Canonical immutable document model with strict JSON parser
- [x] Native schema geometry, zero-bucket, span and count invariants
- [x] Classic cumulative bucket validation
- [x] Native ↔ classic differential checks, including fabricated `+Inf`
- [x] Schema-aware reset classification (downscale/upscale, true reset, ambiguous)
- [x] Native quantiles with logarithmic interpolation
- [x] Classic projection and relative-error fidelity budget
- [x] Text, JSON and SARIF 2.1.0 output
- [x] CLI: `validate`, `quantile`, `convert`, `reset`, `--version`, `--help`
- [x] Enterprise documentation: README, MARKET_RESEARCH, ARCHITECTURE, SECURITY,
      CHANGELOG, LICENSE, CI workflow
- [x] Adversarial fixtures and exhaustive CLI tests
- [x] Zero runtime dependencies, Python 3.11–3.13

## Quality gates

All gates must pass with zero findings before publishing:

```bash
uv venv && uv pip install -e . && uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

The Supreme Grand Jury Tribunal then executes the built CLI against adversarial
fixtures and live-crafted inputs, verifying there are no stubs, no fabricated results
and no attribution gaps. Release requires unanimous pass.

## Release 0.2.0 — planned

- [ ] Accept Prometheus `/api/v1/query` matrix JSON directly (native `histograms` arrays)
- [ ] Accept OpenMetrics classic text exposition as a classic source
- [ ] Add exemplar-preservation checks for delta/cumulative conversions
- [ ] Add `--baseline` mode for CI drift comparison between two document versions
- [ ] Export a compact JUnit XML reporter for non-SARIF pipelines

## Release 0.3.0 — exploratory

- [ ] OTLP exponential histogram scale/offset normalization on the canonical model
- [ ] Custom-bucket (schema `-53`) support with an explicit rule profile
- [ ] Merge-tree visualization for schema transitions
- [ ] Policy packs for common SLO layouts (Prometheus defaults, gRPC, HTTP)

## Non-goals

- Running a Prometheus/Collector/Grafana stack
- Live scraping or remote write
- LLM-generated analysis
- Hosted service or telemetry upload
- Replacing wire-format conformance oracles already in the catalogue

## Release criteria

- 100% of tests pass; no skipped tests.
- Ruff `E,F,W,S,B` reports zero findings.
- Semgrep `p/default` reports zero findings.
- SARIF validates against the 2.1.0 schema shape.
- CLI `--version` and `--help` name Baysöz Labs and `baysozlabs@proton.me`.
- Every public file carries attribution.
- No runtime dependency outside the standard library.
