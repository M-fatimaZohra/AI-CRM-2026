# PingNest — Product Documentation & FAQ

> This is the knowledge base the Customer Success AI Agent searches to answer support tickets.
> Organized by feature area. Each section contains common questions + accurate answers.

---

## 1. Getting Started

### How do I connect Gmail to PingNest?
1. Go to **Settings → Integrations → Gmail**
2. Click **Connect Gmail**
3. Sign in with your Google account and grant the requested permissions
4. PingNest will import your last 7 days of emails automatically
5. New emails appear in your PingNest inbox within 30 seconds

**Required permissions:** Read emails, Send emails on your behalf (for replies), Manage labels

### How do I connect WhatsApp to PingNest?
WhatsApp requires a Twilio-verified number:
1. Go to **Settings → Integrations → WhatsApp**
2. Enter your WhatsApp Business number
3. Follow the verification steps (Twilio sends a code to your WhatsApp)
4. Once verified, messages flow into PingNest within 10 seconds

**Note:** Personal WhatsApp numbers are supported on Pro and Business plans only.

### How do I add the web form widget to my website?
1. Go to **Settings → Web Form → Get Embed Code**
2. Copy the `<script>` snippet
3. Paste before the `</body>` tag on your website
4. Form submissions appear instantly in PingNest under the "Web Form" filter

---

## 2. Unified Inbox

### Why are some messages showing twice?
This is the de-duplication engine learning your patterns. It happens when:
- The same message arrives on two channels within 60 seconds (e.g. email forward + WhatsApp)
- PingNest is still building your sender fingerprint (first 48 hours)

**Fix:** Click the duplicate message → **Mark as Duplicate** → PingNest learns and merges future ones.

### Why is a message showing as "Low Priority" when it feels urgent?
The AI categorizes based on keywords, sender history, and time patterns. You can:
- Manually change priority: click the flag icon → select Urgent/Important/Low
- Train the AI: after changing, click **"Remember this preference"**
- Set a sender rule: **Settings → Priority Rules → Add Sender Rule**

### How quickly do new messages appear in PingNest?
| Channel | Typical Delay |
|---|---|
| Gmail | 10–30 seconds |
| WhatsApp | 5–10 seconds |
| Slack | 15–45 seconds |
| Web Form | Instant |

If messages are delayed beyond 5 minutes, check **Settings → Integrations** for a red warning icon.

### Can I reply to messages directly from PingNest?
Yes — on Pro and Business plans. Click any message → **Reply** → choose which channel to reply on.
Free plan: read-only inbox (replies must be done in the original app).

---

## 3. Smart Categorization

### How does PingNest decide what is "Urgent"?
The AI looks for:
- Keywords: deadline, ASAP, urgent, today, emergency, broken, not working
- Sender VIP status (set in Settings → VIP Senders)
- Time sensitivity: meeting reminders, calendar events
- Historical patterns: senders you always respond to within 1 hour

### Can I customize the categories?
**Pro and Business plans:** Yes.
- Go to **Settings → Categories → Custom Rules**
- Create rules like: "If sender domain = @myclient.com → mark Urgent"
- Add keyword triggers, sender rules, and time-based rules

**Free plan:** AI categorization only, no customization.

### The AI keeps miscategorizing a sender. How do I fix it permanently?
1. Open any message from that sender
2. Change the priority
3. Click **"Always categorize [sender] as [priority]"**
4. PingNest adds a permanent rule — takes effect immediately

---

## 4. Cross-Channel Identity

### PingNest shows two profiles for the same person. How do I merge them?
1. Go to **Contacts** (left sidebar)
2. Search for the person
3. Select both profiles → **Merge Contacts**
4. Choose which profile is primary
5. All message history merges into one timeline

### How does PingNest know it's the same person across email and WhatsApp?
PingNest matches by:
1. **Exact match:** same email address in WhatsApp profile
2. **Name match + behavior:** same display name + similar message timing patterns
3. **Manual link:** you merged them via Contacts

Auto-matching accuracy is ~95% after 2 weeks of usage.

### Can I see all messages from one person across all channels?
Yes — click the contact name in any message → **Contact Timeline** view shows every message across all channels in chronological order.

---

## 5. Notifications & Alerts

### I'm getting too many notifications. How do I reduce them?
Options:
1. **Focus Hours:** Settings → Notifications → Set quiet hours (e.g. 10pm–8am)
2. **Priority Filter:** Only notify for Urgent messages
3. **Channel Mute:** Mute specific channels during certain hours
4. **Summary Mode:** Get one digest every hour instead of per-message alerts

