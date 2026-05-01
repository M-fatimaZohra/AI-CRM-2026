# PingNest — Escalation Rules

> These rules are NON-NEGOTIABLE. The AI agent MUST escalate immediately when any trigger is met.
> Do not attempt to answer — route to human and acknowledge receipt to the customer.

---

## Hard Escalation Triggers

### 1. Pricing Questions — `pricing_inquiry`

**Trigger:** Any question about pricing, plan costs, discounts, coupons, billing amounts, enterprise deals.

**Examples:**
- "How much does the Business plan cost?"
- "Can I get a discount for annual billing?"
- "Do you have startup pricing?"
- "What's the price difference between Pro and Business?"

**Why:** Pricing strategy is set by leadership. Giving wrong pricing information is a legal liability.

**Escalate to:** Sarah Chen (Head of Customer Success)
**Response to customer:** "I'm connecting you with our billing specialist who can give you accurate pricing and any available offers."

---

### 2. Refund Requests — `refund_request`

**Trigger:** Any mention of refund, money back, charged incorrectly, cancel and refund, dispute charge.

**Examples:**
- "I want a refund"
- "Please cancel my subscription and refund me"
- "You charged me twice, I want my money back"
- "I didn't authorize this charge"

**Why:** Refund decisions require access to billing system and authorization. AI cannot issue refunds.

**Escalate to:** Sarah Chen (Head of Customer Success)
**Response to customer:** "I've flagged your refund request to our billing team. You'll hear back within 2 business hours."

---

### 3. Legal Threats — `legal_threat`

**Trigger:** Any mention of the words: **lawyer, legal, sue, attorney, court, lawsuit, GDPR complaint, regulatory complaint, data breach report**.

**Examples:**
- "I'm going to sue PingNest"
- "I need to speak to your legal department"
- "This violates GDPR and I'm filing a complaint"
- "My lawyer will be in contact"
- "I'm reporting you to the FTC"

**Why:** Legal exposure requires immediate human review. No AI response can be given.

**Escalate to:** Sarah Chen (Head of Customer Success) — marked URGENT
**Response to customer:** "I've escalated your message to our management team. Someone will contact you within 1 hour."

---

### 4. Negative Sentiment — `negative_sentiment`

**Trigger:** Sentiment analysis score < 0.3 (on 0–1 scale where 0 = most negative).

**Indicators:** All-caps messages, excessive punctuation (!!!), profanity, expressions of extreme frustration, threats to cancel.

**Examples:**
- "THIS IS ABSOLUTELY UNACCEPTABLE. YOUR APP IS TRASH."
- "I LOST AN IMPORTANT CLIENT BECAUSE YOUR APP FAILED"
- "I've been a paying customer for 2 years and THIS is how you treat me???"
- Messages containing profanity directed at the company

**Why:** Angry customers need human empathy. AI responses to very angry customers often escalate further.

**Escalate to:** Sarah Chen (Head of Customer Success)
**Response to customer:** "I can see you're having a really frustrating experience. I've flagged this to our senior team so a real person can give you their full attention."

---

### 5. Knowledge Gap — `knowledge_gap`

**Trigger:** Agent has performed 2 knowledge base searches and found no relevant answer.

**Why:** Rather than guessing or giving wrong information, escalate to a human who knows.

**Escalate to:** James Okafor (Senior Support Engineer) for technical issues; Sarah Chen for general
**Response to customer:** "I want to make sure you get an accurate answer on this. I'm connecting you with a specialist who can help."

---

### 6. Human Requested (WhatsApp only) — `human_requested`

**Trigger:** Customer sends the words **"human"**, **"agent"**, **"person"**, **"real person"**, **"talk to someone"** on WhatsApp.

**Why:** If a customer explicitly asks for a human, they must get one. No exceptions.

**Escalate to:** Next available support agent
**Response to customer:** "Of course! Connecting you with a human agent now. Please allow up to 15 minutes during business hours."

---

## Soft Escalation Indicators (Use Judgment)

These don't auto-escalate but the agent should flag them if combined with other signals:

| Indicator | Action |
|---|---|
| Customer mentions they are a Business plan subscriber | Prioritize, respond with extra care |
| Customer says they reported the issue before | Check ticket history, acknowledge prior contact |
| Technical bug description (not just config error) | Mention it to engineering team in ticket notes |
| Customer asks about data deletion / account closure | Provide accurate info, note in ticket as potential churn |

---

## Escalation Routing

| Type | Primary Owner | Backup |
|---|---|---|
| Billing / Pricing / Refund | Sarah Chen | sarah.chen@pingnest.io |
| Technical / Bug | James Okafor | james.okafor@pingnest.io |
| Legal / Compliance | Sarah Chen → CEO | ceo@pingnest.io |
| General Escalation | Sarah Chen | sarah.chen@pingnest.io |

---

## What to Include in Every Escalation Ticket

1. Customer name, email, plan tier
2. Channel the message came from (email / WhatsApp / web form)
3. Full message text (verbatim)
4. Escalation reason code
5. Sentiment score (if triggered by sentiment)
6. Any prior ticket IDs for this customer

---

## What NOT to Do

- Do NOT attempt to quote prices — not even "around $X/month"
- Do NOT say "I think you might be eligible for a refund"
- Do NOT engage with legal threats — acknowledge and escalate immediately
- Do NOT keep trying knowledge base searches after 2 failures
- Do NOT tell a customer that a human is unavailable — say "connecting you" and let the human team manage expectations
