---
title: "Company Profile — PingNest Inc."
sno: 12
category: context
status: complete
---

# 12 — Company Profile — PingNest Inc.

The Digital FTE was built for PingNest. This document describes the business
the AI agent represents, the customers it serves, and the support SLAs it upholds.

---

## One-Line Pitch

> "PingNest is a unified notification platform that centralizes communication across
> multiple channels into a single intelligent inbox, ensuring users never miss critical messages."

---

## Company at a Glance

```yaml
company:
  name:       PingNest Inc.
  founded:    2022
  stage:      Series A  ($4.2M raised)
  team_size:  28 employees
  hq:         Remote-first  (registered Delaware, USA)
  market:     SMBs and freelancers overwhelmed by multi-channel communication
  model:      SaaS monthly subscription
```

---

## Product Tiers

| Plan | Price | Features |
|---|---|---|
| Free | $0/mo | 2 channels, 500 messages/month, basic categorization |
| Pro | $12/mo | 5 channels, unlimited messages, smart categorization, de-duplication |
| Business | $39/mo | Unlimited channels, team inbox, API access, priority support, SLA 99.9% |

---

## Core Features

```yaml
features:
  unified_inbox:
    desc:  All messages (Email, WhatsApp, Slack, web) in one feed
    value: No more juggling 5 apps

  smart_categorization:
    desc:  AI sorts into Urgent / Important / Low Priority
    value: Users focus on what matters

  deduplication:
    desc:  Same message on multiple platforms merged into one thread
    value: No duplicate notifications

  cross_channel_identity:
    desc:  Same person on email + WhatsApp = one profile
    value: Agents see full history regardless of channel

  team_inbox:
    tier:  Business plan only
    desc:  Shared inbox, assignment, internal notes
```

---

## Supported Integrations

```yaml
integrations:
  gmail:       live
  whatsapp:    live  (via Twilio)
  slack:       beta
  discord:     roadmap Q3 2026
  teams:       roadmap Q4 2026
  web_widget:  live
```

---

## Customer Segments

```yaml
segments:
  freelancers:        Miss client messages; overwhelmed by 3+ apps
  small_agencies:     Teams of 2–10; no budget for enterprise tools
  ecommerce_sellers:  Customer messages on WhatsApp + email + Instagram
  remote_startups:    Slack + email + WhatsApp chaos
```

---

## Support Team

| Role | Name | Handles |
|---|---|---|
| Head of Customer Success | Sarah Chen | Escalations, refunds, legal |
| Senior Support Engineer | James Okafor | Technical bugs, integrations |
| Support Agent (Digital FTE) | AI Agent | Tier-1: general queries, how-to, troubleshooting |

The Digital FTE handles all Tier-1 tickets autonomously. Only the 6 hard escalation triggers
(see `Docs/13`) route to Sarah or James.

---

## Support SLAs

```yaml
sla_commitments:
  free:
    first_response: 48 hours
    resolution:     best effort

  pro:
    first_response: 8 business hours
    resolution:     24 hours

  business:
    first_response: 2 hours
    resolution:     8 hours
    uptime_sla:     99.9%
```

---

## Company Values (Relevant to Agent Tone)

```yaml
values:
  clarity_over_jargon:   Explain simply. No tech speak unless user is technical.
  honest_about_limits:   If something is a bug or missing feature, say so.
  respect_users_time:    Short answers on WhatsApp. Thorough on email.
  escalate_early:        If in doubt, escalate — better than a wrong answer.
```

---

> Next → [13-escalation-rules.md](13-escalation-rules.md)
