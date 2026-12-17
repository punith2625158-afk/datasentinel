"""Finite-pool binary model-repair audit. No audit labels used to fit models or choose groups."""
import numpy as np
from scipy.stats import hypergeom
from functools import lru_cache
from sklearn.datasets import load_digits, load_wine, load_breast_cancer
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
import json
from pathlib import Path

@lru_cache(None)
def bounds(N,n,s,H,alpha=.05):
    if n==0:return 0,N
    if n==N:return s,s
    # Invert two hypergeometric tails, spending alpha over all strata and sample counts.
    tail=alpha/(2*H*n*(n+1))
    a,b=s,N-n+s
    l,r=a,b
    while l<r:
        m=(l+r)//2
        if hypergeom.sf(s-1,N,m,n)>=tail:r=m
        else:l=m+1
    lo=l;l,r=a,b
    while l<r:
        m=(l+r+1)//2
        if hypergeom.cdf(s,N,m,n)>=tail:l=m
        else:r=m-1
    return lo,l

def setup(dataset='digits',split_seed=42):
    if dataset=='digits':
        X,y=load_digits(return_X_y=True);y=y%2
        feature1=X.sum(1); feature2=X.reshape(-1,8,8)[:,:,:4].sum((1,2))-X.reshape(-1,8,8)[:,:,4:].sum((1,2))
        cols=np.arange(64).reshape(8,8)[:,:4].ravel()
    elif dataset in ('wine','breast_cancer'):
        X,y=(load_wine if dataset=='wine' else load_breast_cancer)(return_X_y=True)
        if dataset=='wine':y=(y==0).astype(int)
        feature1,feature2=X[:,0],X[:,1]
        cols=np.arange(max(1,X.shape[1]//2))
    else:raise ValueError('unknown dataset')
    tr,te=train_test_split(np.arange(len(y)),test_size=.5,random_state=split_seed,stratify=y)
    groups=np.column_stack([np.ones(len(X),bool),feature1<=np.median(feature1[tr]),feature2>=np.median(feature2[tr])])
    if dataset!='digits':
        from sklearn.preprocessing import StandardScaler
        X=StandardScaler().fit(X[tr]).transform(X)
    models=[LogisticRegression(max_iter=1500,C=.1),LogisticRegression(max_iter=1500,C=.1),RandomForestClassifier(n_estimators=100,max_depth=12,random_state=split_seed,n_jobs=1),HistGradientBoostingClassifier(max_iter=100,random_state=split_seed)]
    ps=[]
    for j,m in enumerate(models):
        z=X[:,cols] if j==0 else X
        m.fit(z[tr],y[tr]);ps.append(m.predict(z[te]))
        if j==1: risky=(m.predict_proba(z[te])[:,1]>=.90).astype(int)
    ps.append(risky)
    return np.array(ps).T,groups[te],y[te]

def design(pred,g):
    pred=np.asarray(pred);g=np.asarray(g)
    if pred.ndim!=2 or pred.shape[1]<2 or len(pred)==0 or not np.isin(pred,[0,1]).all():raise ValueError("binary prediction matrix with at least two models required")
    if g.shape!=(len(pred),3) or not np.isin(g,[0,1]).all() or not g[:,0].all() or not g.any(axis=0).all():raise ValueError("three nonempty binary groups required; first group must cover the pool")
    pred=pred.astype(int);g=g.astype(bool)
    # Strata fix all candidate predictions and group membership; all-agree rows have zero contrasts.
    _,inv=np.unique(np.column_stack([pred,g]),axis=0,return_inverse=True)
    ids=[np.flatnonzero(inv==h) for h in range(inv.max()+1)]
    N=np.array([len(x) for x in ids]); reps=np.array([x[0] for x in ids]); P=pred[reps];G=g[reps]
    C=pred.shape[1]-1; rows=[]; constants=[]
    for j in range(1,C+1):
        a=P[:,0];b=P[:,j];d=b-a
        # All constraints expressed as >= 0. Overall + target low-ink + protected balance + new-error cap.
        for k,t in [(0,-.01),(1,.02),(2,-.02)]:
            w=G[:,k]/g[:,k].sum()
            rows.append(2*d*w);constants.append(np.sum(-d*w*N)-t)
        w=1/len(pred); harm0=(d==1).astype(int);harm1=(d==-1).astype(int)
        rows.append((harm0-harm1)*w);constants.append(.06-np.sum(harm0*N)*w)
    return ids,N,np.array(rows).reshape(C,4,-1),np.array(constants).reshape(C,4)

def project(A,c,L,U):
    return c+(np.maximum(A,0)*L+np.minimum(A,0)*U).sum(-1), c+(np.maximum(A,0)*U+np.minimum(A,0)*L).sum(-1)

def audit(pred,g,y,seed,method,budgets):
    if method not in ("uniform","disagreement","casea","static"):raise ValueError("unknown acquisition method")
    y=np.asarray(y)
    if y.shape!=(len(pred),) or not np.isin(y,[0,1]).all():raise ValueError("one binary label per record required")
    if not budgets or any(type(b) is not int or not 0<=b<=len(pred) for b in budgets):raise ValueError("budgets must be integer counts within the pool")
    ids,N,A,c=design(pred,g); H=len(N);rng=np.random.default_rng(seed);order=[rng.permutation(x) for x in ids];n=np.zeros(H,int);s=n.copy();L=n.copy();U=N.copy()
    truth=project(A,c,np.array([y[x].sum() for x in ids]),np.array([y[x].sum() for x in ids]))[0];true_safe=(truth>=-1e-12).all(1)
    relevant=np.any(A!=0,axis=(0,1));result={}
    for step in range(max(budgets)+1):
        low,high=project(A,c,L,U);accepted=(low>=-1e-12).all(1);rejected=(high< -1e-12).any(1);undecided=~(accepted|rejected)
        if step in budgets:
            result[step]={'certified':bool(accepted.any()),'false_accept':bool((accepted&~true_safe).any()),'all_decided':bool((accepted|rejected).all()),'unsafe_rejected':bool(rejected[~true_safe].all()),'mean_width':float((high-low).mean()),'coverage':bool(((truth>=low-1e-12)&(truth<=high+1e-12)).all())}
        if step==max(budgets):break
        remaining=N-n
        if method=='uniform':score=remaining.astype(float)
        elif method=='disagreement':score=remaining*relevant
        elif method=="static":
            score=np.abs(A).sum((0,1))*(U-L)/(n+1);score[remaining==0]=0
        else:
            active=undecided[:,None] & (low<0) & (high>=0)
            width=np.maximum(high-low,1e-12)
            impact=(np.abs(A)*active[:,:,None]/width[:,:,None]).sum((0,1))
            score=impact*(U-L)/(n+1);score[remaining==0]=0
            if not score.any():score=remaining*relevant
        if not score.any():score=remaining.astype(float)
        if not score.any():break
        h=int(rng.choice(H,p=score/score.sum())) if method in ('uniform','disagreement') else int(np.argmax(score))
        s[h]+=y[order[h][n[h]]];n[h]+=1
        lo,hi=bounds(int(N[h]),int(n[h]),int(s[h]),H);L[h]=max(L[h],lo);U[h]=min(U[h],hi)
        # On the rare confidence failure, conservative fallback to deterministic feasible totals.
        if L[h]>U[h]:L[h]=s[h];U[h]=s[h]+N[h]-n[h]
    return result,true_safe,truth,N,relevant

def main():
    P,g,y=setup();budgets=[25,50,100,125,150,175,200,350];trials=30;summary={}
    for method in ('uniform','disagreement','casea'):
        runs=[audit(P,g,y,seed,method,budgets)[0] for seed in range(trials)]
        summary[method]={str(b):{k:float(np.mean([r[b][k] for r in runs])) for k in runs[0][b]} for b in budgets}
    _,safe,truth,N,rel=audit(P,g,y,0,'casea',budgets)
    out={'dataset':'sklearn handwritten digits, even vs odd','audit_rows':len(y),'strata':len(N),'disagreement_rows':int(N[rel].sum()),'trials':trials,'candidates':['full logistic','random forest','gradient boosting','full logistic threshold 0.90'],'true_safe':safe.tolist(),'true_constraint_slack':truth.tolist(),'summary':summary}
    Path(__file__).with_name('results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
if __name__=='__main__':main()
