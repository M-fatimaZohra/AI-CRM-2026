---
title: "Web Support Form"
sno: 06
category: frontend
status: complete
---

# 06 — Web Support Form

## What It Is

A standalone, embeddable React/Next.js component that lets customers submit
support tickets directly from any webpage. It submits to the FastAPI backend,
polls for the AI response, and displays it inline — no page reload needed.

```yaml
file:       src/web-form/pingnest-support/components/SupportForm.tsx
language:   TypeScript
lines:      470
framework:  Next.js 14  (App Router)
style:      Tailwind CSS
```

---

## Form Fields

```yaml
fields:
  name:
    type:     text
    required: true
    min_length: 2 characters

  email:
    type:     email
    required: true
    validation: regex + Pydantic EmailStr on server

  phone:
    type:     text (optional)
    purpose:  enables cross-channel identity linking with WhatsApp

  subject:
    type:     text
    required: true
    min_length: 5 characters

  category:
    type:     select
    options:  [General Question, Technical Support, Billing Inquiry, Bug Report, Feedback]
    default:  general

  priority:
    type:     select
    options:  [Low — Not urgent, Medium — Need help soon, High — Urgent issue]
    default:  medium

  message:
    type:     textarea
    required: true
    min_length: 10 characters
    counter:  shows X/1000 characters live
```

---

## User Journey

```
1. Customer opens support page
   → Form renders with all fields

2. Customer fills in details and clicks "Submit Support Request"
   → Client-side validation runs first (name length, email format, etc.)
   → If invalid: red error banner shown, no request sent
   → Button shows "Submitting..." spinner

3. POST /api/support/submit  (Next.js proxy)
   → Forwards to POST http://localhost:8000/support/submit
   → FastAPI validates with Pydantic, creates DB ticket
   → Returns {ticket_id, status: "processing"} in ~17ms

4. React begins polling every 3 seconds:
   GET /api/support/ticket/{ticket_id}

5. OpenAI agent processes in background (~8-15s)
   → creates_ticket → get_customer_history → search_knowledge_base → send_response
   → ticket status updated to "resolved" or "escalated"
   → response_text stored in DB

6. Next poll returns resolved status + response text
   → Polling stops
   → Green "AI Response" box appears inline with agent's answer
   → Ticket ID shown for reference
```

---

## Embedding in Any Website

### Option A — Use as Next.js component

```tsx
import SupportForm from '@/components/SupportForm'

export default function SupportPage() {
  return (
    <main>
      <SupportForm />
    </main>
  )
}
```

### Option B — Point to your own API endpoint

```tsx
<SupportForm apiEndpoint="https://your-domain.com/api/support/submit" />
```

### Option C — Run the standalone dev server

```bash
cd src/web-form/pingnest-support
npm install
npm run dev
# Opens at http://localhost:3000
```

---

## Next.js Proxy Routes

The form talks to Next.js routes, not directly to FastAPI.
This avoids CORS issues and keeps the API URL out of the browser.

```
src/web-form/pingnest-support/
  app/
    api/
      support/
        submit/
          route.ts          POST → http://localhost:8000/support/submit
        ticket/
          [id]/
            route.ts        GET  → http://localhost:8000/support/ticket/{id}
  .env.local
    FASTAPI_URL=http://localhost:8000
```

---

## Form States

```yaml
states:
  idle:       initial state — form visible and editable
  submitting: button disabled + spinner shown — POST in flight
  polling:    "Your request is being processed by our AI..." message shown
  resolved:   green box with AI response + ticket ID + "Submit Another" button
  escalated:  blue box — "A human agent will follow up shortly"
  error:      red banner with error message — form re-enabled for retry
```

---

## Validation (Client + Server)

```yaml
client_side:  (TypeScript in SupportForm.tsx)
  - name.trim().length >= 2
  - email matches /^[^\s@]+@[^\s@]+\.[^\s@]+$/
  - subject.trim().length >= 5
  - message.trim().length >= 10

server_side:  (Pydantic in web_form_handler.py)
  - EmailStr validator on email field
  - category must be in ['general','technical','billing','feedback','bug_report']
  - message min 10 chars
  - invalid → HTTP 422 Unprocessable Entity (tested in load_test.py)
```

---

> Next → [07-api-reference.md](07-api-reference.md)
