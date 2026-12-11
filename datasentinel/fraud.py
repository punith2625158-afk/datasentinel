"""FraudLens ML: deterministic synthetic fraud triage, not a payment decision engine."""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

FEATURES = ("log_amount", "prior_60m", "new_device", "foreign", "night")
TRAIN_END, VALID_END, SHIFT_START, END = 44, 63, 84, 105
DAILY_CAPACITY = 12
NAMES = {"rules": "Tuned risk rules", "linear": "Logistic regression", "trees": "Gradient boosting"}


def synthetic(seed: int, count: int = 360) -> pd.DataFrame:
    """Generate an event stream including legitimate expensive payments and regime shift."""
    if count < DAILY_CAPACITY:
        raise ValueError("Need at least the daily review budget in transactions")
    rng = np.random.default_rng(seed)
    n = END * count
    day = np.arange(n) // count
    shifted = day >= SHIFT_START
    amount = rng.lognormal(3.45 + 0.28 * shifted, 0.95, n).round(2)
    prior = rng.poisson(1.25 + 0.5 * shifted, n)
    device = rng.random(n) < (0.13 + 0.1 * shifted)
    foreign = rng.random(n) < 0.11
    night = rng.random(n) < 0.23
    logit = (-5.8 + 1.6 * (prior >= 4) + 0.85 * night
             + 2.45 * (device & foreign) + 1.85 * (device & night)
             + 1.35 * ((amount > 95) & foreign)
             + shifted * (2.0 * (foreign & night) - 1.35 * (device & night)))
    fraud = rng.random(n) < 1 / (1 + np.exp(-logit))
    # A small, guaranteed legitimate high-value population challenges naive rules.
    legit_bulk = (rng.random(n) < 0.012) & ~fraud
    amount[legit_bulk] += 800
    return pd.DataFrame({
        "id": [f"s{seed}-{i:06d}" for i in range(n)], "day": day,
        "amount": amount, "prior_60m": prior,
        "new_device": device, "foreign": foreign, "night": night,
        "is_fraud": fraud.astype(int), "legit_bulk": legit_bulk,
        # Oracle stand-in: this does not exist at a real decision time.
        "future_chargeback": fraud.astype(int),
    })


def features(rows: pd.DataFrame) -> pd.DataFrame:
    """Explicit event-time allowlist; extra columns are never used."""
    x = rows.loc[:, list(FEATURES[1:])].copy()
    x.insert(0, "log_amount", np.log1p(rows["amount"].clip(lower=0)))
    return x.loc[:, list(FEATURES)].astype(float)


