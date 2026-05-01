---
title: "Escalation Rules"
sno: 13
category: context
status: complete
---

# 13 — Escalation Rules

These rules are the non-negotiable business logic baked into the agent's system prompt.
When any trigger fires, the agent calls `escalate_to_human` before `send_response` —
no exceptions, no second-guessing.

---

## The 6 Hard Escalation Triggers

```yaml
hard_escalation_triggers:
  1_pricing_inquiry:
    trigger:   Any question about plan costs, discounts, billing, enterprise deals
    reason:    Pricing strategy is set by leadership — wrong pricing info is a legal liability
    escalate_to: Sarah Chen (Head of Customer Success)
    response:  "I'm connecting you with our billing specialist who can give you accurate pricing."

  2_refund_request:
    trigger:   Any mention of refund, money back, cancel and refund, dispute charge
    reason:    Refund decisions require billing system access and human authorization
    escalate_to: Sarah Chen
    response:  "I've flagged your refund request to our billing team. You'll hear back within 2 business hours."

  3_legal_threat:
    trigger:   Words — lawyer, legal, sue, attorney, court, lawsuit, GDPR complaint, data breach
    reason:    Legal exposure requires immediate human review — AI cannot respond to legal threats
    escalate_to: Sarah Chen → CEO (URGENT flag)
    response:  "I've escalated your message to our management team. Someone will contact you within 1 hour."

  4_negative_sentiment:
    trigger:   Sentiment score < 0.3  (0=most negative, 1=most positive)
    indicators: ALL-CAPS, excessive !!! , profanity, "I LOST AN IMPORTANT CLIENT", threats to cancel
    reason:    Angry customers need human empathy — AI responses often make it worse
    escalate_to: Sarah Chen
    response:  "I can see you're having a really frustrating experience. I've flagged this to our senior team."

  5_knowledge_gap:
    trigger:   2 knowledge base searches returned no relevant answer
    reason:    Rather than guessing or giving wrong information, route to someone who knows
    escalate_to: James Okafor (technical), Sarah Chen (general)
    response:  "I want to make sure you get an accurate answer. I'm connecting you with a specialist."

  6_human_requested:
    trigger:   WhatsApp only — customer sends "human", "agent", "person", "real person", "talk to someone"
    reason:    If a customer explicitly asks for a human, they get one — no exceptions
    escalate_to: Next available support agent
    response:  "Of course! Connecting you with a human agent now. Please allow up to 15 minutes."
```

---

## Soft Escalation Indicators

These don't auto-escalate but the agent notes them in the ticket:

```yaml
soft_indicators:
  business_plan_subscriber: Prioritize response; acknowledge their tier
  prior_reported_issue:     Check ticket history; acknowledge prior contact
  technical_bug_description: Note for engineering team in ticket metadata
  data_deletion_request:    Provide accurate info; flag as potential churn risk
```

---

## Escalation Routing

| Type | Primary Owner | Backup |
|---|---|---|
| Billing / Pricing / Refund | Sarah Chen | sarah.chen@pingnest.io |
| Technical / Bug | James Okafor | james.okafor@pingnest.io |
| Legal / Compliance | Sarah Chen → CEO | ceo@pingnest.io |
| General | Sarah Chen | sarah.chen@pingnest.io |

---

## What Goes in Every Escalation Ticket

```yaml
escalation_payload:
  required_fields:
    - customer name, email, plan tier
    - channel  (email / whatsapp / web_form)
    - full message text (verbatim)
    - escalation reason code
    - sentiment score (if triggered by sentiment)
    - prior ticket IDs for this customer

  kafka_topic:  fte.escalations
  db_status:    tickets.status = "escalated"
```

---

## What the Agent Must NEVER Do

```yaml
never_do:
  - Quote prices — not even "around $X/month"
  - Say "I think you might be eligible for a refund"
  - Engage with legal threats — acknowledge and escalate immediately
  - Search knowledge base more than twice on the same ticket
  - Tell a customer a human is unavailable — say "connecting you"
  - Respond directly instead of calling send_response tool
```

---

## Live Test Evidence

During the 24-hour test, all 6 triggers fired correctly:

```yaml
escalation_results:
  total_escalated:      196 / 1512 tickets  (13.0%)
  spec_target:          < 25%
  result:               PASS

  breakdown_by_trigger:
    pricing_inquiry:    high share of email escalations (synthetic tickets contain pricing keywords)
    refund_request:     confirmed via resolution_notes in DB
    negative_sentiment: sentiment < 0.3 fast-path in tools.py reduced unnecessary LLM calls
    knowledge_gap:      fired when product-docs.md had no matching content

  accuracy:             ~100%  — no known false negatives during live test
```

---

> Next → [14-brand-voice.md](14-brand-voice.md)
