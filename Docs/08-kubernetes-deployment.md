---
title: "Kubernetes Deployment"
sno: 08
category: devops
status: complete
---

# 08 — Kubernetes Deployment

## Cluster Architecture

```
customer-success-fte namespace
────────────────────────────────────────────────────────────
  ┌─────────────────────────────────────────────────────┐
  │                  INGRESS (nginx)                     │
  │          host: fte.pingnest.local → :80              │
  └───────────────────────┬─────────────────────────────┘
                          │
  ┌───────────────────────▼─────────────────────────────┐
  │                SERVICE (ClusterIP)                   │
  │              port 80 → targetPort 8000               │
  └──────┬────────────┬──────────────┬──────────────────┘
         │            │              │
  ┌──────▼──┐  ┌──────▼──┐  ┌───────▼─┐
  │ fte-api │  │ fte-api │  │ fte-api │   ← 3 replicas (→ 20 max)
  │ pod 1   │  │ pod 2   │  │ pod 3   │
  └─────────┘  └─────────┘  └─────────┘

  ┌──────────┐  ┌──────────┐  ┌──────────┐
  │ fte-wrkr │  │ fte-wrkr │  │ fte-wrkr │  ← 3 replicas (→ 30 max)
  │ pod 1    │  │ pod 2    │  │ pod 3    │
  └──────────┘  └──────────┘  └──────────┘
         │
         ▼
  Kafka → fte.tickets.incoming
  PostgreSQL (via host.docker.internal)
```

---

## Manifest Files

```yaml
k8s/
  namespace.yaml:        creates customer-success-fte namespace
  configmap.yaml:        env config — channels, response limits, feature flags
  secrets.yaml:          API keys — OpenAI, Twilio, Postgres password
  deployment-api.yaml:   3 API replicas, /health probes, resource limits
  deployment-worker.yaml: 3 worker replicas, Kafka consumer
  service.yaml:          ClusterIP — port 80 → 8000
  ingress.yaml:          nginx, host fte.pingnest.local
  hpa.yaml:              HPA — api 3→20, worker 3→30 at 70% CPU
  monitoring.yaml:       PodMonitor + PrometheusRule + Grafana dashboard
```

---

## Quick Deploy

```bash
# 1. Build image
docker build -t pingnest-fte:latest .

# 2. Load into minikube
minikube image load pingnest-fte:latest

# 3. Encode secrets
echo -n "your-openai-key" | base64
# → paste into k8s/secrets.yaml

# 4. Apply all manifests (order matters)
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/deployment-api.yaml
kubectl apply -f k8s/deployment-worker.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/ingress.yaml
kubectl apply -f k8s/hpa.yaml
kubectl apply -f k8s/monitoring.yaml

# 5. Verify
kubectl get pods -n customer-success-fte
```

**Expected output:**
```
NAME                            READY   STATUS    RESTARTS
fte-api-66b9579f47-xxxxx        1/1     Running   0
fte-api-66b9579f47-xxxxx        1/1     Running   0
fte-api-66b9579f47-xxxxx        1/1     Running   0
fte-worker-8667bff8b9-xxxxx     1/1     Running   0
fte-worker-8667bff8b9-xxxxx     1/1     Running   0
fte-worker-8667bff8b9-xxxxx     1/1     Running   0
```

---

## Auto-Scaling (HPA)

```yaml
fte-api-hpa:
  target:       fte-api deployment
  min_replicas: 3
  max_replicas: 20
  scale_at:     70% average CPU utilization

fte-worker-hpa:
  target:       fte-message-processor deployment
  min_replicas: 3
  max_replicas: 30
  scale_at:     70% average CPU utilization
```

Watch scaling in real time:
```bash
kubectl get hpa -n customer-success-fte --watch
```

---

## Health Probes

Every API pod has two probes calling `/health`:

```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 30
  # If this fails 3 times → pod is killed and replaced

readinessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 10
  # If this fails → pod is removed from load balancer (no traffic sent)
  # Pod stays alive and can recover without restart
```

---

## Resource Limits

```yaml
each_pod:
  requests:
    memory: 512Mi
    cpu:    250m
  limits:
    memory: 1Gi
    cpu:    500m
```

---

## Chaos Kill Evidence

During the 24-hour test, 11 pods were killed randomly. All recovered
automatically via Kubernetes self-healing:

```yaml
chaos_kills:
  - kill: 1  | pod: fte-worker  | recovery: ~49s  | result: 6/6 pods restored
  - kill: 2  | pod: fte-api     | recovery: ~2.5m | result: 6/6 pods restored
  - kill: 3  | pod: fte-worker  | recovery: ~104s | result: 6/6 pods restored
  - kill: 4  | pod: fte-api     | recovery: ~4m9s | result: 6/6 pods restored
  - kill: 5  | pod: fte-worker  | recovery: ~1s   | result: 6/6 pods restored
  - kill: 6  | pod: fte-api     | recovery: ~33s  | result: 6/6 pods restored
  - kill: 7  | pod: fte-worker  | recovery: ~1s   | result: 6/6 pods restored
  - kill: 8  | pod: fte-api     | recovery: ~48s  | result: 6/6 pods restored
  - kill: 9  | pod: fte-worker  | recovery: ~2s   | result: 6/6 pods restored
  - kill: 10 | pod: fte-api     | recovery: ~34s  | result: 6/6 pods restored
  - kill: 11 | pod: fte-worker  | recovery: ~35s  | result: 6/6 pods restored

summary:
  total_kills:     11
  all_recovered:   true
  cluster_uptime:  100%
  customer_impact: none  (2 surviving pods handled traffic during each restart)
```

---

## Known Windows Dev Quirk

```yaml
kafka_consumer_on_windows:
  error:   WinError 121 — semaphore timeout
  affects: Kafka consumer only (not producer)
  impact:  NONE — all channel handlers use asyncio.create_task() fallback
  fix_in:  K8s pods run Linux — consumer works perfectly there
```

---

> Next → [09-monitoring-and-metrics.md](09-monitoring-and-metrics.md)
