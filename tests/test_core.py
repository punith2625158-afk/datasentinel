import pytest
from datasentinel.core import Store,generate,run_demo,psi
import numpy as np

def test_idempotency(tmp_path):
    s=Store(tmp_path/'a.db'); f=generate(30); a=s.ingest('a',f); b=s.ingest('a',f); assert a.order_id.tolist()==b.order_id.tolist()
    with s.connect() as c: assert c.execute('select count(*) from bronze').fetchone()[0]==120
    with pytest.raises(ValueError): s.ingest('a',generate(30,2))

def test_quarantine_and_join(tmp_path):
    s=Store(tmp_path/'a.db'); f=generate(30); f['carrier'].loc[0,'carrier_load']=2; a=s.ingest('a',f); assert len(a)==29
    with s.connect() as c: assert c.execute('select count(*) from quarantine').fetchone()[0]==2

def test_missing_source(tmp_path):
    s=Store(tmp_path/'a.db'); f=generate(10); del f['carrier']
    with pytest.raises(ValueError): s.ingest('a',f)

def test_psi():
    a=np.arange(100.); assert psi(a,a)==pytest.approx(0); assert psi(a,a+100)>0.2

def test_demo(tmp_path):
    r=run_demo(tmp_path/'a.db',100,700)
    assert not r['clean']['alert']
    for fault in ('carrier','warehouse','orders'):
        assert r[fault]['alert']; assert r[fault]['candidate_source']==fault
    with Store(tmp_path/'a.db').connect() as c: assert c.execute('select count(*) from gold').fetchone()[0]==2800

def test_feature_drift_without_score_alert(tmp_path):
    r=run_demo(tmp_path/'b.db',100,1000)
    assert 'orders' in r['orders']['feature_alerts']
    assert not r['orders']['alert']
    assert not r['clean']['feature_alerts']

def test_duplicate_keys(tmp_path):
    import pandas as pd
    s=Store(tmp_path/'a.db'); f=generate(10); f['orders']=pd.concat([f['orders'],f['orders'].iloc[[0]]]); assert len(s.ingest('a',f))==10
    with s.connect() as c: assert c.execute("select count(*) from quarantine where reason='duplicate key'").fetchone()[0]==1
