# RepairLens X
**Constraint-Aware Shared Evidence Allocation (CASEA)**

Pure data science: budget-limited, finite-population evaluation of alternative binary model repairs. This staging branch is independent of DataSentinel's main code. Intended for a separate RepairLens X course repository.

## Research question
Can labels be allocated to unresolved model-update acceptance constraints more efficiently than uniform, disagreement-only and static coefficient-weighted allocation?

## Run
Python 3.13 recommended. Install with `python -m pip install -r requirements.txt`; run `python -m unittest -v`, then `python multi_dataset.py --trials 10`. For the original single-dataset experiment run `python experiment.py`. For notebook use install requirements-notebook.txt, run the multi-dataset experiment and open analysis.ipynb. Bundled scikit-learn datasets require no separate download.

## Method
The reference is logistic regression using a feature subset. Four fixed candidate models use full features: logistic regression, random forest, histogram gradient boosting and logistic regression at a 0.90 decision threshold. Groups are fixed using training-feature medians. No audit outcomes are used to train models, define group thresholds or score acquisition decisions. The split is stratified by label in this offline simulation. The fully labeled audit pool is used for label revelation and retrospective scoring.

Each stratum fixes the joint prediction pattern and group memberships. Binary paired loss improvement and newly introduced errors are affine in its unknown positive-label count. All-agree strata contribute zero. Sample uniformly without replacement within strata. Invert hypergeometric tails with alpha/(2 H n(n+1)) per tail; union bounding over all strata and sample counts gives simultaneous 95% coverage under the fixed-population assumptions, subject to numerical precision. Intersect bounds over time and project through each affine constraint. Accept if every lower bound is nonnegative, reject if any upper bound is negative, otherwise abstain. Floating-point comparisons use a 1e-12 tolerance.

Acceptance criteria: overall accuracy change at least -1 percentage point, target group change at least +2 pp, protected feature group change at least -2 pp, and newly introduced overall errors at most 6%. These are exploratory thresholds, not universal policy. CASEA ranks strata by their influence on unresolved constraints, normalized by interval width, times stratum uncertainty divided by sampling count plus one. Static baseline omits unresolved-constraint filtering and normalization. The allocation is a heuristic, not a proof of optimality.

## Recorded evidence
See BENCHMARK.md for measured results. Six tests passed locally. Three bundled real datasets, two splits, four acquisition methods and ten sampling seeds per method/split give 240 trajectories. CASEA did not dominate the static baseline on every split. The breast cancer dataset is used solely as a methodological benchmark, not as medical validation.

## Related research
- Confidence sequences for sampling without replacement (NeurIPS 2020): https://proceedings.neurips.cc/paper/2020/hash/e96c7de8f6390b1e6c71556e4e0a4959-Abstract.html
- Active model selection: a variance minimization approach (2024): https://doi.org/10.1007/s10994-024-06603-1
- Consensus-Driven Active Model Selection (ICCV 2025): https://openaccess.thecvf.com/content/ICCV2025/html/Kay_Consensus-Driven_Active_Model_Selection_ICCV_2025_paper.html

## Limitations
Fixed audit pools only; not a future-distribution guarantee. No claim of confirmed novelty, publication acceptance or production readiness. The candidate models and groups must remain fixed during the audit. Small pools and overlapping splits are not independent datasets. Stronger active selection baselines, independently preregistered thresholds, larger datasets, confidence-sequence comparisons, and scalability under more groups/candidates remain open.


## Product prototype (v3)

A local FastAPI audit service separates label acquisition from the audit pool. It provides individual model decisions, confidence intervals, input validation and budget limits. See [product integration guide](docs/PRODUCT.md) for setup, API contracts, demo and limitations. Run `python -m pip install -r requirements-api.txt`, `python -m unittest -v`, and `python demo_api.py`. This is a local engineering prototype, not a production-ready SaaS service.


## Persistent console (v4)

Run the authenticated single-operator web console with SQLite persistence and exportable evidence. See [console setup and limitations](docs/CONSOLE.md). The legacy v3 API remains for reproducible research. The new service is not suitable for unrestricted public deployment.
