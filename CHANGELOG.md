# Changelog

All notable changes to `baysoz-nathist` are documented here.
Format based on Keep a Changelog. Baysöz Labs <baysozlabs@proton.me>.

## [0.1.0] - 2026-12-05

### Added

- Offline native-histogram geometry validator for Prometheus schemas `[-4, 8]`.
- Zero-bucket, span growth, ordering, bounds and count-invariant checks.
- Classic cumulative bucket validation and `+Inf` tail enforcement.
- Dual-encoding differential checks:
  - total count mismatch,
  - sum mismatch,
  - fabricated `+Inf`-only classic view,
  - distribution drift warning.
- Schema-aware counter-reset classifier that merges downscale/upscale transitions
  before comparing buckets, avoiding false resets.
- Native quantile estimation with logarithmic interpolation in exponential buckets.
- Native-to-classic projection with configurable `le` layout.
- Quantile-fidelity budget gate (`--max-rel-delta`).
- CLI commands: `validate`, `quantile`, `convert`, `reset`.
- Deterministic text, JSON and SARIF 2.1.0 output.
- Exit code contract: `0` pass, `1` gate failure, `2` input/usage error.
- 40+ tests covering geometry, reset merging, quantile arithmetic, differential
  conversion, SARIF structure and every CLI exit path.
- Adversarial fixtures for invalid geometry, fabricated `+Inf`, true resets and
  scale-compatible resets.
- Documentation: README, MARKET_RESEARCH, ARCHITECTURE, SECURITY, PLAN.
- CI workflow with pytest, Ruff `E,F,W,S,B`, and Semgrep `p/default`.

### Security

- Zero runtime dependencies.
- No network, subprocess, `eval`, `exec` or `pickle`.
- Strict parser fails closed with code `2` on malformed input.

[0.1.0]: https://github.com/yazilimbaysoz-svg/baysoz-nathist/releases/tag/v0.1.0