def splits(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    d = df.day
    return {"train": df[d < TRAIN_END], "validation": df[(d >= TRAIN_END) & (d < VALID_END)],
            "stable": df[(d >= VALID_END) & (d < SHIFT_START)], "shift": df[d >= SHIFT_START]}


def score_rules(rows: pd.DataFrame, profile: str) -> np.ndarray:
    x = features(rows)
    profiles = {"amount": x.log_amount, "velocity": x.prior_60m,
                "mixed": x.log_amount + 0.6 * x.prior_60m,
                "risk_flags": 1.4 * (x.prior_60m >= 4) + 2.0 * (x.new_device * x.foreign)
                              + 1.5 * (x.new_device * x.night) + 0.7 * x.night
                              + 0.15 * x.log_amount}
    return profiles[profile].to_numpy()


def select_daily(rows: pd.DataFrame, scores: np.ndarray, capacity: int) -> pd.DataFrame:
    if capacity < 1 or len(scores) != len(rows) or not np.isfinite(scores).all():
        raise ValueError("Invalid capacity or scores")
    ranked = rows.assign(score=scores).sort_values(
        ["day", "score", "id"], ascending=[True, False, True], kind="stable")
    return ranked.groupby("day", sort=False).head(capacity)


def evaluate(rows: pd.DataFrame, scores: np.ndarray, capacity: int, probability_output: bool) -> tuple[dict, pd.DataFrame]:
    selected = select_daily(rows, scores, capacity)
    hits, positives = int(selected.is_fraud.sum()), int(rows.is_fraud.sum())
    metrics = {
        "alerted": len(selected), "frauds": positives, "caught": hits, "rows": len(rows),
        "precision_at_budget": round(hits / len(selected), 6) if len(selected) else None,
        "recall_at_budget": round(hits / positives, 6) if positives else None,
        "average_precision": round(float(average_precision_score(rows.is_fraud, scores)), 6) if positives else None,
        "legitimate_bulk_flagged": int(selected.legit_bulk.sum()),
    }
    if probability_output:
        metrics["brier"] = round(float(brier_score_loss(rows.is_fraud, scores)), 6)
    return metrics, selected


def daily_recall_delta(rows: pd.DataFrame, champion: pd.DataFrame, baseline: pd.DataFrame, seed: int) -> dict:
    """Paired day bootstrap for one synthetic holdout; does not capture model-fit uncertainty."""
    days = sorted(rows.day.unique())
    counts = lambda x: x.groupby("day").is_fraud.sum().reindex(days, fill_value=0).to_numpy()
    difference = counts(champion) - counts(baseline)
    fraud = counts(rows)
    rng = np.random.default_rng(seed)
    indexes = rng.integers(0, len(days), size=(2000, len(days)))
    denominator = fraud[indexes].sum(axis=1)
    keep = denominator > 0
    deltas = difference[indexes].sum(axis=1)[keep] / denominator[keep]
    interval = [round(float(v), 6) for v in np.quantile(deltas, [0.025, 0.975])] if keep.any() else None
    return {"delta": round(float(difference.sum() / fraud.sum()), 6) if fraud.sum() else None,
            "day_bootstrap_95pct": interval}


def run_trial(seed: int, budget: int = DAILY_CAPACITY, count: int = 360) -> tuple[dict, pd.DataFrame]:
    data = splits(synthetic(seed, count))
    models = {
        "linear": make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=seed)),
        "trees": HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=15, min_samples_leaf=45,
                                                 learning_rate=0.08, early_stopping=False, random_state=seed),
    }
    with threadpool_limits(limits=1):
        for model in models.values():
            model.fit(features(data["train"]), data["train"].is_fraud)
        validation_rows = data["validation"]
        variants = ("amount", "velocity", "mixed", "risk_flags")
        rule = max(variants, key=lambda v: int(select_daily(validation_rows, score_rules(validation_rows, v),
                                                          budget).is_fraud.sum()))

        def scores(part):
            return {"rules": score_rules(part, rule), **{
                name: model.predict_proba(features(part))[:, 1] for name, model in models.items()}}
        validation = {name: evaluate(data["validation"], score, budget, name != "rules")[0]
                      for name, score in scores(data["validation"]).items()}
        # Model selection frozen on validation only; ties prefer the simpler system.
        champion = max(NAMES, key=lambda name: validation[name]["caught"])
        summary = {"seed": seed, "daily_capacity": budget, "selected_on_validation": champion, "rule_selected_on_validation": rule,
                   "validation": validation, "holdouts": {}}
        for regime in ("stable", "shift"):
            candidates = {name: evaluate(data[regime], score, budget, name != "rules")
                          for name, score in scores(data[regime]).items()}
            summary["holdouts"][regime] = {
                "models": {name: value[0] for name, value in candidates.items()},
                "champion_vs_rules": daily_recall_delta(data[regime], candidates[champion][1],
                                                       candidates["rules"][1], seed),
            }
            if regime == "shift":
                queue = candidates[champion][1].copy()
        return summary, queue


