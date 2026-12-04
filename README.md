# DataSentinel — Source-aware data and ML drift diagnostics

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57) ![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E) ![Status](https://img.shields.io/badge/Status-research%20prototype-orange)

A reproducible, local-first data pipeline for late-delivery prediction, data contract enforcement and source-level model drift diagnostics. The differentiating mechanism is **Source-Aware Counterfactual Replay (SACR)**: substitute one group of upstream features at a time using historical records matched by region, and measure whether the prediction distribution moves toward its reference distribution.

[Architecture](#architecture) · [Quick start](#run-locally) · [Methods](#methods) · [Benchmarks](#measured-results) · [Roadmap](#roadmap)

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
