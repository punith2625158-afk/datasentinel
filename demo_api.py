"""Offline end-to-end demo. The oracle is client-side only, never sent at creation."""
import json
from fastapi.testclient import TestClient
from experiment import setup
from audit_service import app

if __name__=='__main__':
    p,g,y=setup('wine',42)
    with TestClient(app) as client:
        r=client.post('/audits',json={'predictions':p.tolist(),'groups':g.astype(int).tolist(),'budget':8,'seed':42});r.raise_for_status();key=r.json()['audit_id'];url='/audits/'+key
        while True:
            r=client.post(url+'/next');r.raise_for_status();idx=r.json()['record_id']
            if idx is None:break
            r=client.post(url+'/labels',json={'record_id':idx,'label':int(y[idx])});r.raise_for_status()
        r=client.get(url);r.raise_for_status();print(json.dumps(r.json(),indent=2))
        client.delete(url)
