---
title: "Operations Runbook"
sno: 11
category: devops
status: complete
---

# 11 — Operations Runbook

Incident response playbooks for the PingNest FTE production system.
Each playbook: symptom → diagnose → fix → verify.

```yaml
namespace:    customer-success-fte
api_deploy:   fte-api
worker_deploy: fte-worker
health_url:   http://localhost:8000/health
metrics_url:  http://localhost:8000/metrics/channels
```

---

## Playbook 1 — API Pod Not Responding

**Symptom:** `/health` returns 5xx or times out. Grafana `FTEApiDown` alert fires.

### Diagnose

```bash
# See pod state
kubectl get pods -n customer-success-fte

# Full pod details — look for OOMKilled, CrashLoopBackOff, Pending
kubectl describe pod <pod-name> -n customer-success-fte

# Last 100 lines of logs
kubectl logs <pod-name> -n customer-success-fte --tail=100
```

### Common Causes

```yaml
causes:
  db_pool_exhausted:
    log_pattern:  "too many connections"
    fix:          increase POSTGRES_MAX_CONNECTIONS in configmap.yaml → rollout restart

  openai_key_expired:
    log_pattern:  "401 Unauthorized" or "Invalid API key"
    fix:          rotate OPENAI_API_KEY in secrets.yaml → rollout restart

  oom_killed:
    log_pattern:  OOMKilled in describe output
    fix:          increase memory limit in deployment-api.yaml (currently 1Gi → try 2Gi)

  crash_loop:
    log_pattern:  CrashLoopBackOff
    fix:          check previous container logs (see Playbook 6)
```

### Fix

```bash
kubectl rollout restart deploy/fte-api -n customer-success-fte
kubectl rollout status deploy/fte-api -n customer-success-fte
```

### Verify

```bash
curl http://localhost:8000/health
# Expect: {"status": "ok", ...}
```

---

## Playbook 2 — Tickets Stuck in Kafka (Not Processed)

**Symptom:** Web form submits return `{status: "processing"}` and never resolve. Tickets stay `open` indefinitely.

### Diagnose

```bash
# Check worker pods
kubectl get pods -n customer-success-fte -l app=fte-worker
kubectl logs deploy/fte-worker -n customer-success-fte --tail=50

# Check ticket statuses in DB
# (run from outside cluster or via kubectl exec)
# SELECT status, COUNT(*) FROM tickets GROUP BY status;
```

### Common Causes

```yaml
causes:
  worker_crashed_mid_message:
    symptom:  Message left uncommitted — consumer restarts and reprocesses
    fix:      Restart worker; asyncio.create_task fallback handles it

  openai_rate_limit:
    log_pattern:  "429 Too Many Requests"
    fix:          Wait for rate limit window; restart worker

  db_pool_exhausted:
    symptom:  Both API and worker logging DB timeout errors
    fix:      Restart both deployments
```

### Fix

```bash
kubectl rollout restart deploy/fte-worker -n customer-success-fte

# If both API and worker affected:
kubectl rollout restart deploy/fte-api deploy/fte-worker -n customer-success-fte
```

### Verify

```bash
# Submit a test ticket and watch it resolve
curl -X POST http://localhost:8000/support/submit \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","email":"test@example.com","subject":"Test ticket","category":"general","message":"This is a test message for verification."}'
# Then poll GET /support/ticket/{ticket_id} — should resolve within 30s
```

---

## Playbook 3 — WhatsApp Messages Not Delivering

**Symptom:** Twilio Console shows messages as failed. `/webhooks/whatsapp/status` logs show `status=failed`.

### Diagnose

```bash
# Check webhook logs
kubectl logs deploy/fte-api -n customer-success-fte --tail=100 | grep whatsapp

# Check Twilio Console
# Messaging → Logs → filter by error code
```

### Common Causes

```yaml
causes:
  invalid_twilio_signature:
    symptom:  403 responses in webhook logs
    fix:      Verify TWILIO_AUTH_TOKEN matches Twilio Console → Account Settings

  ngrok_tunnel_down:
    symptom:  Twilio logs show connection refused or timeout
    fix:      Restart ngrok; update webhook URL in Twilio Console

  sandbox_daily_limit:
    symptom:  Twilio error 21470 or similar
    context:  Sandbox = 5 outbound messages/day
    fix:      Wait until midnight UTC; or upgrade to Twilio production number

  reserved_keyword_sent:
    symptom:  User stops receiving messages (auto-opted-out)
    fix:      User sends "START" to +14155238886 to re-opt-in
```

### Fix

```bash
# Restart ngrok and re-register webhook URL
# In Twilio Console: WhatsApp → Sandbox → "When a message comes in" field
# Set to: https://<new-ngrok-id>.ngrok.io/webhooks/whatsapp
```

---

## Playbook 4 — Gmail Webhooks Not Triggering

**Symptom:** Emails received in Gmail inbox but agent never processes them. No entries in `/webhooks/gmail` logs.

### Diagnose

```bash
# Check Gmail webhook logs
kubectl logs deploy/fte-api -n customer-success-fte --tail=50 | grep gmail

# Check Pub/Sub subscription backlog in Google Cloud Console
# Pub/Sub → Subscriptions → gmail-push-sub → "Message backlog"
```

### Common Causes

