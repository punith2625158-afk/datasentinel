import unittest
from fastapi.testclient import TestClient
from audit_service import app, _sessions, CreateAudit, Session

class ServiceTests(unittest.TestCase):
    def setUp(self):
        _sessions.clear();self.client=TestClient(app)
        self.payload={'predictions':[[0,1],[1,0],[0,1],[1,0]],'groups':[[1,1,1]]*4,'budget':4,'seed':3}
    def create(self):
        r=self.client.post('/audits',json=self.payload);self.assertEqual(r.status_code,201);return r.json()['audit_id']
    def test_health(self):self.assertEqual(self.client.get('/health').json()['status'],'ok')
    def test_invalid_budget(self):
        self.payload['budget']=5;self.assertEqual(self.client.post('/audits',json=self.payload).status_code,422)
    def test_reject_extra_labels(self):
        self.payload['labels']=[1,0,1,0];self.assertEqual(self.client.post('/audits',json=self.payload).status_code,422)
    def test_nonbinary(self):
        self.payload['predictions'][0][0]=2;self.assertEqual(self.client.post('/audits',json=self.payload).status_code,422)
    def test_budget_and_pending(self):
        self.payload['budget']=1;k=self.create();url='/audits/'+k
        rec=self.client.post(url+'/next').json()['record_id'];self.assertIsNotNone(rec)
        self.assertEqual(self.client.post(url+'/next').json()['record_id'],rec)
        self.assertEqual(self.client.post(url+'/labels',json={'record_id':(rec+1)%4,'label':1}).status_code,409)
        self.assertEqual(self.client.post(url+'/labels',json={'record_id':rec,'label':1}).json()['used'],1)
        self.assertEqual(self.client.post(url+'/labels',json={'record_id':rec,'label':1}).status_code,409)
        self.assertIsNone(self.client.post(url+'/next').json()['record_id'])
    def test_census_accept(self):
        k=self.create();url='/audits/'+k;truth=[1,0,1,0]
        for _ in range(4):
            rec=self.client.post(url+'/next').json()['record_id']
            if rec is None:break
            self.client.post(url+'/labels',json={'record_id':rec,'label':truth[rec]})
        self.assertEqual(self.client.get(url).json()['candidates'][0]['decision'],'accept')
    def test_delete(self):
        k=self.create();self.assertEqual(self.client.delete('/audits/'+k).status_code,204)
        self.assertEqual(self.client.get('/audits/'+k).status_code,404)
    def test_zero_budget(self):
        self.payload['budget']=0;k=self.create();self.assertIsNone(self.client.post('/audits/'+k+'/next').json()['record_id'])
    def test_deterministic_selection(self):
        spec=CreateAudit(**self.payload);a,b=Session(spec),Session(spec)
        self.assertEqual(a.next_record(),b.next_record())
    def test_missing_groups(self):
        self.payload['groups']=[[1,0,1]]*4;self.assertEqual(self.client.post('/audits',json=self.payload).status_code,422)

if __name__=='__main__':unittest.main()
