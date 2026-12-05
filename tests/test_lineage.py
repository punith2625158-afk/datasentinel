import numpy as np
from datasentinel.core import Store,generate,FEATURES
from datasentinel.lineage import LineageMonitor
from datasentinel.lineage_benchmark import permute_groups
from sklearn.ensemble import HistGradientBoostingClassifier

def test_marginals_preserved(tmp_path):
    f=generate(500,1);before=f['carrier'].eta_minutes.to_numpy().copy();permute_groups(f,['carrier'],10);assert np.array_equal(np.sort(before),np.sort(f['carrier'].eta_minutes));assert not np.array_equal(before,f['carrier'].eta_minutes.to_numpy())

def test_lineage_alerts_and_shared_replay(tmp_path):
    s=Store(tmp_path/'d.db');train=s.ingest('train',generate(1800,1));ref=s.ingest('ref',generate(1200,2));cur=s.ingest('cur',permute_groups(generate(600,3),['carrier','warehouse'],42));m=LineageMonitor(train,ref);r=m.detect(cur)
    assert r['marginal_alerts']==[];assert set(r['candidate_sources'])=={'carrier','warehouse'}
    model=HistGradientBoostingClassifier(max_iter=20,random_state=1).fit(train[FEATURES],train.late);a=m.replay(model,cur,repeats=2);assert a==m.replay(model,cur,repeats=2);assert len(a['subsets'])==3