```yaml
causes:
  oauth_token_expired:
    symptom:  "Token expired" or 401 in logs
    fix:      Re-run OAuth flow: uv run python production/channels/gmail_handler.py --auth-only

  gmail_watch_expired:
    symptom:  Pub/Sub pushes stop; watch registered for 7 days
    expiry:   2026-05-07 (from 2026-04-30 registration)
    fix:      uv run python -m production.channels.gmail_handler --setup-watch

  ngrok_tunnel_down:
    symptom:  Google Pub/Sub can't reach push endpoint
    fix:      Restart ngrok; update Pub/Sub subscription push URL in Google Cloud Console

  pub_sub_flood:
    symptom:  Server overwhelmed (3-4 pushes per email from 74.125.208.x)
    fix:      Gmail webhook already returns 204 immediately — this is handled
```

### Fix

```bash
# Renew Gmail watch (run every 7 days)
uv run python -m production.channels.gmail_handler --setup-watch

# Re-authenticate OAuth (if token expired)
uv run python production/channels/gmail_handler.py --auth-only
```

---

## Playbook 5 — High Escalation Rate (> 25%)

**Symptom:** `GET /metrics/channels` shows escalation rate above threshold. `FTEHighEscalationRate` alert fires.

### Diagnose

```bash
curl http://localhost:8000/metrics/channels | python -m json.tool

# Check recent escalation reasons in DB
# SELECT resolution_notes, COUNT(*) FROM tickets
# WHERE status='escalated' AND created_at > NOW() - INTERVAL '1 hour'
# GROUP BY resolution_notes ORDER BY COUNT(*) DESC LIMIT 20;
```

### Common Causes

```yaml
causes:
  missing_knowledge_base_content:
    symptom:  Many tickets with resolution_notes = "knowledge_base_search_failed"
    fix:      Add missing docs to context/product-docs.md → re-run seed_knowledge_base.py

  new_product_feature_launched:
    symptom:  Spike in escalations for one category
    fix:      Add documentation for new feature to product-docs.md

  hard_escalation_rules_triggered:
    rules:
      - any pricing question       → always escalates (by design)
      - any refund request         → always escalates (by design)
      - mentions lawyer/legal/sue  → always escalates (by design)
      - sentiment_score < 0.3      → always escalates (by design)
      - 2 failed KB searches       → always escalates (by design)
    note: These are intentional — if they're the cause, the rate is acceptable
```

### Fix

```bash
# Add new content and re-embed
# 1. Edit context/product-docs.md
# 2. Re-seed the knowledge base
uv run python src/agent/seed_knowledge_base.py
```

---

## Playbook 6 — Pod in CrashLoopBackOff

**Symptom:** `kubectl get pods` shows `CrashLoopBackOff` state.

### Diagnose

```bash
# Full pod details
kubectl describe pod <name> -n customer-success-fte

# Logs from PREVIOUS (crashed) container
kubectl logs <name> -n customer-success-fte --previous

# Common root causes table:
```

```yaml
crash_causes:
  missing_env_var:
    symptom:  KeyError or missing required config in logs
    fix:      Verify ConfigMap (configmap.yaml) and Secret (secrets.yaml) are applied
    command:  kubectl apply -f k8s/configmap.yaml -f k8s/secrets.yaml

  db_not_reachable:
    symptom:  "Connection refused" to POSTGRES_HOST
    fix:      Verify POSTGRES_HOST points to correct service or host.docker.internal
    command:  kubectl get svc -n customer-success-fte

  kafka_not_reachable:
    symptom:  "NoBrokersAvailable" in worker logs
    behavior: Worker fails gracefully; API runs in direct asyncio.create_task mode
    fix:      Start Kafka with: docker compose up -d kafka zookeeper

  invalid_openai_key:
    symptom:  "Invalid API key" on first agent call
    fix:      Rotate key in secrets.yaml → kubectl apply → rollout restart
```

### Fix

```bash
# After fixing root cause — force restart
kubectl rollout restart deploy/fte-api deploy/fte-worker -n customer-success-fte
kubectl rollout status deploy/fte-api -n customer-success-fte
kubectl rollout status deploy/fte-worker -n customer-success-fte
```

---

## Quick Reference Commands

```bash
# Health check
curl http://localhost:8000/health

# Channel KPIs
curl http://localhost:8000/metrics/channels | python -m json.tool

# Scale API up manually (e.g., for expected load spike)
kubectl scale deploy/fte-api --replicas=10 -n customer-success-fte

# Force rollout after secret rotation
kubectl rollout restart deploy/fte-api deploy/fte-worker -n customer-success-fte

# Watch HPA auto-scaling in real time
kubectl get hpa -n customer-success-fte --watch

# Tail logs from all API pods simultaneously
kubectl logs -n customer-success-fte -l app=fte-api --follow

# Tail logs from all worker pods simultaneously
kubectl logs -n customer-success-fte -l app=fte-worker --follow

# Connect to DB from inside cluster (debug)
kubectl run pg-debug --image=postgres:16 -it --rm -n customer-success-fte \
  -- psql postgresql://postgres:<password>@host.docker.internal:5432/fte_db

# Check all pod statuses
kubectl get pods -n customer-success-fte

# Check events (useful for scheduling/image pull failures)
kubectl get events -n customer-success-fte --sort-by='.lastTimestamp'
```

---

> ← Back to [00-contents.md](00-contents.md)
