import numpy as np
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
from datasentinel.core import Store, FEATURES, generate, diagnose

def test_unlabeled_prediction(tmp_path):
    store=Store(tmp_path/'data.db')
    train=store.ingest('train',generate(300,1))
    reference=store.ingest('reference',generate(80,2))
    feeds=generate(80,3)
    del feeds['labels']
    with pytest.raises(ValueError):
        store.ingest('strict',feeds)
    current=store.ingest('prediction',feeds,require_labels=False)
    assert len(current)==80 and current.late.isna().all()
    assert store.read('prediction').late.isna().all()
    model=HistGradientBoostingClassifier(max_iter=10,random_state=1).fit(train[FEATURES],train.late)
    scores,report=diagnose(model,reference,current,repeats=1)
    assert report['labeled_rows']==0 and report['auc'] is None and report['brier'] is None
    from datasentinel.report import render
    report['rows']=len(current)
    assert 'Labeled: 0' in render({'prediction':report})
    assert 'Brier: N/A' in render({'prediction':report})
    store.publish('prediction',current,scores,report)
    assert len(scores)==80 and np.isfinite(scores).all()

def test_partial_labels_and_mode_identity(tmp_path):
    store=Store(tmp_path/'data.db')
    feeds=generate(80,4)
    feeds['labels']=feeds['labels'].iloc[:10]
    current=store.ingest('partial',feeds,require_labels=False)
    assert len(current)==80 and current.late.notna().sum()==10
    assert len(store.ingest('partial',feeds,require_labels=False))==80
    with pytest.raises(ValueError,match='batch ID reused'):
        store.ingest('partial',feeds)
    assert len(store.ingest('strict',feeds))==10
