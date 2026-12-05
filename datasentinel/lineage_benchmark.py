import json,tempfile
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from .core import Store,generate,FEATURES,diagnose
from .lineage import LineageMonitor

def permute_groups(feeds,sources,seed):
    """Preserve each source's exact empirical marginals and region membership."""
    rng=np.random.default_rng(seed);regions=feeds['orders'].region.to_numpy()
    for source in sources:
        f=feeds[source];cols=[c for c in f if c!='order_id']
        for r in np.unique(regions):
            ix=np.flatnonzero(regions==r);f.loc[ix,cols]=f.loc[rng.permutation(ix),cols].to_numpy()
    return feeds

def benchmark(seeds=range(3101,3107),rows=600):
    results=[]
    with tempfile.TemporaryDirectory() as d:
        for seed in seeds:
            store=Store(Path(d)/f'{seed}.db');train=store.ingest('train',generate(1800,seed));ref=store.ingest('ref',generate(1200,seed+1));monitor=LineageMonitor(train,ref);model=HistGradientBoostingClassifier(max_iter=80,random_state=seed).fit(train[FEATURES],train.late)
            for i,(name,expected) in enumerate([('clean',()),('carrier',('carrier',)),('warehouse',('warehouse',)),('both',('carrier','warehouse'))]):
                feeds=generate(rows,seed+2);cur=store.ingest(name,permute_groups(feeds,expected,seed+10+i));r=monitor.detect(cur);_,old=diagnose(model,ref,cur,repeats=3);replay=monitor.replay(model,cur,repeats=3)
                results.append(dict(seed=seed,scenario=name,expected=list(expected),baseline=r['marginal_alerts'],old_replay=old['candidate_source'],lineage=r['candidate_sources'],conditional=r['conditional'],replay=replay))
    faulty=[r for r in results if r['expected']];clean=[r for r in results if not r['expected']]
    summary=dict(rows=rows,scenarios=len(results),faulty=len(faulty),clean=len(clean),marginal_exact=sum(set(r['baseline'])==set(r['expected']) for r in faulty),lineage_exact=sum(set(r['lineage'])==set(r['expected']) for r in faulty),old_replay_exact=sum({r['old_replay']}==set(r['expected']) for r in faulty),marginal_clean_alerts=sum(bool(r['baseline']) for r in clean),lineage_clean_alerts=sum(bool(r['lineage']) for r in clean))
    return dict(summary=summary,records=results,method='Paired clean/fault feeds use the same underlying rows; within-region whole-source permutations preserve marginal distributions while disrupting cross-source relationships. Explicit lineage contracts are known to the simulator; not a generic causality benchmark.')
if __name__=='__main__':
    r=benchmark();Path('examples/lineage-benchmark.json').write_text(json.dumps(r,indent=2));print(json.dumps(r['summary'],indent=2))
