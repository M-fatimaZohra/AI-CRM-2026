---
title: "Monitoring & Metrics"
sno: 09
category: devops
status: complete
---

# 09 — Monitoring & Metrics

## What Gets Measured

```yaml
metrics_stack:
  collection:   In-process Python counters (no external agent needed)
  format:       Prometheus text format at GET /metrics
  scraping:     PodMonitor → Prometheus Operator (30s interval)
  alerting:     PrometheusRule with 3 alert conditions
  dashboard:    Grafana ConfigMap — "PingNest FTE — Channel Metrics"
  business_kpi: GET /metrics/channels — per-channel ticket counts + resolution rates
```

---

## Prometheus Metrics Exposed

All metrics are exported from `production/api/main.py` at `GET /metrics`.

### Counters

```
# HELP fte_http_requests_total Total HTTP requests by path
# TYPE fte_http_requests_total counter
fte_http_requests_total{path="/support/submit"}       524
fte_http_requests_total{path="/webhooks/whatsapp"}    187
fte_http_requests_total{path="/webhooks/gmail"}        96
fte_http_requests_total{path="/health"}               100
fte_http_requests_total{path="/metrics/channels"}      14
```

### P95 Latency Gauges

```
# HELP fte_request_duration_p95_seconds P95 request latency by path
# TYPE fte_request_duration_p95_seconds gauge
fte_request_duration_p95_seconds{path="/support/submit"}     0.0116
fte_request_duration_p95_seconds{path="/webhooks/whatsapp"}  0.0850
fte_request_duration_p95_seconds{path="/webhooks/gmail"}     0.0056
fte_request_duration_p95_seconds{path="/health"}             0.0028
```

---

## SLA Targets vs Actual

```yaml
sla_targets:
  p95_latency_ms:   3000   # spec requirement
  escalation_rate:  0.25   # spec requirement (<25%)
  uptime:           0.999  # spec requirement (>99.9%)
  message_loss:     0      # zero tolerance

actual_results:
  p95_submit_ms:     11.6   # 258× better than SLA
  p95_whatsapp_ms:   85     # 35× better than SLA
  p95_gmail_ms:      5.6    # 535× better than SLA
  escalation_rate:   0.130  # 13.0% — well under 25% threshold
  uptime:            1.000  # 100% — no downtime during 24h test
  message_loss:      0      # zero messages dropped
```

---

## Kubernetes Monitoring Manifests

`k8s/monitoring.yaml` contains three Kubernetes resources:

### 1. PodMonitor

Tells Prometheus Operator to scrape `/metrics` from every `fte-api` pod every 30 seconds.

```yaml
kind: PodMonitor
metadata:
  name: fte-api-monitor
  namespace: customer-success-fte
spec:
  selector:
    matchLabels:
      app: fte-api
  podMetricsEndpoints:
    - port: http
      path: /metrics
      interval: 30s
```

### 2. PrometheusRule — 3 Alert Conditions

```yaml
alerts:
  FTEHighLatency:
    condition:  fte_request_duration_p95_seconds{path="/support/submit"} > 3
    for:        5m
    severity:   warning
    meaning:    P95 latency exceeded 3s SLA — investigate agent processing time

  FTEHighEscalationRate:
    condition:  check /metrics/channels endpoint
    for:        2m
    severity:   info
    meaning:    Escalation rate may be above 25% — review knowledge base coverage

  FTEApiDown:
    condition:  up{job="fte-api"} == 0
    for:        2m
    severity:   critical
    meaning:    Pod has been down for 2+ minutes — K8s should have restarted it
```

### 3. Grafana Dashboard

ConfigMap that auto-imports into Grafana. Three panels:

```yaml
panels:
  - title:  "P95 Latency by Endpoint"
    type:   timeseries
    query:  fte_request_duration_p95_seconds
    thresholds:
      green:  0s
      yellow: 1s
      red:    3s

  - title:  "Request Rate by Endpoint"
    type:   timeseries
    query:  rate(fte_http_requests_total[5m])

  - title:  "Channel Resolution Rates"
    type:   stat
    source: /metrics/channels API endpoint
```

---

## Business KPI Endpoint

`GET /metrics/channels` returns per-channel ticket health — designed for a support manager dashboard:

```json
{
  "channels": [
    {
      "source_channel": "web_form",
      "total": 1088,
      "resolved": 1052,
      "escalated": 3,
      "open": 33
    },
    {
      "source_channel": "email",
      "total": 237,
      "resolved": 23,
      "escalated": 155,
      "open": 59
    },
    {
      "source_channel": "whatsapp",
      "total": 186,
      "resolved": 142,
      "escalated": 38,
      "open": 6
    }
  ],
  "generated_at": "2026-05-01T06:00:00+00:00"
}
```

---

## Useful Monitoring Commands

```bash
# Check live metrics (Prometheus format)
curl http://localhost:8000/metrics

# Check business KPIs
curl http://localhost:8000/metrics/channels | python -m json.tool

# Watch HPA auto-scaling in real time
kubectl get hpa -n customer-success-fte --watch

# Tail logs from all API pods simultaneously
kubectl logs -n customer-success-fte -l app=fte-api --follow

# Apply monitoring stack
kubectl apply -f k8s/monitoring.yaml

# Port-forward Prometheus UI (if kube-prometheus-stack installed)
kubectl port-forward svc/prometheus-operated 9090 -n monitoring
```

---

> Next → [10-24h-test-results.md](10-24h-test-results.md)
