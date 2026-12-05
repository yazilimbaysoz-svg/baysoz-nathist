# Market research: native-histogram interoperability is the next observability gap

Baysöz Labs <baysozlabs@proton.me>
Research window: 2026-12-05, using live GitHub repository, issue and enhancement data.

## 1. Executive decision

Build **baysoz-nathist**, an offline native-histogram geometry, reset and
quantile-fidelity oracle for Prometheus and OpenTelemetry pipelines.

The tool is a production CLI and Python library. It validates exponential histogram
geometry against the declared schema, distinguishes true counter resets from schema
scale artifacts, detects fabricated `+Inf`-only classic views, and measures whether a
classic bucket layout preserves the quantile precision an SLO depends on. It emits
deterministic text, JSON and SARIF 2.1.0 for CI.

This is not a toy linter and not a duplicate of an existing Baysöz Labs oracle. The
existing catalogue covers semantic conventions, wire conformance, relabeling, recording
rules, alert routing, PromQL, OTTL, OTLP profiles and cardinality. None of them model
the native histogram lattice, schema-aware counter resets, or native-to-classic
quantile fidelity.

## 2. Live ecosystem evidence

Star counts were read from the GitHub API on 2026-12-05. Issue counts are live comment
counts at the same time.

| Ecosystem component | Stars | Why it matters |
| --- | ---: | --- |
| `prometheus/prometheus` | 68,193 | Reference implementation of native histograms and `histogram_quantile` |
| `kubernetes/kubernetes` | 128,925 | Native histograms are entering Kubernetes core metrics |
| `grafana/grafana` | 78,465 | Primary visualization/query surface for histogram data |
| `VictoriaMetrics/VictoriaMetrics` | 18,330 | Independent TSDB with its own histogram interoperability constraints |
| `open-telemetry/opentelemetry-collector-contrib` | 5,077 | Conversion and export boundary where native histograms are often mangled |

### 2.1 Kubernetes is standardizing native histograms

- **kubernetes/enhancements#5808 — “Native Histogram Support for Kubernetes Metrics”**
  (open, 46 comments, alpha targeted at v1.36):
  <https://github.com/kubernetes/enhancements/issues/5808>
- The KEP text explicitly proposes supporting Prometheus native histograms for
  `k/k` metrics and tracks Alpha v1.36.

When the control plane emits native histograms, every metrics backend, dashboard and
recording rule in the path must agree on geometry. A malformed schema or span offset
is no longer confined to one exporter.

### 2.2 Prometheus is still fixing native-histogram edge cases

- **prometheus/prometheus#20646** (open): native-only histograms produce fabricated
  `+Inf` bucket series when `scrape_native_histograms` is disabled, yielding
  `metric_bucket{le="+Inf"}` with the total count but no distribution.
  <https://github.com/prometheus/prometheus/issues/20646>
- **prometheus/prometheus#20505** (open): `textparse` must validate span offsets for
  every native histogram, including a negative offset in a non-first span.
  <https://github.com/prometheus/prometheus/issues/20505>
- **prometheus/prometheus#20650** (open): `otlptranslator` native histogram
  `NoRecordedValue` staleness marker is still being corrected.
  <https://github.com/prometheus/prometheus/issues/20650>
- **prometheus/prometheus#20236** (open): scrape path must append native histogram
  stale markers.
  <https://github.com/prometheus/prometheus/issues/20236>
- **prometheus/prometheus#17396** (open): change the default of
  `scrape_native_histograms` and `send_native_histograms` to `true`.

### 2.3 The OpenTelemetry Collector has open scale and conversion bugs

- **open-telemetry/opentelemetry-collector-contrib#53271** (open): exponential
  histogram scale downscales trigger **false resets** in
  `processor/metricstarttime`, because `IsResetExponentialHistogram` treats any scale
  change as a reset.
  <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53271>
- **#53921** (open): resolution loss due to spec incompliance when building zero-value
  exponential histograms.
  <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53921>
- **#53275** (open): Prometheus remote-write receiver must validate native histograms,
  route `METRIC_TYPE_GAUGEHISTOGRAM`, and report `Written` headers for dropped float
  and gauge histograms.
  <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53275>
- **#53377** (open): Prometheus exporter must preserve exemplars when accumulating
  delta histograms.
- **#53276** (open): Remote Write 2.0 stateless validation is incomplete.

The false-reset bug is the clearest product signal: a correct detector must merge
samples onto the coarser schema before declaring a reset. A naive schema-equality check
cannot do this. `baysoz-nathist` implements the correct merge.

## 3. User pain points

### 3.1 Platform/SRE teams

- A dashboard silently changes shape after a collector or Prometheus upgrade.
- `histogram_quantile` returns plausible but wrong p99 values because the classic
  bucket layout is too coarse.
- A deployment restart is indistinguishable from a schema downscale in an alerting
  pipeline, causing false pages and reset annotations.

### 3.2 Observability platform engineers

- They maintain conversion paths between OTLP exponential histograms, Prometheus
  remote write, classic `le` buckets and vendor APIs.
- They need a diffable artifact that can gate a migration PR without standing up a
  Prometheus, Collector and Grafana stack.
- They cannot send production telemetry to a SaaS tool for validation in regulated or
  air-gapped environments.

### 3.3 Application teams

