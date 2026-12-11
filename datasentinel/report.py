import html

def render(reports):
    cards=[]
    for name,r in reports.items():
        auc="N/A" if r["auc"] is None else f'{r["auc"]:.3f}'
        brier="N/A" if r["brier"] is None else f'{r["brier"]:.3f}'
        coverage=r.get("labeled_rows",r["rows"])
        rows=''.join(f'<tr><td>{html.escape(x["source"])}</td><td>{x["mean_reduction"]:.3f}</td><td>{x["min_reduction"]:.3f} to {x["max_reduction"]:.3f}</td></tr>' for x in r['ranking'])
        cards.append(f'<section><h2>{html.escape(name.title())}</h2><p class="metric">{r["score_psi"]:.3f} <small>score PSI</small></p><p>Score alert: {r["alert"]} | Candidate source: {html.escape(str(r["candidate_source"]))}</p><p>Feature alerts: {html.escape(", ".join(r["feature_alerts"]) or "none")}</p><p>Rows: {r["rows"]:,} | Labeled: {coverage:,} | ROC-AUC: {auc} | Brier: {brier}</p><table><thead><tr><th>Source</th><th>Mean PSI reduction</th><th>Replay range</th></tr></thead><tbody>{rows}</tbody></table></section>')
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>DataSentinel | Drift diagnostics</title><style>body{font:16px system-ui;background:#101827;color:#e2e8f0;max-width:1100px;margin:40px auto;padding:0 20px}h1{font-size:36px}small{font-size:14px;color:#94a3b8}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:18px}section{background:#192538;border:1px solid #334155;border-radius:12px;padding:20px}.metric{font-size:32px;color:#5eead4}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:8px;border-bottom:1px solid #334155}footer{color:#94a3b8;margin-top:24px}</style><h1>DataSentinel</h1><p>Source-level replay diagnostics · Synthetic delivery workloads</p><div class="grid">'+''.join(cards)+'</div><footer>PSI alert threshold: 0.2 (heuristic). Replay ranges are sensitivity estimates, not confidence intervals. Source ranking is diagnostic evidence, not causal proof.</footer></html>'
