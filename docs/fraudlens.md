# FraudLens ML · Budgeted fraud review

**Decision:** keep the tuned rules as the reference policy; the models did not show a reliable improvement at equal reviewer capacity. FraudLens is a synthetic, human-in-the-loop portfolio project, not a live fraud service.

## What it demonstrates

A team has time for only **12 reviews per 360 transactions each day**. FraudLens replays the same held-out traffic against a tuned rules baseline, logistic regression and histogram gradient boosting. It seats the best validation method in the demo queue and preserves all alternatives in the report. Reviewers can close or escalate cases in an idempotent SQLite queue; neither action blocks or changes a payment.

```mermaid
flowchart LR
    A[Synthetic events] --> B[Event-time feature allowlist]
    B --> C[Train models on past days]
    C --> D[Select rules profile and champion on validation]
    D --> E[Stable and shifted holdouts]
    E --> F[Equal daily review budget]
    F --> G[Metrics and offline HTML]
    F --> H[Idempotent review queue]
    H --> I[Human decision]
```

## Reproduce

From the DataSentinel root, use Python 3.12 and install the repository requirements.

```sh
python -m pip install -r requirements.txt
python -m datasentinel.fraud demo --out data/fraudlens
python -m pytest tests/test_fraud.py -q
```

Open `data/fraudlens/report.html` for the comparison and factual sample cases. The demo writes the shifted holdout queue for the **first seed**. Query and review that queue:

```sh
python -m datasentinel.fraud queue data/fraudlens/reviews.sqlite
python -m datasentinel.fraud decide data/fraudlens/reviews.sqlite EVENT_ID escalated
```

Replace `EVENT_ID` with an ID from the first command. Rerunning exactly the same replay doesn't duplicate cases or overwrite decisions. Use a new output directory after changing the first seed, budget or code version; a conflicting replay fails rather than silently changing stored evidence. The HTML summary is a snapshot, not a live admin portal.

## Evaluation contract

- Three seeded streams, each with 37,800 synthetic transactions over 105 days. Training: days 0–43. Validation: days 44–62. Stable holdout: days 63–83. Shifted holdout: days 84–104. The shifted generator changes device/velocity distributions and fraud relationships. No metric below uses training rows.
- Train-only scaling for logistic regression; frozen HistGradientBoosting configuration. Validation chooses one of amount, velocity, mixed or risk-flag rules and then the competing method that catches the most frauds within the daily budget. Ties favor rules, then logistic regression, then boosting.
- Labels and a deliberately misleading future chargeback oracle are absent from the feature matrix; test mutates both and verifies features do not move. Prior-hour count is an input assumed available at event time, not a claim of a point-in-time feature store.
- Select 12 per day, sorting equal scores by event ID. This is **end-of-day batch triage**, not online authorization. At the same budget, raw catches make comparisons easy to interpret. Report includes precision/recall at budget, average precision, Brier score for model outputs and flagged legitimate high-value cases. The paired day bootstrap compares the selected policy with tuned rules for one fitted seed and assumes days can be resampled; it doesn't include model-fit uncertainty.
- Queue evidence shows observations only. It does not reveal future labels, assert causality or use an LLM. Concurrent final decisions use one atomic conditional write; only the first survives.

## Measured results

Three seed holdouts pooled for readability, **756 reviews per model per regime**. Generator and model assumptions are synthetic. Recorded with scikit-learn 1.8.0; see [benchmark JSON](../examples/fraudlens_metrics.json) for per-seed results.

| Policy | Stable fraud caught / total | Shifted fraud caught / total |
|---|---:|---:|
| Tuned rules | 65 / 184 (35.3%) | 96 / 247 (38.9%) |
| Logistic regression | 61 / 184 (33.2%) | 106 / 247 (42.9%) |
| Gradient boosting | 45 / 184 (24.5%) | 89 / 247 (36.0%) |
| Validation-selected policy | 67 / 184 (36.4%) | 99 / 247 (40.1%) |

Rules won validation on two seeds; logistic regression won on the third. On that third seed the 95% day-bootstrap interval crossed zero in both holdouts. Logistic regression caught ten extra shifted cases when pooled, but did worse in the stable set. **Do not equate a shifted-holdout gain with robust production uplift.** Next evidence before a policy change: independently sourced anonymized data, mature outcomes, more dates and a test of out-of-time performance across unseen accounts and segments.

No payment API, authentication or real customer data is included. Do not deploy this as a decision system.
