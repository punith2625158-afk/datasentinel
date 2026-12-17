"""Single-operator persistent RepairLens product. Run behind TLS; no multi-tenancy."""
import hmac,json,os,sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from uuid import uuid4
import numpy as np
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import FileResponse, JSONResponse
from audit_service import CreateAudit,Label,Session

MAX_BODY=1024*1024
MAX_AUDITS=32
ROOT=Path(__file__).resolve().parent

class Boundary:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':
            return await self.app(scope,receive,send)
        async def safe_send(message):
            if message['type']=='http.response.start':
                headers=list(message.get('headers',[]))
                headers.extend([(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),(b'referrer-policy',b'no-referrer'),(b'cache-control',b'no-store'),(b'content-security-policy',b"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")])
                message={**message,'headers':headers}
            await send(message)
        if scope['method'] in ('POST','PUT','PATCH'):
            chunks=[];size=0
            while True:
                msg=await receive()
                if msg['type']=='http.disconnect':return
                body=msg.get('body',b'');size+=len(body)
                if size>MAX_BODY:
                    return await JSONResponse({'detail':'request exceeds 1 MiB'},status_code=413)(scope,receive,safe_send)
                chunks.append(body)
                if not msg.get('more_body',False):break
            sent=False
            async def buffered():
                nonlocal sent
                if sent:return await receive()
                sent=True
                return {'type':'http.request','body':b''.join(chunks),'more_body':False}
            return await self.app(scope,buffered,safe_send)
        return await self.app(scope,receive,safe_send)

