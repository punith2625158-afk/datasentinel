import tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
from product_service import create_app,MAX_BODY

class ProductTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'audit.sqlite3';self.token='a'*32
        self.headers={'Authorization':'Bearer '+self.token}
        self.client=TestClient(create_app(self.db,self.token),headers=self.headers)
        self.payload={'predictions':[[0,1],[1,0],[0,1],[1,0]],'groups':[[1,1,1]]*4,'budget':4,'seed':3}
    def create(self):
        r=self.client.post('/api/audits',json=self.payload);self.assertEqual(r.status_code,201);return '/api/audits/'+r.json()['audit_id']
    def test_auth(self):
        for header in ({},{'Authorization':'Bearer wrong'}):
            self.assertEqual(TestClient(create_app(self.db,self.token)).get('/api/audits',headers=header).status_code,401)
    def test_fail_closed(self):
        self.assertEqual(TestClient(create_app(self.db,'')).get('/api/audits').status_code,503)
    def test_persistence_restart(self):
        u=self.create();idx=self.client.post(u+'/next').json()['record_id']
        c=TestClient(create_app(self.db,self.token),headers=self.headers)
        self.assertEqual(c.post(u+'/next').json()['record_id'],idx)
        self.assertEqual(c.post(u+'/labels',json={'record_id':idx,'label':1}).status_code,200)
        c2=TestClient(create_app(self.db,self.token),headers=self.headers)
        self.assertEqual(c2.get(u).json()['used'],1)
        self.assertEqual([x['kind'] for x in c2.get(u+'/evidence').json()['events']],['created','requested','labeled'])
    def test_duplicate_label(self):
        u=self.create();idx=self.client.post(u+'/next').json()['record_id'];payload={'record_id':idx,'label':0}
        self.assertEqual(self.client.post(u+'/labels',json=payload).status_code,200)
        self.assertEqual(self.client.post(u+'/labels',json=payload).status_code,409)
        self.assertEqual(self.client.get(u).json()['used'],1)
    def test_no_labels_at_create(self):
        self.payload['labels']=[1]*4;self.assertEqual(self.client.post('/api/audits',json=self.payload).status_code,422)
    def test_payload_limit(self):
        r=self.client.post('/api/audits',content=b'x'*(MAX_BODY+1));self.assertEqual(r.status_code,413)
    def test_dashboard_assets(self):
        for url in ('/','/assets/app.js','/assets/style.css'):
            r=self.client.get(url);self.assertEqual(r.status_code,200);self.assertIn("frame-ancestors 'none'",r.headers['content-security-policy'])
    def test_delete_and_list(self):
        u=self.create();self.assertEqual(len(self.client.get('/api/audits').json()),1)
        self.assertEqual(self.client.delete(u).status_code,204)
        self.assertEqual(self.client.get(u+'/evidence').status_code,404)
        self.assertEqual(self.client.get('/api/audits').json(),[])
    def test_budget(self):
        self.payload['budget']=1;u=self.create();idx=self.client.post(u+'/next').json()['record_id']
        self.client.post(u+'/labels',json={'record_id':idx,'label':1})
        self.assertIsNone(self.client.post(u+'/next').json()['record_id'])
    def test_wrong_record_rollback(self):
        u=self.create();idx=self.client.post(u+'/next').json()['record_id']
        self.assertEqual(self.client.post(u+'/labels',json={'record_id':(idx+1)%4,'label':0}).status_code,409)
        self.assertEqual(self.client.get(u).json()['used'],0)
        self.assertEqual(self.client.get(u).json()['pending_record'],idx)

if __name__=='__main__':unittest.main()
