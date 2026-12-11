# DataSentinel — Source-aware data and ML drift diagnostics

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57) ![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E) ![Status](https://img.shields.io/badge/Status-research%20prototype-orange)

A reproducible, local-first data pipeline for late-delivery prediction, data contract enforcement and source-level model drift diagnostics. The differentiating mechanism is **Source-Aware Counterfactual Replay (SACR)**: substitute one group of upstream features at a time using historical records matched by region, and measure whether the prediction distribution moves toward its reference distribution.

[Architecture](#architecture) · [Quick start](#run-locally) · [Methods](#methods) · [Benchmarks](#measured-results) · [Roadmap](#roadmap)

## FraudLens ML

A separate [fraud-review project](docs/fraudlens.md) uses chronological validation, three candidate methods, equal reviewer capacity and a replay-safe human queue. It reports when ML does **not** reliably beat tuned rules. Synthetic data only.

## Architecture

```mermaid
flowchart LR
    A[Orders] --> D[(Bronze raw events)]
    B[Carrier] --> D
    C[Warehouse] --> D
    L[Offline labels] --> D
    D --> V[Data contracts and join checks]
    V --> Q[(Quarantine)]
    V --> S[(Silver joined features)]
    S --> M[Classifier]
    M --> G[(Gold predictions)]
    S --> R[Source replay and feature PSI]
    G --> R
    R --> E[JSON evidence and HTML report]
```

## Run locally

Python 3.11 or 3.12 recommended. No external data, API keys or services required.

```bash
git clone https://github.com/punith2625158-afk/datasentinel.git
cd datasentinel
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m datasentinel
python -m pytest -q
python -m datasentinel.benchmark
```

Open `data/report.html` in a browser. The benchmark summary and local test environment are included in `examples/`. The database preserves raw payloads, data contract failures, joined data, predictions and diagnostics. Reusing an identical batch ID and content is idempotent; a changed payload under the same ID is rejected.

## Methods

- Synthetic order, carrier and warehouse feeds and offline outcome labels.
- Transactional Bronze/Silver/Gold ETL, strict joins, missing/duplicate key and range checks, quarantine and batch fingerprints.
- HistGradientBoostingClassifier trained on separate synthetic training data; ROC-AUC and Brier score evaluated against held-out labels.
- Population Stability Index (PSI) computed from reference quantile bins with pseudocount smoothing; 0.2 is an experimental threshold, not a universal rule.
- Repeated source-specific replay using region-matched reference donors; rank sources by mean reduction in score PSI. Candidate is emitted only when score PSI triggers an alert and the top source improves every replay. The observed replay range is not a confidence interval.
- Independent feature PSI alerts identify upstream changes even when model predictions remain stable.

## Measured results

Ten independent seeds, each with 600 orders per scenario, generated 30 fault scenarios and 10 clean scenarios (24,000 evaluation orders, not production traffic). Three intentionally large synthetic fault types were tested.

| Metric | Result |
|---|---:|
| Correct source included in feature-level alert | 30/30 |
| Score drift detected | 22/30 |
| Correct replay candidate | 22/30 |
| Clean batches with score or feature alert | 0/10 |
| Automated tests | 7 passed locally |

These findings are reproducible using the benchmark command. The results do **not** establish superiority over other diagnosis methods. Feature PSI alone found all injected sources; replay adds evidence about model-output sensitivity, not demonstrated improvement in source localization. No causal inference or automatic repair is claimed.

## Project layout

```text
datasentinel/
├── datasentinel/
│   ├── core.py            # ETL, model, PSI and SACR
│   ├── benchmark.py       # Multi-seed evaluation
│   ├── report.py          # Offline HTML report
│   └── __main__.py        # Command-line demo
├── tests/test_core.py
├── examples/
├── .github/workflows/ci.yml
├── requirements.txt
└── README.md
```

## Roadmap

- [x] Local transactional pipeline, source contracts and quarantine
- [x] Classifier evaluation, feature drift and prediction drift diagnostics
- [x] Source-group counterfactual replay and deterministic benchmark
- [ ] Real datasets and realistic correlated/multi-source faults
- [ ] Comparison against feature-only, permutation and conditional-imputation baselines
- [ ] Parquet/object storage, DuckDB or PostgreSQL, dbt and orchestration
- [ ] Delayed labels, model registry and production monitoring
- [ ] Streaming ingestion and backfill support where justified by workload

## Limitations

This is an offline synthetic research prototype, not a distributed or production data platform. Labels are joined at ingestion for offline evaluation, not available at prediction time in a real system; they are excluded from model features. Historical donor replacement can break dependencies across source groups, and legitimate population changes can trigger alerts. Source groups and threshold are manually chosen. The replay process ranks hypotheses; it does not demonstrate causality or recommend production repairs. Novelty and patentability are unverified. Local tests passed; consult the Actions tab for GitHub CI status.

## Experimental v1.1: lineage contracts and joint donor replay

`datasentinel.lineage.LineageMonitor` fits two declared cross-source conditional contracts on a separate training dataset: carrier ETA as a function of distance and carrier load, and warehouse pick time as a function of item count and backlog. It compares residual distributions against held-out reference data. When the orders anchor shifts marginally, downstream residual-only alerts are flagged as ambiguous. Joint replay evaluates all nonempty subsets of carrier and warehouse using shared reference donors matched by region and nearest order anchors. Replay remains a model-sensitivity diagnostic, not causal identification; it cannot replay the order anchors themselves.

Run `python -m datasentinel.lineage_benchmark` to reproduce 24 clean/fault scenarios, 600 evaluation orders each (14,400 scenario-record exposures, not unique orders). Within each seed the clean and corrupted batches share the same underlying rows. Each fault permutes source payloads within region while preserving empirical marginal distributions. Exact faulty-source-set matches: marginal PSI 0/18, original single-source SACR 0/18, lineage contracts 18/18. Clean-batch alerts: marginal PSI 0/6; lineage contracts 0/6. These are deliberately constructed faults targeting known dependency contracts, not a broad real-world or unseen fault-type validation. The original replay emits at most one source so cannot exactly match a two-source fault. The result establishes usefulness of the residual contracts on this fault family, not a benefit attributable to joint replay alone. 9 tests passed locally; seed-level evidence is in `examples/lineage-benchmark.json`. The core pipeline remains unchanged, and the new monitor runs through the experimental benchmark module.

Related work: causal distribution-change attribution and conditional mechanisms are already studied in Budhathoki et al., 2021 (https://proceedings.mlr.press/v130/budhathoki21a.html) and DoWhy (https://www.pywhy.org/dowhy/main/user_guide/causal_tasks/root_causing_and_explaining/distribution_change.html). The implemented contract and shared-donor workflow is domain-specific and novelty is unverified.

## v1.1.1 reliability patch

- Gold publication requires an exact ingested order-ID set and one finite probability per order. Invalid or incomplete batches cannot replace valid predictions or reports. Writes are transactional.
- PSI handles binary and constant reference distributions separately and rejects empty/nonfinite inputs. A positive replay count is required.
- SQLite connections are closed deterministically.
- Five new regression cases passed; the patched local package passed 14 tests in total. Historical benchmark data is retained and has not been rerun for this patch. The revised low-cardinality PSI uses pseudocount smoothing and is not a calibrated hypothesis test.

## Prediction-time ingestion

The default `Store.ingest(batch, feeds)` retains strict offline training behavior. For inference without outcomes, call `Store.ingest(batch, feeds, require_labels=False)` with orders, carrier and warehouse feeds, optionally including a partial labels feed. Predictions and drift diagnostics cover all fully joined feature records. AUC and Brier are evaluated only on available labels; unavailable metrics are null and displayed as N/A. Coverage is reported as labeled_rows. Missing outcomes are not negative examples. Prediction-mode batch IDs cannot be reused as offline training batch IDs. This is not yet delayed-label backfill or a production feature store: new labels require a separate batch/version, and partial-label metrics may be selection biased.