class Store:
    def __init__(self,path):
        self.path=str(path);self.lock=RLock()
        with self.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS audits (id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
            db.execute('CREATE TABLE IF NOT EXISTS events (audit_id TEXT NOT NULL REFERENCES audits(id) ON DELETE CASCADE, seq INTEGER NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(audit_id,seq))')
    @contextmanager
    def tx(self):
        with self.lock:
            db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
            db.row_factory=sqlite3.Row
            try:
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('BEGIN IMMEDIATE')
                yield db
                db.commit()
            except BaseException:
                db.rollback();raise
            finally:db.close()
    @staticmethod
    def dump(s):
        return json.dumps({'version':1,'used':s.used,'pending':s.pending,'warning':s.warning,**{k:getattr(s,k).tolist() for k in ('n','s','L','U','order') if k!='order'},'order':[x.tolist() for x in s.order]},separators=(',',':'))
    @staticmethod
    def load(row):
        spec=CreateAudit.model_validate_json(row['spec']);s=Session(spec);v=json.loads(row['state'])
        if v['version']!=1:raise RuntimeError('unsupported state schema')
        for k in ('n','s','L','U'):setattr(s,k,np.array(v[k],dtype=int))
        s.order=[np.array(x,dtype=int) for x in v['order']]
        s.used=v['used'];s.pending=tuple(v['pending']) if v['pending'] is not None else None;s.warning=v['warning']
        return s
    @staticmethod
    def row(db,key):
        r=db.execute('SELECT * FROM audits WHERE id=?',(key,)).fetchone()
        if r is None:raise HTTPException(404,'audit not found')
        return r
    @staticmethod
    def event(db,key,kind,data):
        seq=db.execute('SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE audit_id=?',(key,)).fetchone()[0]
        db.execute('INSERT INTO events VALUES (?,?,?,?)',(key,seq,kind,json.dumps(data,separators=(',',':'))))
    def save(self,db,key,s):
        db.execute('UPDATE audits SET state=? WHERE id=?',(self.dump(s),key))

def create_app(path=None,token=None):
    app=FastAPI(title='RepairLens X',version='4.0.0',docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(Boundary)
    # Lazy initialization avoids creating DB files just by importing the module.
    store=None;init_lock=RLock()
    def dbstore():
        nonlocal store
        with init_lock:
            if store is None:
                target=path or os.environ.get('REPAIRLENS_DB','repairlens.sqlite3')
                if target==':memory:':raise RuntimeError('use a persistent SQLite file')
                store=Store(target)
            return store
    def auth(authorization:str|None=Header(default=None)):
        expected=token if token is not None else os.environ.get('REPAIRLENS_TOKEN','')
        if len(expected)<32:raise HTTPException(503,'server access token not configured')
        supplied=(authorization or '').removeprefix('Bearer ') if (authorization or '').startswith('Bearer ') else ''
        if not hmac.compare_digest(supplied.encode(),expected.encode()):
            raise HTTPException(401,'invalid access token',headers={'WWW-Authenticate':'Bearer'})
    secured=[Depends(auth)]
    @app.get('/health')
    def health():return {'status':'ok','version':'4.0.0'}
    @app.get('/')
    def dashboard():return FileResponse(ROOT/'web'/'index.html',media_type='text/html')
    @app.get('/assets/app.js')
    def script():return FileResponse(ROOT/'web'/'app.js',media_type='application/javascript')
    @app.get('/assets/style.css')
    def stylesheet():return FileResponse(ROOT/'web'/'style.css',media_type='text/css')
    @app.get('/api/audits',dependencies=secured)
    def listing():
        store=dbstore()
        with store.tx() as db:
            rows=db.execute('SELECT * FROM audits ORDER BY created DESC,id').fetchall()
            return [{'audit_id':r['id'],'created':r['created'],**store.load(r).report()} for r in rows]
    @app.post('/api/audits',dependencies=secured,status_code=201)
    def create(spec:CreateAudit):
        store=dbstore()
        with store.tx() as db:
            if db.execute('SELECT COUNT(*) FROM audits').fetchone()[0]>=MAX_AUDITS:raise HTTPException(409,'audit capacity reached; delete an old audit')
            try:s=Session(spec)
            except ValueError as exc:raise HTTPException(422,str(exc)) from exc
            key=uuid4().hex
            db.execute('INSERT INTO audits (id,spec,state) VALUES (?,?,?)',(key,spec.model_dump_json(),store.dump(s)))
            store.event(db,key,'created',{'pool':len(spec.predictions),'budget':spec.budget})
            return {'audit_id':key,**s.report()}
    @app.get('/api/audits/{key}',dependencies=secured)
    def report(key:str):
        store=dbstore()
        with store.tx() as db:return store.load(store.row(db,key)).report()
    @app.post('/api/audits/{key}/next',dependencies=secured)
    def next_label(key:str):
        store=dbstore()
        with store.tx() as db:
            s=store.load(store.row(db,key));previous=s.pending
            idx=s.next_record()
            if previous is None and idx is not None:
                store.save(db,key,s);store.event(db,key,'requested',{'record_id':idx})
            return {'record_id':idx,**s.report()}
    @app.post('/api/audits/{key}/labels',dependencies=secured)
    def submit(key:str,label:Label):
        store=dbstore()
        with store.tx() as db:
            s=store.load(store.row(db,key))
            try:r=s.submit(label.record_id,label.label)
            except ValueError as exc:raise HTTPException(409,str(exc)) from exc
            store.save(db,key,s);store.event(db,key,'labeled',label.model_dump())
            return r
    @app.get('/api/audits/{key}/evidence',dependencies=secured)
    def evidence(key:str):
        store=dbstore()
        with store.tx() as db:
            row=store.row(db,key)
            events=db.execute('SELECT seq,kind,data FROM events WHERE audit_id=? ORDER BY seq',(key,)).fetchall()
            return {'audit_id':key,'created':row['created'],'report':store.load(row).report(),'events':[{'seq':e['seq'],'kind':e['kind'],'data':json.loads(e['data'])} for e in events]}
    @app.delete('/api/audits/{key}',dependencies=secured,status_code=204)
    def delete(key:str):
        store=dbstore()
        with store.tx() as db:
            store.row(db,key);db.execute('DELETE FROM audits WHERE id=?',(key,))
    return app

app=create_app()
