# RepairLens X v4 — persistent audit console

This is a single-operator product prototype, not a multi-tenant SaaS. It adds a browser console, token-protected API, SQLite audit persistence and exportable acquisition evidence. Existing v3 research API is preserved. No secrets are committed.

## Local run (PowerShell)
```powershell
python -m pip install -r requirements-api.txt
$env:REPAIRLENS_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:REPAIRLENS_DB = "repairlens.sqlite3"
python -m uvicorn product_service:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. Enter the generated token from your own environment. The dashboard has a four-record illustrative input. Create an audit, request each record index, submit its verified binary label, and export JSON evidence. The real Wine demo is still available through `python demo_api.py`.

## Deployment boundary
SQLite transactions serialize state changes; pending records and acquired labels survive a process restart. Prediction/group matrices remain frozen. A bearer token protects all audit data routes, not the static shell or health check. Requests are capped at 1 MiB, audits at 32, records at 5,000, candidates at eight. Session data and audit evidence are sensitive: secure the database with filesystem access, backups and retention controls. Evidence logs are not tamper-proof. No tenant isolation, account lifecycle, TLS termination, rate limiting, distributed storage or independent penetration test. Do not expose this prototype directly to the internet. Use a trusted machine or authenticated TLS reverse proxy. Keep the token out of Git, screenshots and logs. Database contents and browser evidence exports are not encrypted by this app. Schema/version changes require migration planning.

## Docker
Build `docker build -t repairlens-x .`. Supply the token via an existing environment variable using `docker run --rm -e REPAIRLENS_TOKEN -p 127.0.0.1:8000:8000 -v repairlens-data:/data repairlens-x`. The named volume holds the SQLite database.

## Verification
Run `python -m unittest -v`. Product tests cover unauthorized access, missing configuration, persistence across app instances, duplicate/wrong-record rejection, label-free creation, payload bounds, budget enforcement, evidence export, deletion and static asset responses. Browser interaction testing, load testing and independent security review remain separate work.
