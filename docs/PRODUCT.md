# RepairLens X 3.0 — model-update release gate

**Status:** locally tested engineering prototype, not a production security or compliance certification.

## Product scope
ML platform and quality teams supply fixed binary predictions and two predeclared group-membership columns (plus an all-ones overall column). The API creates a temporary audit without ground-truth labels, asks an annotator for one record at a time and reports candidate-level confidence intervals and accept/reject/abstain. Each record index identifies the matching original input row. One revealed label informs all model comparisons in its stratum.

## Quickstart
```bash
python -m pip install -r requirements-api.txt
python -m unittest -v
python demo_api.py
uvicorn audit_service:app --host 127.0.0.1 --port 8000 --workers 1
```
Open http://127.0.0.1:8000/docs for the interactive API. With Docker: `docker build -t repairlens-x .` and `docker run --rm -p 127.0.0.1:8000:8000 repairlens-x`. The Docker build has not been verified locally.

## Contract
- `POST /audits`: predictions (baseline first, up to eight alternatives), three binary group columns, budget, seed. Returns an opaque audit ID. Labels are forbidden here.
- `POST /audits/{key}/next`: requests one record index or null if finished. Repeated requests return the same pending record.
- `POST /audits/{key}/labels`: submit matching record_id and binary label; mismatches/duplicates return 409.
- `GET /audits/{key}`: candidate decisions, intervals, thresholds, label budget and warning flag.
- `DELETE /audits/{key}`: remove in-memory audit. Sessions expire after one hour; maximum 16 sessions and 5,000 rows per audit.

## Release policy
Overall change >= -1 pp; target change >= +2 pp; other change >= -2 pp; new errors <= 6%. The baseline and candidates, groups, thresholds and fixed pool must be frozen before label collection. Label oracle must return accurate labels for the requested random records. The 95% simultaneous confidence statement applies to the fixed pool, not future data. Contradictory interval intersections fail closed to abstain. Thresholds are illustrative. Do not use for clinical decisions.

## Evidence and limitations
Wine split 42, 89 records, budget 8, seed 42: API demo accepted candidates 1–3 and rejected candidate 4. This is one run, not a general guarantee. Research benchmarks: 240 trajectories; six original tests plus ten API tests. Local tests and prior research CI are distinct from a new CI run. No deployed service, auth, tenant isolation, durable evidence storage, tamper-resistant logs, large-pool load tests or independent security audit. Run only on loopback or equivalent trusted environment. Production requires these controls plus robust payload limits, rate limits, label quality checks and independent statistical validation.

## Presentation
Generate the ten-slide editable technical presentation using `python -m pip install python-pptx==1.0.2` and `python docs/build_presentation.py RepairLens_X_Company.pptx`. Optionally supply a second argument for a private presenter line. The public build contains no registration number.
