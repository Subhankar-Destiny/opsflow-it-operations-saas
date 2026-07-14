# OpsFlow IT Operations SaaS

A polished, publicly testable IT operations command center for an Upwork/GitHub portfolio. It combines asset lifecycle management, service desk workflows, change approvals, TCP monitoring, analytics, role-based access, activity logs and a JSON API.

## Demo accounts

- Admin: `admin@demo.local`
- Agent: `agent@demo.local`
- Viewer: `viewer@demo.local`
- Password: `Demo123!`

## Features

- SaaS-style responsive interface
- Role-based access (admin, agent, viewer)
- Asset inventory and lifecycle risk
- Service desk with SLA deadlines
- Change management and admin approvals
- Public TCP endpoint monitoring
- Executive charts and operational KPIs
- Audit/activity timeline
- JSON API at `/api/summary`
- Health endpoint at `/health`
- One-click admin demo reset
- Seeded realistic demo data
- Render deployment configuration
- Automated tests

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5003`.

## Deploy to Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Health check: `/health`

> Demo data uses SQLite and may reset after free-tier redeployments. For permanent production storage, connect PostgreSQL.