- They choose histogram bucket boundaries by intuition and cannot prove the layout is
  precise enough for an SLO.
- They cannot reproduce a native-histogram regression from a support ticket without a
  full observability stack.

## 4. Competitive and internal gap analysis

| Capability | Existing Baysöz oracles | baysoz-nathist |
| --- | --- | --- |
| OTel semantic conventions | `baysoz-metriccanon`, `baysoz-semconvproof` | Not a goal |
| OTLP/OpenMetrics wire text | `baysoz-openmetricscanon`, `baysoz-logcanon` | Native lattice only |
| Prometheus remote write | `baysoz-rwcanon` | Encoding-agnostic geometry, not protobuf |
| Prometheus relabel/recording rules | `baysoz-relabelproof`, `baysoz-rulegraph` | Not rule evaluation |
| Cardinality | `baysoz-cardinalis` | Not cardinality |
| Profiling | `baysoz-profilediff`, `baysoz-profilecanon` | Not pprof/OTLP profiles |
| **Native histogram schema geometry** | none | **Yes** |
| **Schema-aware false-reset detection** | none | **Yes** |
| **Native ↔ classic quantile fidelity budget** | none | **Yes** |
| **Fabricated `+Inf` differential** | none | **Yes** |
| **SARIF gate for histogram interop** | none | **Yes** |

The closest conceptual tools are one-off scripts inside exporters, or dashboards that
visualize histograms after the data has already been accepted. They are not
deterministic CI gates and they do not model the merge-before-reset invariant.

## 5. Why now (2026–2027)

1. Native histograms are graduating from experimental to default in the Prometheus
   ecosystem (`#17396`).
2. Kubernetes is standardizing them for control-plane metrics (`KEP #5808`, alpha
   v1.36).
3. The OpenTelemetry Collector is actively fixing reset and conversion semantics
   (`#53271`, `#53921`, `#53275`), which means migration churn is happening now.
4. Vendors and managed Prometheus services are adding native-histogram ingestion, but
   the interoperability test surface is immature.
5. Regulated and air-gapped environments cannot use hosted telemetry validators.

A deterministic offline oracle is the cheapest way to make migrations safe before data
reaches production dashboards.

## 6. Product scope

### In scope

- Prometheus native histogram schemas `[-4, 8]` with exponential boundaries.
- Zero bucket geometry and zero-threshold compatibility.
- Native count invariants and span/growth checks.
- Classic cumulative bucket validation.
- Dual-encoded differential checks: count, sum, `+Inf`, distribution drift.
- Scale-aware reset classification across schema downscale and upscale.
- Native quantiles with logarithmic interpolation, classic projection, and
  relative-error budgets.
- Deterministic text, JSON and SARIF 2.1.0 output.
- Zero runtime dependencies and no network access.

### Explicit non-goals

- Reimplementing the Prometheus TSDB, query engine or remote-write protobuf stack.
- Fetching live metrics from a Prometheus or Collector endpoint.
- OTLP protobuf decoding (covered by wire-conformance oracles in the catalogue).
- Dashboard rendering, alert routing, or cardinality estimation.
- Any LLM, local model, database, daemon, or cloud service.

## 7. Rules and rationale

| Code | Failure mode prevented |
| --- | --- |
| NATHIST001 | Mislabelled schema makes every boundary comparison meaningless |
| NATHIST002 | Negative zero threshold inverts the zero bucket |
| NATHIST003 | Fractional/negative counts break cumulative arithmetic |
| NATHIST004 | Inverted/infinite bounds corrupt projection |
| NATHIST005 | Overlap/duplicate spans double-count observations |
| NATHIST006 | Wrong growth factor means the span encoding is corrupt |
| NATHIST007 | Count invariant mismatch creates phantom observations |
| NATHIST008 | Zero-bucket overlap double-counts small values |
| NATHIST009 | Non-monotonic classic buckets make `histogram_quantile` undefined |
| NATHIST010 | Truncated `+Inf` tail hides observations |
| NATHIST011 | Invalid `le` boundary breaks query semantics |
| NATHIST101–103 | Native and classic views disagree, or distribution was flattened |
| NATHIST104 | Conversion drift silently reduces quantile accuracy |
| NATHIST201 | True reset is distinguished from a scale artifact |
| NATHIST301 | Bucket layout cannot meet the SLO quantile error budget |
| NATHIST302 | Empty histogram must not fabricate a quantile |

## 8. Success criteria

- A migration PR can fail CI with a single, actionable SARIF finding.
- A schema downscale/upscale produces **zero** false reset findings.
- A fabricated `+Inf`-only view fails with `NATHIST103`.
- A classic layout that misses the configured quantile budget fails with `NATHIST301`.
- The suite runs offline in under a second on a standard CI runner with zero runtime
  dependencies.

## 9. Sources

All URLs accessed 2026-12-05.

- <https://github.com/kubernetes/enhancements/issues/5808>
- <https://github.com/prometheus/prometheus/issues/20646>
- <https://github.com/prometheus/prometheus/issues/20505>
- <https://github.com/prometheus/prometheus/issues/20650>
- <https://github.com/prometheus/prometheus/issues/20236>
- <https://github.com/prometheus/prometheus/issues/17396>
- <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53271>
- <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53921>
- <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53275>
- <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53377>
- <https://github.com/open-telemetry/opentelemetry-collector-contrib/issues/53276>
