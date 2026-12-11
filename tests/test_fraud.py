from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest

from datasentinel.fraud import (
    DAILY_CAPACITY, FEATURES, END, decide, enqueue, evaluate, evidence,
    features, pending, report, run_trial, select_daily, splits, synthetic,
)


def test_time_split_is_disjoint_and_ordered():
    parts = list(splits(synthetic(41, 40)).values())
    assert sum(map(len, parts)) == END * 40
    for earlier, later in zip(parts, parts[1:]):
        assert max(earlier.day) < min(later.day)
        assert not set(earlier.id) & set(later.id)


def test_feature_contract_drops_outcomes_and_oracle():
    rows = synthetic(41, 40).head(20)
    altered = rows.assign(is_fraud=0, future_chargeback=999, legit_bulk=True, magic_answer=500)
    pd.testing.assert_frame_equal(features(rows), features(altered))
    assert tuple(features(rows)) == FEATURES


def test_daily_budget_ties_and_invalid_input():
    rows = pd.DataFrame({"id": ["b", "c", "a", "d"], "day": [0, 1, 0, 1]})
    assert select_daily(rows, np.array([0.8, 0.1, 0.8, 0.9]), 1).id.tolist() == ["a", "d"]
    with pytest.raises(ValueError):
        select_daily(rows, np.array([0.8, 0.1, np.nan, 0.9]), 1)


def test_no_positive_metrics_explicitly_undefined():
    rows = pd.DataFrame({"id": ["a", "b"], "day": [0, 0], "is_fraud": [0, 0], "legit_bulk": [False, True]})
    metrics, _ = evaluate(rows, np.array([0.1, 0.9]), 1, False)
    assert metrics["recall_at_budget"] is None and metrics["average_precision"] is None
    assert metrics["precision_at_budget"] == 0 and metrics["legitimate_bulk_flagged"] == 1


@pytest.fixture(scope="module")
def trial():
    return run_trial(41, DAILY_CAPACITY)


def test_champion_uses_validation_and_budget_is_equal(trial):
    summary, queue = trial
    assert summary["selected_on_validation"] == max(summary["validation"], key=lambda x: summary["validation"][x]["caught"])
    for result in summary["holdouts"].values():
        assert {m["alerted"] for m in result["models"].values()} == {21 * DAILY_CAPACITY}
        assert all(0 <= m["recall_at_budget"] <= 1 for m in result["models"].values())
        assert result["champion_vs_rules"]["day_bootstrap_95pct"] is not None
    assert queue.groupby("day").size().max() == DAILY_CAPACITY


def test_review_replay_is_idempotent_and_keeps_decisions(tmp_path, trial):
    _, queue = trial
    db = tmp_path / "reviews.sqlite"
    subset = queue.head(2)
    event = subset.iloc[0].id
    assert enqueue(db, subset, "v1") == 2
    assert decide(db, event, "escalated")
    assert enqueue(db, subset, "v1") == 0
    assert [r["event_id"] for r in pending(db)] == [subset.iloc[1].id]
    assert not decide(db, event, "legitimate")
    assert not decide(db, "unknown", "legitimate")


def test_conflicting_replay_rolls_back_whole_batch(tmp_path, trial):
    _, queue = trial
    db = tmp_path / "reviews.sqlite"
    subset = queue.head(2)
    assert enqueue(db, subset.iloc[[1]], "v1") == 1
    with pytest.raises(ValueError, match="Conflicting replay"):
        enqueue(db, subset, "v2")
    assert len(pending(db)) == 1


def test_racing_reviewers_get_exactly_one_write(tmp_path, trial):
    _, queue = trial
    db = tmp_path / "reviews.sqlite"
    subset = queue.head(1)
    enqueue(db, subset, "v1")
    event = subset.iloc[0].id
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(lambda x: decide(db, event, x), ["legitimate", "escalated"])) == 1


def test_evidence_and_html_do_not_leak_labels(tmp_path, trial):
    summary, queue = trial
    row = queue.iloc[0]
    altered = row.copy()
    altered["is_fraud"] = 999
    altered["future_chargeback"] = 999
    assert evidence(row) == evidence(altered)
    db = tmp_path / "reviews.sqlite"
    enqueue(db, queue.head(1), "v1")
    case = pending(db)[0]
    assert "is_fraud" not in case and "future_chargeback" not in case
    case["event_id"] = '<script>alert(1)</script>'
    rendered = report(summary, [case])
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered
