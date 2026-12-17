"""Local, label-blind audit API for fixed binary-classification pools."""
from functools import lru_cache
from threading import RLock
from uuid import uuid4
from time import monotonic
from typing import Annotated
import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from experiment import design, project, bounds

Bit = Annotated[int, Field(strict=True, ge=0, le=1)]
Count = Annotated[int, Field(strict=True, ge=0, le=5000)]
Row = Annotated[list[Bit], Field(min_length=2, max_length=9)]
Group = Annotated[list[Bit], Field(min_length=3, max_length=3)]
KEYS = ('overall_change', 'target_change', 'other_change', 'new_errors')
LIMITS = (-.01, .02, -.02, .06)
exact_bounds = lru_cache(maxsize=16384)(bounds.__wrapped__)

class CreateAudit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    predictions: Annotated[list[Row], Field(min_length=1, max_length=5000)]
    groups: Annotated[list[Group], Field(min_length=1, max_length=5000)]
    budget: Count
    seed: Annotated[int, Field(strict=True, ge=0, le=2**32-1)] = 42

class Label(BaseModel):
    model_config = ConfigDict(extra='forbid')
    record_id: Count
    label: Bit

class Session:
    def __init__(self, spec):
        self.ids,self.N,self.A,self.c = design(spec.predictions,spec.groups)
        if spec.budget > len(spec.predictions):
            raise ValueError('budget exceeds pool size')
        self.budget=spec.budget; self.used=0; self.pending=None
        rng=np.random.default_rng(spec.seed)
        self.order=[rng.permutation(x) for x in self.ids]
        self.n=np.zeros(len(self.N),int);self.s=self.n.copy()
        self.L=self.n.copy();self.U=self.N.copy()
        self.created=monotonic();self.warning=False

    def intervals(self):
        low,high=project(self.A,self.c,self.L,self.U)
        accept=(low>=-1e-12).all(1);reject=(high< -1e-12).any(1)
        if self.warning:accept[:]=False;reject[:]=False
        return low,high,accept,reject

    def report(self):
        low,high,a,r=self.intervals()
        candidates=[]
        for j in range(len(a)):
            items=[]
            for k,key in enumerate(KEYS):
                if k<3: l,u=low[j,k]+LIMITS[k],high[j,k]+LIMITS[k]
                else: l,u=LIMITS[k]-high[j,k],LIMITS[k]-low[j,k]
                items.append({'metric':key,'lower':float(l),'upper':float(u),'threshold':LIMITS[k],
                              'rule':'max' if k==3 else 'min'})
            candidates.append({'candidate':j+1,'decision':'accept' if a[j] else 'reject' if r[j] else 'abstain','constraints':items})
        return {'used':self.used,'budget':self.budget,'pool':int(self.N.sum()),'confidence':.95,
                'scope':'fixed audit pool only','pending_record':None if self.pending is None else self.pending[1],
                'confidence_warning':self.warning,'candidates':candidates}

    def next_record(self):
        if self.pending is not None:return self.pending[1]
        low,high,a,r=self.intervals()
        if self.warning or self.used>=self.budget or (a|r).all():return None
        remaining=self.N-self.n;active=~(a|r)[:,None] & (low<0) & (high>=0)
        impact=(np.abs(self.A)*active[:,:,None]/np.maximum(high-low,1e-12)[:,:,None]).sum((0,1))
        score=impact*(self.U-self.L)/(self.n+1);score[remaining==0]=0
        if not score.any():score=remaining*np.any(self.A!=0,axis=(0,1))
        if not score.any():return None
        h=int(np.argmax(score));idx=int(self.order[h][self.n[h]])
        self.pending=(h,idx);return idx

    def submit(self, record_id, label):
        if self.pending is None or self.pending[1]!=record_id:
            raise ValueError('label must match the current pending record')
        h,_=self.pending;self.n[h]+=1;self.s[h]+=label;self.used+=1
        lo,hi=exact_bounds(int(self.N[h]),int(self.n[h]),int(self.s[h]),len(self.N))
        self.L[h]=max(self.L[h],lo);self.U[h]=min(self.U[h],hi)
        if self.L[h]>self.U[h]:
            self.warning=True
            self.L[h]=self.s[h];self.U[h]=self.s[h]+self.N[h]-self.n[h]
        self.pending=None
        return self.report()

app=FastAPI(title='RepairLens X',version='3.0.0',description='Local research prototype; no authentication or durable storage.')
_sessions={};_lock=RLock();MAX_SESSIONS=16;TTL=3600

def _prune():
    now=monotonic()
    for key in list(_sessions):
        if now-_sessions[key].created>TTL:del _sessions[key]

def _get(key):
    _prune()
    if key not in _sessions:raise HTTPException(404,'audit not found or expired')
    return _sessions[key]

@app.get('/health')
def health():return {'status':'ok','version':'3.0.0'}

@app.post('/audits',status_code=201)
def create(spec:CreateAudit):
    with _lock:
        _prune()
        if len(_sessions)>=MAX_SESSIONS:raise HTTPException(503,'session capacity reached')
        try:session=Session(spec)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        key=uuid4().hex;_sessions[key]=session
        return {'audit_id':key,**session.report()}

@app.get('/audits/{key}')
def status(key:str):
    with _lock:return _get(key).report()

@app.post('/audits/{key}/next')
def next_label(key:str):
    with _lock:
        session=_get(key);return {'record_id':session.next_record(),**session.report()}

@app.post('/audits/{key}/labels')
def submit_label(key:str,spec:Label):
    with _lock:
        try:return _get(key).submit(spec.record_id,spec.label)
        except ValueError as exc:raise HTTPException(409,str(exc)) from exc

@app.delete('/audits/{key}',status_code=204)
def delete(key:str):
    with _lock:
        _get(key);del _sessions[key]
