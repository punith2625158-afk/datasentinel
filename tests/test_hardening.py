import numpy as np
import pytest
from datasentinel.core import Store, generate, psi

def test_binary_drift_not_hidden_by_single_bin():
    ref=np.array([0]*90+[1]*10)
    assert psi(ref,ref)==pytest.approx(0)
    assert psi(ref,1-ref)>.2

@pytest.mark.parametrize("cur", [[],[float("nan")],[float("inf")]])
def test_invalid_samples(cur):
    with pytest.raises(ValueError): psi([0,1],cur)

def test_gold_rejects_partial_or_invalid_scores_atomically(tmp_path):
    s=Store(tmp_path/"d.db"); frame=s.ingest("a",generate(20)); scores=np.full(len(frame),.5)
    s.publish("a",frame,scores,{"version":1})
    for bad_frame,bad_scores in [(frame,scores[:-1]),(frame.iloc[:-1],scores[:-1]),(frame,np.full(len(frame),np.nan)),(frame,np.full(len(frame),1.1))]:
        with pytest.raises(ValueError): s.publish("a",bad_frame,bad_scores,{"version":2})
    with s.connect() as c:
        assert c.execute("SELECT count(*) FROM gold").fetchone()[0]==len(frame)
        assert c.execute("SELECT payload FROM reports WHERE batch='a'").fetchone()[0]=='{"version": 1}'
