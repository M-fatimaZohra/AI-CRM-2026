---
title: "Deployment Guide"
sno: 15
category: devops
status: complete
---

# 15 — Deployment Guide

End-to-end setup: local development → production Kubernetes, with channel
integration steps for Gmail Pub/Sub and Twilio WhatsApp.

---

## Prerequisites

```yaml
required:
  - Docker Desktop (running)
  - uv  (pip install uv)
  - minikube  (for Kubernetes)
  - OpenAI API key
  - Twilio account with WhatsApp Sandbox enabled
  - Google Cloud project with Gmail API + Pub/Sub API enabled
```

---

## Local Development

### Step 1 — Clone and install

```bash
git clone <repo>
cd crm-fte-saas-ai-agent
uv sync --extra test
```

### Step 2 — Configure environment

```bash
cp .env.example .env
# Fill in: OPENAI_API_KEY, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, POSTGRES_PASSWORD
```

### Step 3 — Start infrastructure

```bash
docker compose up -d
# Starts: PostgreSQL 16 + pgvector, Kafka, Zookeeper, Kafka UI, pgAdmin
```

### Step 4 — Apply database schema

```bash
psql -h localhost -U postgres -d fte_db -f production/database/schema.sql
```

### Step 5 — Seed knowledge base

```bash
uv run python src/agent/seed_knowledge_base.py
# Seeds 35 chunks from context/product-docs.md into pgvector (1536-dim embeddings)
```

### Step 6 — Start API server

```bash
uv run uvicorn production.api.main:app --reload --port 8000
```

### Step 7 — Start Next.js web form

```bash
cd src/web-form/pingnest-support
npm install
npm run dev
# Opens at http://localhost:3000
```

### Verify

```bash
curl http://localhost:8000/health
# Expect: {"status": "ok", "channels": {"email":"active","whatsapp":"active","web_form":"active"}}
```

---

## Kubernetes Deployment (minikube)

### Step 1 — Build image

```bash
docker build -t pingnest-fte:latest .
```

### Step 2 — Load into minikube

```bash
minikube image load pingnest-fte:latest
```

### Step 3 — Encode secrets

```bash
echo -n "your-openai-key"    | base64   # → paste into k8s/secrets.yaml
echo -n "your-twilio-sid"    | base64
echo -n "your-twilio-token"  | base64
echo -n "your-postgres-pass" | base64
```

### Step 4 — Apply manifests (order matters)

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/deployment-api.yaml
kubectl apply -f k8s/deployment-worker.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/ingress.yaml
kubectl apply -f k8s/hpa.yaml
kubectl apply -f k8s/monitoring.yaml
```

### Step 5 — Verify

```bash
kubectl get pods -n customer-success-fte
# Expected: 6/6 Running (3× fte-api, 3× fte-worker)

kubectl logs -n customer-success-fte deploy/fte-api
# Check for: "Application startup complete"
```

### Step 6 — Access the API

```bash
minikube service fte-api-svc -n customer-success-fte --url
# Or use minikube tunnel for ingress at fte.pingnest.local
```

---

## Gmail Pub/Sub Integration

```yaml
gmail_setup_steps:
  1: Enable Gmail API and Pub/Sub API in Google Cloud Console
  2: Run OAuth flow once
     command: uv run python production/channels/gmail_handler.py --auth-only
     output:  .secrets/gmail_token.json

  3: Start ngrok tunnel
     command: ngrok http 8000
     note:    Copy the https URL

  4: Create Pub/Sub subscription with push endpoint
     endpoint: https://<ngrok-id>.ngrok.io/webhooks/gmail

  5: Register Gmail watch
     command: uv run python -m production.channels.gmail_handler --setup-watch
     expiry:  7 days — re-run weekly

watch_renewal:
  command: uv run python -m production.channels.gmail_handler --setup-watch
  schedule: Weekly (watch expires every 7 days)
  cron_equivalent: 0 9 * * MON
```

---

## Twilio WhatsApp Integration

```yaml
twilio_setup_steps:
  1: Join sandbox
     action: Send "join <sandbox-word>" to +14155238886
     note:   Do NOT send reserved keywords: stop, start, unstop, help, cancel, quit

  2: Set inbound webhook
     console: Twilio Console → Messaging → Sandbox Settings
     url: https://<ngrok-id>.ngrok.io/webhooks/whatsapp

  3: Set status callback URL
     url: https://<ngrok-id>.ngrok.io/webhooks/whatsapp/status

sandbox_limits:
  outbound_per_day: 5  (sandbox only)
  production_fix:   Use Twilio production number — no daily limit
```

---

## Environment Variables Reference

```yaml
environment_variables:
  OPENAI_API_KEY:
    required: true
    desc:     OpenAI API key for agent + embeddings (text-embedding-3-small)

  DRY_RUN:
    required: false
    default:  "true"
    desc:     Skip real sends when true. Set false only in production.

  ENVIRONMENT:
    required: false
    default:  development
    desc:     Label for health endpoint + logging

  POSTGRES_HOST:
    default:  localhost
  POSTGRES_PORT:
    default:  5432
  POSTGRES_DB:
    default:  fte_db
  POSTGRES_USER:
    default:  postgres
  POSTGRES_PASSWORD:
    required: true

  KAFKA_BOOTSTRAP_SERVERS:
    default:  localhost:9092
    note:     Consumer only works on Linux (K8s pods). Windows uses asyncio fallback.

  TWILIO_ACCOUNT_SID:
    required: when DRY_RUN=false
  TWILIO_AUTH_TOKEN:
    required: when DRY_RUN=false
  TWILIO_WHATSAPP_NUMBER:
    default:  whatsapp:+14155238886  (sandbox)

  GMAIL_TOKEN_PATH:
    default:  .secrets/gmail_token.json
  GMAIL_CREDENTIALS_PATH:
    default:  .secrets/gmail_credentials.json

  LOG_LEVEL:
    default:  INFO
```

---

## Useful Dev Commands

```bash
# Run all tests
uv run pytest tests/ -v --basetemp=D:/pytest_tmp

# Load test (server must be running)
uv run locust -f tests/load_test.py --host http://localhost:8000

# Check DB ticket counts
psql -h localhost -U postgres -d fte_db \
  -c "SELECT source_channel, status, COUNT(*) FROM tickets GROUP BY 1,2 ORDER BY 1,2;"

# Scale a deployment manually
kubectl scale deploy/fte-api --replicas=10 -n customer-success-fte

# Watch HPA
kubectl get hpa -n customer-success-fte --watch
```

---

> Next → [16-pre-test-validation.md](16-pre-test-validation.md)
