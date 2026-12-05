# Security policy

Baysöz Labs <baysozlabs@proton.me>

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |
| < 0.1 | No |

## Reporting a vulnerability

Email **baysozlabs@proton.me** with:

- affected version or commit,
- a minimal reproducer input document,
- observed and expected behaviour,
- impact assessment (confidentiality, integrity, availability).

Please do not open a public issue for memory-safety, denial-of-service or
supply-chain concerns before a fix is available. We aim to acknowledge reports within
72 hours and to publish a coordinated fix and credit.

## Threat model

`baysoz-nathist` is an offline, single-process CLI/library that reads one local JSON
document and writes text/JSON/SARIF to stdout or stderr. It is designed for CI runners
and air-gapped environments.

### Trust boundaries

1. **Input document** — untrusted. May be large, deeply nested, numerically extreme or
   adversarial.
2. **Process environment** — not used for verdicts. No secrets are read.
3. **Output consumer** — trusts deterministic findings; SARIF is consumed by code
   scanning dashboards.

### In-scope properties

- No network sockets, DNS, HTTP or telemetry.
- No shell execution, subprocesses or dynamic `eval`/`exec`/`pickle`.
- No file writes except stdout/stderr and the caller's own redirection.
- No dependency on third-party runtime packages.
- Findings must not echo secrets; only caller-supplied labels and numeric metadata.
- Malformed input must fail closed with exit code `2`, never with a fabricated pass.

### Out of scope

- Availability of the host CI runner or shell.
- Caller-supplied shell redirection (for example `> nathist.sarif`).
- A compromised Python interpreter or standard library.
- Semantic correctness of the telemetry producer itself; this tool validates a
  representation, not the truth of the measured latency.

## Hardening notes

- Parsing is strict and rejects non-integral counts, non-finite bounds and unknown
  formats.
- Arithmetic uses Python integers for counts, avoiding unsigned overflow.
- Quantile ordering is explicit; no sorting depends on hash randomization.
- SARIF output includes stable partial fingerprints and explicit attribution.
- The recommended deployment is a pinned virtual environment built with `uv` from a
  lockfile, run with the minimum filesystem permissions required to read the input.

## Supply chain

- Runtime dependency set is empty.
- Development dependencies (`pytest`, `ruff`, `semgrep`) are pinned by the project
  extras and installed in CI.
- CI uses `astral-sh/setup-uv`, `actions/checkout` and `actions/setup-python`.
- Releases should be built from a signed tag and published with provenance where the
  hosting platform supports it.