def evidence(row) -> str:
    """Factual template; scores rank cases but do not prove fraud."""
    return (f"Synthetic amount: {float(row.amount):.2f}; prior payments in 60 min: {int(row.prior_60m)}; "
            f"new device: {bool(row.new_device)}; foreign: {bool(row.foreign)}; night: {bool(row.night)}.")


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        event_id TEXT PRIMARY KEY, day INTEGER NOT NULL, rank_score REAL NOT NULL,
        model_version TEXT NOT NULL, evidence TEXT NOT NULL,
        decision TEXT CHECK(decision IN ('legitimate', 'escalated')), decided_at TEXT)""")
    return db


def enqueue(path: Path, selected: pd.DataFrame, model_version: str) -> int:
    values = [(r.id, int(r.day), float(r.score), model_version, evidence(r)) for r in selected.itertuples()]
    with closing(connect(path)) as db, db:
        count = db.total_changes
        db.execute("BEGIN IMMEDIATE")
        for v in values:
            prior = db.execute("SELECT day, rank_score, model_version, evidence FROM reviews WHERE event_id=?",
                               (v[0],)).fetchone()
            if prior is not None and prior != v[1:]:
                raise ValueError("Conflicting replay for existing event; use a separate queue per model run")
            if prior is None:
                db.execute("INSERT INTO reviews(event_id,day,rank_score,model_version,evidence) VALUES(?,?,?,?,?)", v)
        return db.total_changes - count


def decide(path: Path, event_id: str, decision: str) -> bool:
    if decision not in {"legitimate", "escalated"} or not path.is_file():
        raise ValueError("Invalid decision or queue does not exist")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        n = db.execute("UPDATE reviews SET decision=?,decided_at=CURRENT_TIMESTAMP "
                       "WHERE event_id=? AND decision IS NULL", (decision, event_id)).rowcount
        return bool(n)


def pending(path: Path, limit: int = 20) -> list[dict]:
    if not path.is_file():
        raise ValueError("Queue does not exist")
    with closing(connect(path)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(
            "SELECT event_id,day,rank_score,model_version,evidence FROM reviews "
            "WHERE decision IS NULL ORDER BY day, rank_score DESC, event_id LIMIT ?", (limit,))]


def report(trial: dict, preview: list[dict]) -> str:
    def percent(n):
        return "n/a" if n is None else f"{100*n:.1f}%"
    rows = []
    for regime, results in trial["holdouts"].items():
        for name, m in results["models"].items():
            tag = " (selected)" if name == trial["selected_on_validation"] else ""
            cells = (regime, NAMES[name] + tag, f'{m["caught"]}/{m["frauds"]}',
                     percent(m["precision_at_budget"]), percent(m["recall_at_budget"]),
                     percent(m["average_precision"]))
            rows.append("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in cells) + "</tr>")
    cases = "".join(f'<li><strong>{html.escape(r["event_id"])}</strong> · {html.escape(r["evidence"])}</li>'
                    for r in preview)
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>FraudLens ML · Synthetic Review Replay</title><style>
:root{color-scheme:light;font:16px system-ui;background:#ecf1f6;color:#14253b}body{margin:0}
header{background:#102237;color:#fff;padding:3rem max(5vw,1rem)}h1{font-size:clamp(2rem,6vw,3.5rem);margin:.4rem 0}
main{max-width:62rem;padding:1rem;margin:auto}section{background:#fff;margin:1rem 0;padding:1.4rem;border-radius:12px}
.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:.7rem;border-bottom:1px solid #ccd5df}
small{color:#b4e6f1;font-weight:bold;letter-spacing:.08em}li{margin:.8rem 0}</style>
<header><small>SYNTHETIC DATA · HUMAN REVIEW ONLY</small><h1>FraudLens ML</h1><p>Compare models at the same analyst capacity, then inspect what they send to review.</p></header>
<main><section><h2>Held-out replay</h2><p>Model selected on earlier validation data. Rankings use a fixed daily review budget, not a probability cutoff.</p>
<div class="table-wrap"><table><thead><tr><th>Period</th><th>Model</th><th>Frauds caught</th><th>Precision</th><th>Recall</th><th>Average precision</th></tr></thead>
<tbody>""" + "".join(rows) + """</tbody></table></div></section>
<section><h2>Open review examples</h2><p>Evidence lists observed synthetic facts, not causal attributions or payment decisions.</p>
<ul>""" + cases + """</ul></section></main></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="Train, replay and produce an offline report")
    demo.add_argument("--out", type=Path, default=Path("data/fraudlens"))
    demo.add_argument("--seeds", type=int, nargs="+", default=[41, 42, 43])
    demo.add_argument("--budget", type=int, default=DAILY_CAPACITY)
    queue = sub.add_parser("queue")
    queue.add_argument("db", type=Path)
    decision = sub.add_parser("decide")
    decision.add_argument("db", type=Path)
    decision.add_argument("event_id")
    decision.add_argument("decision", choices=("legitimate", "escalated"))
    args = parser.parse_args()
    if args.command == "queue":
        print(json.dumps(pending(args.db), indent=2))
    elif args.command == "decide":
        if not decide(args.db, args.event_id, args.decision):
            parser.exit(1, "No open case changed\n")
        print("Review recorded; no payment action taken")
    else:
        if not 1 <= args.budget <= 360 or len(set(args.seeds)) != len(args.seeds) or min(args.seeds) < 0:
            parser.error("Use a budget from 1 to 360 and unique nonnegative seeds")
        args.out.mkdir(parents=True, exist_ok=True)
        trials = []
        for i, seed in enumerate(args.seeds):
            trial, cases = run_trial(seed, args.budget)
            trials.append(trial)
            if i == 0:
                db = args.out / "reviews.sqlite"
                tag = trial["selected_on_validation"]
                enqueue(db, cases, f"fraudlens-v1:{tag}:{trial['rule_selected_on_validation']}:seed={seed}:budget={args.budget}")
                (args.out / "report.html").write_text(report(trial, pending(db, 6)), encoding="utf-8")
        (args.out / "metrics.json").write_text(json.dumps({"synthetic_only": True, "trials": trials}, indent=2) + "\n",
                                               encoding="utf-8")
        print(f"Wrote benchmark and review demo to {args.out}")


if __name__ == "__main__":
    main()
