"""Declared lineage contracts and jointly matched donor replay.

Conditional residual alerts expose some shifts invisible to marginal PSI.
The declared parent sets are domain assumptions, not learned causal graphs.
"""
from itertools import combinations
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.neighbors import NearestNeighbors
from .core import FEATURES,SOURCES,psi

CONTRACTS={'carrier':('eta_minutes',['distance_km','carrier_load']),
           'warehouse':('pick_minutes',['items','backlog'])}

class LineageMonitor:
    def __init__(self,training,reference,threshold=.2):
        if training.empty or reference.empty or threshold<=0:raise ValueError('invalid reference or threshold')
        self.reference=reference.copy();self.threshold=threshold;self.models={};self.residuals={}
        for source,(target,parents) in CONTRACTS.items():
            model=Ridge(alpha=1.).fit(training[parents],training[target]);self.models[source]=model
            self.residuals[source]=reference[target].to_numpy()-model.predict(reference[parents])
    def detect(self,current):
        if current.empty:raise ValueError('empty batch')
        marginal={s:max(psi(self.reference[c].to_numpy(),current[c].to_numpy()) for c in cols) for s,cols in SOURCES.items()}
        conditional={s:psi(self.residuals[s],current[t].to_numpy()-self.models[s].predict(current[p])) for s,(t,p) in CONTRACTS.items()}
        # Contracts downstream of a shifted anchor are flagged as ambiguous rather than localized independently.
        ma={s for s,v in marginal.items() if v>=self.threshold};ca={s for s,v in conditional.items() if v>=self.threshold}
        return dict(marginal=marginal,conditional=conditional,marginal_alerts=sorted(ma),contract_alerts=sorted(ca),candidate_sources=sorted(ma|(ca if 'orders' not in ma else set())),ambiguous_contracts=sorted(ca-ma) if 'orders' in ma else [])
    def replay(self,model,current,seed=42,repeats=5):
        """Shared donors for each subset, matched by region and unmodified order anchors.
        Orders replacement is intentionally unsupported because orders are the anchors.
        Replays measure score-distribution sensitivity, not causal or repair guarantees.
        """
        if repeats<1:raise ValueError('repeats must be positive')
        ref=self.reference; base=model.predict_proba(ref[FEATURES])[:,1]; actual=model.predict_proba(current[FEATURES])[:,1]; drift=psi(base,actual)
        anchors=['distance_km','items'];scale=ref[anchors].std().replace(0,1).to_numpy(); pools=[]
        for region in current.region.unique():
            mask=(current.region==region).to_numpy(); pool=ref[ref.region==region]
            if pool.empty:raise ValueError('unsupported reference region')
            k=min(5,len(pool));idx=NearestNeighbors(n_neighbors=k).fit(pool[anchors].to_numpy()/scale).kneighbors(current.loc[mask,anchors].to_numpy()/scale,return_distance=False);pools.append((mask,pool,idx))
        gains={subset:[] for k in (1,2) for subset in combinations(CONTRACTS,k)}
        for i in range(repeats):
            rng=np.random.default_rng(seed+i);donors=[]
            for mask,pool,idx in pools:donors.append((mask,pool.iloc[idx[np.arange(len(idx)),rng.integers(0,idx.shape[1],len(idx))]]))
            for subset in gains:
                cols=[c for s in subset for c in SOURCES[s]]; trial=current.copy()
                for mask,pool in donors:trial.loc[mask,cols]=pool[cols].to_numpy()
                gains[subset].append(drift-psi(base,model.predict_proba(trial[FEATURES])[:,1]))
        return dict(score_psi=drift,subsets=[dict(sources=list(s),mean_gain=float(np.mean(g)),min_gain=float(np.min(g)),max_gain=float(np.max(g))) for s,g in gains.items()])
