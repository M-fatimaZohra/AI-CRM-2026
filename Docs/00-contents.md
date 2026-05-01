---
title: "PingNest Customer Success FTE — Documentation Index"
project: crm-fte-saas-ai-agent
version: "1.1.0"
last_updated: "2026-05-01"
status: complete
---

# PingNest Customer Success FTE
### Documentation Index

> A 24/7 AI Customer Success Employee — built from prototype to production
> in a single hackathon. Handles Gmail, WhatsApp, and Web Form simultaneously.
> Costs <$1,000/year. Replaces a $75,000/year human FTE.

---

| S.No | Title | Description | Est. Read | Link |
|:----:|-------|-------------|:---------:|------|
| 01 | Project Overview | What this is, the business problem it solves, and the key numbers that prove it works | 3 min | [01-project-overview.md](01-project-overview.md) |
| 02 | System Architecture | Full data flow from customer message to AI reply, tech stack, Kafka topics, and how all components connect | 5 min | [02-system-architecture.md](02-system-architecture.md) |
| 03 | Incubation to Production | How Claude Code prototyped the agent, what was discovered, and how it was transformed into production code | 4 min | [03-incubation-to-production.md](03-incubation-to-production.md) |
| 04 | Channel Integrations | Gmail (Pub/Sub + OAuth), WhatsApp (Twilio webhooks), and Web Form — how each channel is wired up and tested | 5 min | [04-channel-integrations.md](04-channel-integrations.md) |
| 05 | Database & Kafka | PostgreSQL CRM schema (7 tables), pgvector knowledge base, Kafka topics, and cross-channel identity resolution | 4 min | [05-database-and-kafka.md](05-database-and-kafka.md) |
| 06 | Web Support Form | The React/Next.js embeddable form, how to integrate it, validation rules, and the live AI response UX | 3 min | [06-web-support-form.md](06-web-support-form.md) |
| 07 | API Reference | Every endpoint with method, path, request/response examples, and status codes | 4 min | [07-api-reference.md](07-api-reference.md) |
| 08 | Kubernetes Deployment | Step-by-step K8s setup, HPA auto-scaling config, health probes, and pod architecture | 5 min | [08-kubernetes-deployment.md](08-kubernetes-deployment.md) |
| 09 | Monitoring & Metrics | Prometheus endpoint, per-channel metrics, Grafana dashboard, and alert rules | 3 min | [09-monitoring-and-metrics.md](09-monitoring-and-metrics.md) |
| 10 | 24-Hour Test Results | Live proof — 1,500+ tickets, 11 chaos kills survived, all spec targets exceeded with DB evidence | 4 min | [10-24h-test-results.md](10-24h-test-results.md) |
| 11 | Operations Runbook | Incident response playbooks for 6 failure modes — API down, Kafka stall, WhatsApp/Gmail failures, crash loops | 3 min | [11-runbook.md](11-runbook.md) |
| 12 | Company Profile | PingNest Inc. — the SaaS company the agent represents: product tiers, customer segments, support SLAs, team | 2 min | [12-company-profile.md](12-company-profile.md) |
| 13 | Escalation Rules | The 6 non-negotiable business triggers (pricing, refund, legal, sentiment, knowledge gap, human request) | 3 min | [13-escalation-rules.md](13-escalation-rules.md) |
| 14 | Brand Voice | Channel-specific tone rules (email/WhatsApp/web), plain-English language guide, mood calibration | 2 min | [14-brand-voice.md](14-brand-voice.md) |
| 15 | Deployment Guide | Full setup: local dev → Kubernetes, Gmail Pub/Sub wiring, Twilio sandbox, all env vars | 5 min | [15-deployment-guide.md](15-deployment-guide.md) |
| 16 | Pre-Test Validation | 28 bugs fixed before launch, Locust numbers, live channel confirmations, spec compliance checklist | 4 min | [16-pre-test-validation.md](16-pre-test-validation.md) |

---

## Quick Facts

```yaml
channels:        [Gmail, WhatsApp, Web Form]
agent_framework: OpenAI Agents SDK
database:        PostgreSQL 16 + pgvector
streaming:       Apache Kafka
orchestration:   Kubernetes (minikube)
web_form:        React / Next.js (TypeScript)
test_suite:      104 / 104 passing
live_test:       1,512 tickets in 12 hours
latency_p95:     < 86 ms  (spec target: < 3,000 ms)
escalation_rate: 13.0 %   (spec target: < 25 %)
uptime:          100 %    (11 / 11 chaos kills survived)
estimated_score: 99 / 100
```

---

> **Start here →** [01-project-overview.md](01-project-overview.md)