### My phone stopped getting PingNest notifications.
Common causes:
1. **iOS/Android background refresh disabled** — Enable in phone Settings → PingNest → Background App Refresh
2. **Do Not Disturb is on** — PingNest respects system DND
3. **Push token expired** — Log out of the PingNest app and log back in
4. **Integration disconnected** — Check Settings → Integrations for red icons

### Can I get SMS alerts for urgent messages?
Business plan only. Go to **Settings → Notifications → SMS Fallback** → enter your number.

---

## 6. Team Inbox (Business Plan)

### How do I invite team members?
1. Go to **Settings → Team → Invite Members**
2. Enter their email address
3. Select role: Admin, Member, or Viewer
4. They receive an invite email with a link to join your workspace

### How do I assign a message to a teammate?
Open the message → click **Assign** (top right) → select teammate → optionally add a note.
The teammate gets a notification. The message appears in their **Assigned to Me** filter.

### Can multiple people reply to the same thread?
Only one person can send a reply. If a message is assigned to someone, only they can reply.
To take over: click **Reassign to Me** → you can now reply.

### What happens to messages when a team member leaves?
Their assigned messages automatically go to the workspace Admin's inbox.
You can bulk reassign: **Settings → Team → [Member Name] → Reassign All Messages**

---

## 7. Billing & Plans

### How do I upgrade from Free to Pro?
Go to **Settings → Billing → Upgrade Plan** → enter payment details → upgrade takes effect immediately.

### Can I downgrade my plan?
Yes. Downgrade takes effect at the end of your current billing period. You won't lose data, but features will be restricted.

### Do you offer refunds?

> **AGENT NOTE: ANY refund question MUST be escalated to Sarah Chen. Do NOT attempt to answer.**

Our billing team handles refund requests on a case-by-case basis. Contact support@pingnest.io.

### What payment methods do you accept?
Visa, Mastercard, American Express, PayPal. Invoicing available on Business plan (annual only).

### Is there a free trial for Pro?
Yes — 14-day free trial, no credit card required. Start at app.pingnest.io/trial.

---

## 8. Technical / Integrations

### WhatsApp messages stopped syncing. What do I check?
1. **Check integration status:** Settings → Integrations → WhatsApp → should show green "Connected"
2. **Re-authorize:** Click Reconnect → follow the phone verification steps
3. **Twilio service status:** Check status.twilio.com for outages
4. **Rate limits:** Free Twilio accounts have message limits — check your Twilio dashboard

### Gmail stopped syncing. What do I check?
1. Check Settings → Integrations → Gmail → look for "Authorization expired"
2. If expired: click **Reconnect Gmail** → sign in again → grant permissions
3. Google OAuth tokens expire after 7 days of inactivity — this is normal, just reconnect
4. Check if you changed your Google password recently — that invalidates the token

### Does PingNest work with Google Workspace (G Suite) accounts?
Yes — works the same as personal Gmail. The Google Workspace admin may need to allow third-party OAuth apps. Settings → Google Admin Console → Security → API Controls → Trusted Apps.

### PingNest is slow / loading spinner won't stop.
1. Hard refresh: Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)
2. Clear browser cache and cookies for app.pingnest.io
3. Try a different browser (Chrome recommended)
4. Check our status page: status.pingnest.io
5. If on a corporate network, check if app.pingnest.io is blocked

### I accidentally deleted a message. Can I recover it?
Messages go to Trash (30-day retention). Go to **Archive → Trash** → find the message → **Restore**.
After 30 days, messages are permanently deleted and cannot be recovered.

---

## 9. Privacy & Security

### Where is my data stored?
PingNest stores data in AWS US-East-1 (primary) and EU-West-1 (EU customers). Data is encrypted at rest (AES-256) and in transit (TLS 1.3).

### Can PingNest read my private messages?
PingNest processes message content to categorize and de-duplicate. We do not sell or share message content. Full privacy policy at pingnest.io/privacy.

### How do I delete my account and all data?
Settings → Account → Delete Account → confirm with password.
All data is purged within 30 days per our data retention policy.

---

## 10. Known Issues (Updated 2026-04-17)

| Issue | Status | Workaround |
|---|---|---|
| Slack DMs not syncing for Enterprise Grid | In progress (ETA Q2 2026) | Use Slack channel notifications instead |
| WhatsApp voice messages not transcribed | Roadmap (Q3 2026) | Manual transcription needed |
| Gmail labels not syncing on first connect | Bug fix deployed, monitoring | Disconnect and reconnect Gmail |
| Duplicate detection misses messages > 2 hours apart | By design — threshold is 60min | Use manual merge in Contacts |
