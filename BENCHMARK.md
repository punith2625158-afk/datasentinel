# Local exploratory benchmark
Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0. Six unit tests passed. The multi-dataset experiment completed 240 sampling trajectories (three datasets x two splits x four methods x ten seeds), with 144 aggregate method/split/budget records. Every recorded checkpoint covered all true constraint slacks; no false acceptance was observed. Repeated checkpoints are not independent. These observations do not prove zero risk.

Selected results, percentage of ten runs; each row reports a different decision outcome. A vacuous rejection rate is possible if no unsafe candidate exists; consult full regenerated results and the truth returned by audit for each split.

| Dataset / split | Labels | Outcome | Uniform | Disagreement | Static | CASEA |
|---|---:|---|---:|---:|---:|---:|
| Digits 42 | 134 | Any feasible candidate certified | 0 | 60 | 100 | 100 |
| Digits 73 | 134 | Any feasible candidate certified | 0 | 0 | 100 | 0 |
| Digits 42 | 179 | All unsafe candidates rejected | 0 | 0 | 0 | 100 |
| Wine 42 | 8 | Any feasible candidate certified | 0 | 10 | 0 | 100 |
| Breast cancer 73 | 28 | Any feasible candidate certified | 0 | 0 | 100 | 100 |
| Breast cancer 73 | 28 | All unsafe candidates rejected | 0 | 40 | 0 | 100 |

These are exploratory comparisons; budgets and thresholds were not independently preregistered. Reproduce all metrics via multi_dataset.py. Static beats CASEA in the second row, an important counterexample to universal superiority. Some pools have no feasible repair even at full labeling.
