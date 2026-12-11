"""Deterministic synthetic feeds, transactional ETL and source-level replay diagnostics."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, brier_score_loss

SOURCES = {'orders':['distance_km','items'], 'carrier':['eta_minutes','carrier_load'], 'warehouse':['backlog','pick_minutes']}
FEATURES = sum(SOURCES.values(), [])
BOUNDS = {'distance_km':(1,1000),'items':(1,100),'eta_minutes':(1,2000),'carrier_load':(0,1),'backlog':(0,5000),'pick_minutes':(0,600)}

def generate(n=1200, seed=1, fault=None):
    r=np.random.default_rng(seed)
    region=r.integers(0,3,n)
    distance=np.clip(r.gamma(3,20,n)+region*12,1,500)
    items=r.integers(1,15,n)
    load=r.uniform(.1,.9,n)
    backlog=r.integers(5,150,n)
    eta=15+distance*1.2+load*35+r.normal(0,5,n)
    pick=5+items*1.5+backlog*.18+r.uniform(0,5,n)
    z=(eta-110)/35+(pick-30)/14+(load-.5)*2
    y=r.binomial(1,1/(1+np.exp(-z)))
    df=pd.DataFrame(dict(order_id=[f'{seed}-{i}' for i in range(n)],region=region,distance_km=distance,items=items,eta_minutes=eta,carrier_load=load,backlog=backlog,pick_minutes=pick,late=y))
    if fault=='carrier': df['eta_minutes']*=2.1
    if fault=='warehouse': df['backlog']+=180; df['pick_minutes']+=55
    if fault=='orders': df['distance_km']*=2; df['items']+=12
    return {s:df[['order_id']+(['region'] if s=='orders' else [])+cols].copy() for s,cols in SOURCES.items()} | {'labels':df[['order_id','late']].copy()}

class Store:
    def __init__(self,path):
        self.path=str(path)
        with self.connect() as c:
            c.executescript('''PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bronze(batch TEXT, source TEXT, row_no INTEGER, payload TEXT NOT NULL, PRIMARY KEY(batch,source,row_no));
            CREATE TABLE IF NOT EXISTS quarantine(batch TEXT, source TEXT, row_no INTEGER, reason TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS silver(batch TEXT, order_id TEXT, payload TEXT, PRIMARY KEY(batch,order_id));
            CREATE TABLE IF NOT EXISTS gold(batch TEXT, order_id TEXT, score REAL, PRIMARY KEY(batch,order_id));
            CREATE TABLE IF NOT EXISTS reports(batch TEXT PRIMARY KEY, payload TEXT NOT NULL);''')
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=20)
        try:
            with c:
                yield c
        finally:
            c.close()
    def ingest(self,batch,feeds,*,require_labels=True):
        import hashlib
        if type(require_labels) is not bool: raise ValueError('require_labels must be boolean')
        if not isinstance(batch,str) or not batch.strip(): raise ValueError('nonblank batch ID required')
        allowed=set(SOURCES)|{'labels'}
        if not set(SOURCES)<=set(feeds)<=allowed or (require_labels and 'labels' not in feeds):
            raise ValueError('missing or unexpected source')
        raw={s:json.loads(f.to_json(orient='records',double_precision=15)) for s,f in feeds.items()}
        # Preserve the existing fingerprint format for labeled historical batches only.
        if require_labels:
            raw={s:json.loads(f.to_json(orient='records')) for s,f in feeds.items()}
        fingerprint=hashlib.sha256(json.dumps(raw if require_labels else {'mode':'prediction','feeds':raw},sort_keys=True,allow_nan=False).encode()).hexdigest()
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            old=c.execute('SELECT fingerprint FROM batches WHERE id=?',(batch,)).fetchone()
            if old:
                if old[0]!=fingerprint: raise ValueError('batch ID reused with different data')
                return self.read(batch,c)
            c.execute('INSERT INTO batches VALUES(?,?)',(batch,fingerprint))
            clean={}
            for source,rows in raw.items():
                seen=set(); accepted=[]
                required=['order_id']+(['region'] if source=='orders' else [])+(SOURCES[source] if source in SOURCES else ['late'])
                for i,row in enumerate(rows):
                    payload=json.dumps(row,sort_keys=True,allow_nan=False)
                    c.execute('INSERT INTO bronze VALUES(?,?,?,?)',(batch,source,i,payload))
                    oid=row.get('order_id'); reason=None
                    if any(k not in row or row[k] is None for k in required): reason='missing field'
                    elif not isinstance(oid,str) or not oid: reason='invalid order ID'
                    elif oid in seen: reason='duplicate key'
                    elif source=='orders' and row['region'] not in (0,1,2): reason='invalid region'
                    elif source=='labels' and row['late'] not in (0,1): reason='invalid label'
                    else:
                        for k in SOURCES.get(source,[]):
                            v=row[k]; lo,hi=BOUNDS[k]
                            if not isinstance(v,(int,float)) or not lo<=v<=hi: reason=f'contract violation: {k}'; break
                    if reason: c.execute('INSERT INTO quarantine VALUES(?,?,?,?,?)',(batch,source,i,reason,payload))
                    else: seen.add(oid); accepted.append({k:row[k] for k in required})
                clean[source]=pd.DataFrame(accepted,columns=required)
            merged=clean['orders']
            for source in ('carrier','warehouse'): merged=merged.merge(clean[source],on='order_id',how='inner',validate='one_to_one')
            if 'labels' in clean:
                merged=merged.merge(clean['labels'],on='order_id',how='inner' if require_labels else 'left',validate='one_to_one')
            else:
                merged['late']=np.nan
            all_ids=set().union(*(set(f.order_id) for s,f in clean.items() if require_labels or s!='labels')); joined=set(merged.order_id)
            for oid in sorted(all_ids-joined): c.execute('INSERT INTO quarantine VALUES(?,?,?,?,?)',(batch,'join',-1,'incomplete source coverage',json.dumps({'order_id':oid})))
            c.executemany('INSERT INTO silver VALUES(?,?,?)',[(batch,r['order_id'],json.dumps(r,sort_keys=True)) for r in json.loads(merged.to_json(orient='records'))])
            return merged.sort_values('order_id').reset_index(drop=True)
    def read(self,batch,c=None):
        if c is None:
            with self.connect() as conn: return self.read(batch,conn)
        rows=c.execute('SELECT payload FROM silver WHERE batch=? ORDER BY order_id',(batch,)).fetchall()
        return pd.DataFrame([json.loads(r[0]) for r in rows],columns=['order_id','region']+FEATURES+['late'])
    def publish(self,batch,df,scores,report):
        ids=list(df.order_id); scores=np.asarray(scores,dtype=float)
        if scores.shape != (len(ids),) or not np.isfinite(scores).all() or ((scores<0)|(scores>1)).any():
            raise ValueError("one finite probability in [0,1] required per order")
        if len(set(ids))!=len(ids): raise ValueError("duplicate gold order IDs")
        encoded=json.dumps(report,allow_nan=False)
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            expected={r[0] for r in c.execute("SELECT order_id FROM silver WHERE batch=?",(batch,))}
            if not c.execute("SELECT 1 FROM batches WHERE id=?",(batch,)).fetchone() or set(ids)!=expected:
                raise ValueError("gold IDs must exactly match an ingested silver batch")
            c.execute('DELETE FROM gold WHERE batch=?',(batch,))
            c.executemany('INSERT INTO gold VALUES(?,?,?)',[(batch,i,float(s)) for i,s in zip(ids,scores)])
            c.execute('INSERT OR REPLACE INTO reports VALUES(?,?)',(batch,encoded))

def psi(ref,cur):
    ref=np.asarray(ref,dtype=float); cur=np.asarray(cur,dtype=float)
    if ref.ndim!=1 or cur.ndim!=1 or not ref.size or not cur.size or not np.isfinite(ref).all() or not np.isfinite(cur).all():
        raise ValueError("PSI requires nonempty finite one-dimensional samples")
    unique=np.unique(ref)
    if unique.size<=2:
        a=np.array([np.count_nonzero(ref==v) for v in unique]+[0],dtype=float)+.5
        b=np.array([np.count_nonzero(cur==v) for v in unique]+[np.count_nonzero(~np.isin(cur,unique))],dtype=float)+.5
        a/=a.sum(); b/=b.sum(); return float(np.sum((b-a)*np.log(b/a)))
    edges=np.unique(np.quantile(ref,np.linspace(0,1,11)))
    if len(edges)<3:
        edges=np.array([-np.inf,np.median(ref),np.inf])
    edges[0]=-np.inf; edges[-1]=np.inf
    a=np.histogram(ref,edges)[0].astype(float)+.5; b=np.histogram(cur,edges)[0].astype(float)+.5
    a/=a.sum(); b/=b.sum(); return float(np.sum((b-a)*np.log(b/a)))

def diagnose(model,reference,current,seed=42,repeats=7):
    """Replay each source using region-matched historical rows; not causal proof."""
    if reference.empty or current.empty or type(repeats) is not int or repeats<1: raise ValueError('nonempty batches and positive repeats required')
    base=model.predict_proba(reference[FEATURES])[:,1]; actual=model.predict_proba(current[FEATURES])[:,1]
    drift=psi(base,actual)
    ranking=[]
    for source,cols in SOURCES.items():
        gains=[]
        for k in range(repeats):
            rng=np.random.default_rng(seed+k); replay=current.copy()
            for region in current.region.unique():
                mask=current.region==region; pool=reference[reference.region==region]
                if pool.empty: pool=reference
                replay.loc[mask,cols]=pool.iloc[rng.integers(0,len(pool),mask.sum())][cols].to_numpy()
            gains.append(drift-psi(base,model.predict_proba(replay[FEATURES])[:,1]))
        feature_drift={c:psi(reference[c].to_numpy(),current[c].to_numpy()) for c in cols}
        ranking.append(dict(source=source,mean_reduction=float(np.mean(gains)),min_reduction=float(np.min(gains)),max_reduction=float(np.max(gains)),feature_psi=feature_drift))
    ranking.sort(key=lambda x:(-x['mean_reduction'],x['source']))
    feature_alerts=[x['source'] for x in ranking if max(x['feature_psi'].values())>=.2]
    alert=drift>=.2
    labeled=current.late.notna().to_numpy()
    labels=current.loc[labeled,'late']
    return actual,dict(labeled_rows=int(labeled.sum()),score_psi=drift,alert=bool(alert),feature_alerts=feature_alerts,candidate_source=ranking[0]['source'] if alert and ranking[0]['min_reduction']>0 else None,ranking=ranking,seed=seed,replays=repeats,auc=float(roc_auc_score(labels,actual[labeled])) if labels.nunique()>1 else None,brier=float(brier_score_loss(labels,actual[labeled])) if labeled.any() else None)

def run_demo(path,seed=100,n=1000):
    store=Store(path)
    train=store.ingest(f'train-{seed}',generate(n*3,seed)); ref=store.ingest(f'reference-{seed}',generate(n,seed+1))
    model=HistGradientBoostingClassifier(max_iter=80,random_state=seed).fit(train[FEATURES],train.late)
    reports={}
    for i,fault in enumerate([None,'carrier','warehouse','orders']):
        name=f'{fault or "clean"}-{seed}'; cur=store.ingest(name,generate(n,seed+2+i,fault)); scores,report=diagnose(model,ref,cur)
        report['injected_fault']=fault; report['rows']=len(cur); store.publish(name,cur,scores,report); reports[fault or 'clean']=report
    return reports
