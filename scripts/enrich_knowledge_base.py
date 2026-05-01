"""
KB Enrichment — targeted Q&A pairs for the 24-hour load test.
Covers every question type in load_test.py that was causing knowledge_gap escalations.

Run:
    uv run python scripts/enrich_knowledge_base.py
"""

import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env", override=True)

import asyncpg
from openai import AsyncOpenAI

DB_DSN = (
    f"postgresql://{os.getenv('POSTGRES_USER','postgres')}"
    f":{os.getenv('POSTGRES_PASSWORD','fte_dev_pass')}"
    f"@{os.getenv('POSTGRES_HOST','localhost')}"
    f":{os.getenv('POSTGRES_PORT','5432')}"
    f"/{os.getenv('POSTGRES_DB','fte_db')}"
)
EMBED_MODEL = "text-embedding-3-small"

# ─── Targeted Q&A pairs covering all load-test question types ─────────────────

ENTRIES = [
    # ── Authentication / Login (401 errors) ──────────────────────────────────
    {
        "title": "401 Error When Accessing Dashboard",
        "category": "troubleshooting_auth",
        "content": (
            "If you see a 401 Unauthorized error when trying to access your PingNest dashboard, "
            "follow these steps:\n"
            "1. **Clear your browser cookies and cache** for pingNest.io, then log in again.\n"
            "2. **Check your session** — sessions expire after 7 days of inactivity. Log out and log back in.\n"
            "3. **Verify your email is confirmed** — check your inbox for the confirmation email if you recently signed up.\n"
            "4. **Try a private/incognito window** to rule out browser extension conflicts.\n"
            "5. **Check your plan status** — if your subscription lapsed, dashboard access is restricted. "
            "Go to Settings → Billing to renew.\n"
            "If the issue persists after these steps, please provide your account email so we can investigate."
        ),
    },
    {
        "title": "Cannot Log In — Password or Session Issues",
        "category": "troubleshooting_auth",
        "content": (
            "Login problems at PingNest are usually caused by one of these:\n"
            "- **Wrong password:** Use the 'Forgot Password' link on the login page. "
            "A reset email arrives within 2 minutes.\n"
            "- **Email not confirmed:** Check spam/junk for the confirmation email from noreply@pingnest.io.\n"
            "- **Account locked:** After 10 failed attempts, accounts lock for 30 minutes automatically.\n"
            "- **SSO issues:** If your company uses SSO (Google/Microsoft), contact your IT admin — "
            "PingNest cannot override SSO settings.\n"
            "- **2FA problems:** If you lost access to your authenticator app, use the backup codes "
            "sent when you set up 2FA, or contact support with your account email."
        ),
    },
    {
        "title": "API Authentication Error — 401 on API Requests",
        "category": "troubleshooting_auth",
        "content": (
            "If your API requests return 401 Unauthorized:\n"
            "1. **Verify your API key** — go to Settings → API Keys and confirm the key is active (green dot).\n"
            "2. **Check the Authorization header format** — must be exactly: "
            "`Authorization: Bearer YOUR_API_KEY` (note the space after 'Bearer').\n"
            "3. **Regenerate the key** if you suspect it was compromised: "
            "Settings → API Keys → Revoke → Create New Key.\n"
            "4. **Check key scopes** — some keys are read-only. If you need write access, "
            "create a key with 'Full Access' scope.\n"
            "5. **v2 API:** The new v2 endpoint requires an updated key format. "
            "Keys created before March 2026 need to be regenerated for v2 compatibility.\n"
            "Your API key is shown only once at creation — if lost, you must revoke and recreate it."
        ),
    },

    # ── Webhooks ──────────────────────────────────────────────────────────────
    {
        "title": "Webhooks Stopped Firing — Troubleshooting Guide",
        "category": "troubleshooting_webhooks",
        "content": (
            "If your PingNest webhooks stopped delivering events:\n"
            "1. **Check the webhook status** in Settings → Webhooks → your endpoint. "
            "A red indicator means repeated delivery failures.\n"
            "2. **Verify your endpoint is reachable** — PingNest requires HTTPS with a valid SSL cert. "
            "Test with: `curl -X POST https://yoursite.com/webhook -d '{}'`\n"
            "3. **Check your server logs** for 4xx/5xx responses — PingNest retries 3 times, "
            "then marks the webhook as failing.\n"
            "4. **Response time:** Your endpoint must respond within 5 seconds. "
            "Long-running jobs should acknowledge immediately and process in background.\n"
            "5. **After an update/deployment:** Webhooks sometimes need re-registration. "
            "Disable → re-enable in Settings → Webhooks.\n"
            "6. **Check the delivery log** in Settings → Webhooks → View Logs for exact error codes.\n"
            "PingNest pauses webhooks after 50 consecutive failures to protect your server."
        ),
    },
    {
        "title": "How to Set Up and Configure Webhooks",
        "category": "troubleshooting_webhooks",
        "content": (
            "To configure webhooks in PingNest:\n"
            "1. Go to **Settings → Webhooks → Add Endpoint**\n"
            "2. Enter your HTTPS endpoint URL\n"
            "3. Select the events to subscribe to (new message, ticket created, escalation, etc.)\n"
            "4. Save and copy the **Signing Secret** — use this to verify payloads "
            "(check the `X-PingNest-Signature` header in each delivery)\n\n"
            "**Available webhook events:**\n"
            "- `message.received` — new inbound message on any channel\n"
            "- `ticket.created` — new support ticket opened\n"
            "- `ticket.resolved` — ticket marked resolved\n"
            "- `ticket.escalated` — ticket escalated to human\n"
            "- `channel.disconnected` — integration disconnected\n\n"
            "Webhook throughput: Pro plan = 1,000 events/day; Business plan = unlimited."
        ),
    },

    # ── API Rate Limits ───────────────────────────────────────────────────────
    {
        "title": "API Rate Limit Errors — Causes and Solutions",
        "category": "troubleshooting_api",
        "content": (
            "If you're receiving 429 Too Many Requests errors from the PingNest API:\n\n"
            "**Rate limits by plan:**\n"
            "| Plan | Requests/minute | Requests/day |\n"
            "|---|---|---|\n"
            "| Free | 60 | 1,000 |\n"
            "| Pro | 300 | 50,000 |\n"
            "| Business | 1,000 | Unlimited |\n\n"
            "**Why you might still hit limits on your plan:**\n"
            "- Multiple API keys sharing the same account quota\n"
            "- A runaway script making repeated calls in a loop\n"
            "- Burst requests without exponential backoff\n\n"
            "**Fix:** Implement exponential backoff — wait 1s, 2s, 4s, 8s between retries. "
            "Check your current usage at Settings → API → Usage Dashboard.\n"
            "If you consistently need higher limits, contact support to discuss a custom plan."
        ),
    },
    {
        "title": "SDK Authentication Error on v2 Endpoint",
        "category": "troubleshooting_api",
        "content": (
            "If the PingNest SDK throws authentication errors on the v2 endpoint:\n"
            "1. **Upgrade your SDK** — v2 requires SDK version 2.0.0 or later. "
            "Run `npm install @pingnest/sdk@latest` or `pip install pingnest-sdk --upgrade`\n"
            "2. **Regenerate your API key** — v2 uses a new key format. "
            "Keys created before March 2026 are not compatible with the v2 endpoint. "
            "Go to Settings → API Keys → Create New Key (select 'v2 compatible').\n"
            "3. **Update the base URL** in your SDK config: "
            "`baseUrl: 'https://api.pingnest.io/v2'` (not v1)\n"
            "4. **Check environment variables** — ensure your `.env` has the new key, "
            "not the old one cached from a previous session.\n"
            "The v2 API is fully backward compatible in functionality — only the auth format changed."
        ),
    },
    {
        "title": "API Key Not Working — Checklist",
        "category": "troubleshooting_api",
        "content": (
            "If your PingNest API key is not working:\n"
            "1. **Confirm the key exists and is active** — Settings → API Keys. "
            "Revoked or expired keys show as greyed out.\n"
            "2. **Copy the key exactly** — no spaces before or after, no line breaks.\n"
            "3. **Header format:** `Authorization: Bearer sk_live_XXXX` — the `Bearer ` prefix is required.\n"
            "4. **Environment mismatch:** Test keys (`sk_test_`) only work against the sandbox. "
            "Production (`sk_live_`) keys work against `api.pingnest.io`.\n"
            "5. **IP allowlist:** If your account has IP restrictions enabled, "
            "your current IP may be blocked. Check Settings → Security → IP Allowlist.\n"
            "If none of the above resolves it, share the error response body and we can diagnose further."
        ),
    },

    # ── Notifications ─────────────────────────────────────────────────────────
    {
        "title": "Notifications Delayed — Troubleshooting",
        "category": "troubleshooting_notifications",
        "content": (
            "If PingNest notifications are delayed by 15+ minutes:\n"
            "1. **Check notification settings** — go to Settings → Notifications → "
            "ensure 'Real-time delivery' is enabled (not 'Digest mode').\n"
            "2. **Browser notifications:** Must be allowed. Check your browser's site permissions "
            "for pingNest.io — if blocked, notifications queue until you open the app.\n"
            "3. **Mobile app:** Ensure background refresh is enabled in your phone's settings "
            "for the PingNest app.\n"
            "4. **Email digest:** If you enabled 'Email digest', you'll receive a summary every 15 min "
            "instead of real-time. Switch to 'Instant' in Settings → Notifications → Email.\n"
            "5. **Integration sync delay:** Gmail and Slack integrations can have up to 30s delay — "
            "this is normal. If consistently 15+ minutes, check Settings → Integrations for warnings.\n"
            "Current known issue: Slack notifications may have a 10-minute delay — fix deploying this week."
        ),
    },
    {
        "title": "Push Notifications Not Working on Mobile",
        "category": "troubleshooting_notifications",
        "content": (
            "To fix missing push notifications on the PingNest mobile app:\n"
            "1. **iOS:** Settings → PingNest → Notifications → Allow Notifications → Alerts ✓, Sounds ✓\n"
            "2. **Android:** Settings → Apps → PingNest → Notifications → Show Notifications ✓\n"
            "3. **In-app setting:** PingNest app → Profile → Notification Preferences → "
            "ensure Push Notifications is ON\n"
            "4. **Low battery mode** disables background notifications on many phones — "
            "disable it or add PingNest as an exception.\n"
            "5. **Re-register device:** Log out → log back in. This re-registers the push token.\n"
            "6. **VPN/firewall:** Some corporate VPNs block Firebase (Android) or APNs (iOS) push services."
        ),
    },

    # ── Password Reset ────────────────────────────────────────────────────────
    {
        "title": "Password Reset Email Not Arriving",
        "category": "troubleshooting_account",
        "content": (
            "If you requested a password reset and the email hasn't arrived:\n"
            "1. **Check spam/junk folder** — reset emails come from `noreply@pingnest.io`\n"
            "2. **Wait 2-3 minutes** — reset emails are sent immediately but delivery can take up to 3 min\n"
            "3. **Check the correct inbox** — use the exact email address on your PingNest account\n"
            "4. **Corporate email filters:** Some companies block external password reset emails. "
            "Ask your IT admin to allowlist `@pingnest.io`\n"
            "5. **Request again:** The reset link expires after 15 minutes. "
            "If you waited longer, request a new one.\n"
            "6. **Email not recognized:** If PingNest says 'Email not found', "
            "you may have registered with a different address "
            "(try your work email, personal email, or Google/Microsoft SSO).\n"
            "If none of the above works, contact support with your account name and we can manually reset."
        ),
    },

    # ── Team Management ───────────────────────────────────────────────────────
    {
        "title": "How to Add Team Members to Your Workspace",
        "category": "features_team",
        "content": (
            "To add team members to PingNest (Business plan feature):\n"
            "1. Go to **Settings → Team → Invite Members**\n"
            "2. Enter the email address(es) — up to 50 at once\n"
            "3. Select a role: **Admin** (full access), **Agent** (handle tickets), "
            "**Viewer** (read-only)\n"
            "4. Click **Send Invitations** — invitees receive an email to join your workspace\n\n"
            "**Seat limits:**\n"
            "| Plan | Seats Included | Extra Seats |\n"
            "|---|---|---|\n"
            "| Free | 1 (owner only) | Not available |\n"
            "| Pro | 3 | $15/month each |\n"
            "| Business | 10 | $12/month each |\n\n"
            "**If 'Invite Members' is not visible:** You may be on the Free plan, "
            "or you don't have Admin role. "
            "Contact your workspace owner to send the invitation."
        ),
    },
    {
        "title": "Team Member Access Issues — Cannot See Invite Option",
        "category": "features_team",
        "content": (
            "If you cannot find the option to invite team members:\n"
            "1. **Plan check:** Team features require a Pro or Business plan. "
            "Go to Settings → Billing to see your current plan.\n"
            "2. **Role check:** Only Admins can invite members. "
            "Ask your workspace Admin to either send the invite or upgrade your role.\n"
            "3. **Correct location:** The invite option is at Settings → Team → Invite Members "
            "(not in the main navigation).\n"
            "4. **Seat limit reached:** If your plan's seat limit is full, you need to either "
            "remove an inactive member or purchase additional seats.\n"
            "5. **Free plan users:** Upgrade to Pro at Settings → Billing → Upgrade "
            "to enable team features."
        ),
    },

    # ── Slack Integration ─────────────────────────────────────────────────────
    {
        "title": "Slack Integration — Setup and Status",
        "category": "features_integrations",
        "content": (
            "**PingNest + Slack integration is available on Pro and Business plans.**\n\n"
            "To set up:\n"
            "1. Go to **Settings → Integrations → Slack**\n"
            "2. Click **Connect to Slack** — you'll be redirected to authorize PingNest\n"
            "3. Select which Slack workspace and channel to connect\n"
            "4. Choose what to sync: new messages, escalations, or all activity\n\n"
            "**What Slack integration does:**\n"
            "- Receive PingNest notifications in a Slack channel\n"
            "- Reply to PingNest messages directly from Slack\n"
            "- Get escalation alerts with full ticket context\n\n"
            "**Known issue (as of April 2026):** Slack notification delivery may lag up to 10 minutes "
            "due to a Slack API rate limit change. A fix is being tested and will deploy this week.\n\n"
            "If Slack integration is not visible in Settings, your plan does not include it. "
            "Upgrade at Settings → Billing."
        ),
    },

    # ── Deleted Messages / Data Recovery ─────────────────────────────────────
    {
        "title": "Deleted Messages — Recovery and Trash Folder",
        "category": "features_inbox",
        "content": (
            "PingNest has a 30-day trash/recycle bin for deleted messages:\n"
            "1. Go to **Inbox → Trash** (left sidebar, near the bottom)\n"
            "2. Find the message you need\n"
            "3. Click **Restore** to move it back to your inbox\n\n"
            "**Recovery limits:**\n"
            "- Messages in trash are permanently deleted after 30 days\n"
            "- Free plan: 7-day trash retention\n"
            "- Pro/Business: 30-day trash retention\n\n"
            "**If a message is not in Trash:**\n"
            "- It may have been deleted from the original channel (Gmail, WhatsApp) — "
            "PingNest mirrors the channel, so if deleted at source, it cannot be recovered here.\n"
            "- Check the 'Archived' folder — some messages are auto-archived instead of deleted.\n"
            "- Business plan customers can request a data export for audit purposes: "
            "Settings → Data → Request Export."
        ),
    },

    # ── General Troubleshooting Q&A ───────────────────────────────────────────
    {
        "title": "PingNest Dashboard Not Loading or Slow",
        "category": "troubleshooting_general",
        "content": (
            "If the PingNest dashboard is not loading or very slow:\n"
            "1. **Check status page:** status.pingnest.io — we post incidents within 5 minutes\n"
            "2. **Hard refresh:** Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)\n"
            "3. **Clear browser cache:** Settings → Privacy → Clear browsing data → "
            "Cached images and files\n"
            "4. **Try another browser:** If Chrome is slow, try Firefox or Edge\n"
            "5. **Disable extensions:** AdBlock and security extensions sometimes interfere\n"
            "6. **Network:** PingNest requires stable internet. "
            "If on VPN, try disconnecting temporarily.\n"
            "Loading issues are usually resolved within minutes of a cache clear."
        ),
    },
    {
        "title": "How to Contact Support and Expected Response Times",
        "category": "support_info",
        "content": (
            "PingNest support channels and SLAs:\n\n"
            "| Plan | Channel | Response Time |\n"
            "|---|---|---|\n"
            "| Free | Email only | 48 hours |\n"
            "| Pro | Email + Chat | 8 hours |\n"
            "| Business | Email + Chat + Phone | 1 hour |\n\n"
            "**How to reach us:**\n"
            "- Email: support@pingnest.io\n"
            "- In-app chat: click the ? icon bottom-right\n"
            "- This AI assistant handles Tier 1 issues 24/7\n"
            "- For billing and account issues, our human team is available Mon-Fri 9am-6pm UTC\n\n"
            "For urgent production outages, Business plan customers can call our emergency line "
            "(number provided in your welcome email)."
        ),
    },
    {
        "title": "PingNest Features Overview and Quick Start",
        "category": "features_general",
        "content": (
            "PingNest is a unified notification and inbox platform. Core features:\n\n"
            "**What PingNest does:**\n"
            "- Unifies Gmail, WhatsApp, Slack, and web form messages into one inbox\n"
            "- AI-powered prioritization and smart categorization\n"
            "- Cross-channel conversation continuity (same customer, different channels)\n"
            "- Team inbox with assignment and collaboration (Pro/Business)\n"
            "- Webhook and API for custom integrations\n\n"
            "**Quick start:**\n"
            "1. Sign up at pingnest.io\n"
            "2. Connect your first channel: Settings → Integrations\n"
            "3. Import or invite team (Business plan)\n"
            "4. Set notification preferences: Settings → Notifications\n\n"
            "**Free plan limitations:** 1 channel, 1 user, 100 messages/month. "
            "Upgrade to Pro for unlimited channels and messages."
        ),
    },
    {
        "title": "Missing Messages — Why Messages Might Not Appear",
        "category": "troubleshooting_inbox",
        "content": (
            "If expected messages are missing from your PingNest inbox:\n"
            "1. **Filter check:** Make sure no filters are active — click 'All Messages' at the top\n"
            "2. **Channel connected:** Go to Settings → Integrations — "
            "ensure the relevant channel shows as 'Connected' (green)\n"
            "3. **Sync lag:** New connections take up to 5 minutes to import existing messages\n"
            "4. **Gmail label filter:** PingNest only syncs Gmail messages in your Inbox label. "
            "Messages in custom labels or archived won't appear unless you add them: "
            "Settings → Integrations → Gmail → Sync Labels\n"
            "5. **WhatsApp:** Only messages received AFTER connecting PingNest appear — "
            "historical WhatsApp messages cannot be imported\n"
            "6. **Message volume:** Free plan caps at 100 messages/month. "
            "At the limit, new messages stop appearing until next billing cycle or upgrade."
        ),
    },
]


async def embed(client: AsyncOpenAI, text: str) -> list[float]:
    resp = await client.embeddings.create(model=EMBED_MODEL, input=text)
    return resp.data[0].embedding


async def main():
    client = AsyncOpenAI()
    conn = await asyncpg.connect(DB_DSN)

    # Fetch existing titles to avoid duplicates
    existing = {row["title"] for row in await conn.fetch("SELECT title FROM knowledge_base")}

    added = 0
    skipped = 0
    for entry in ENTRIES:
        if entry["title"] in existing:
            print(f"  SKIP (exists): {entry['title']}")
            skipped += 1
            continue

        text = f"{entry['title']}\n\n{entry['content']}"
        vector = await embed(client, text)
        vector_str = "[" + ",".join(str(x) for x in vector) + "]"

        await conn.execute(
            """
            INSERT INTO knowledge_base (title, content, category, embedding)
            VALUES ($1, $2, $3, $4::vector)
            """,
            entry["title"], entry["content"], entry["category"], vector_str,
        )
        print(f"  ADDED: {entry['title']}")
        added += 1

    await conn.close()
    print(f"\nDone — {added} added, {skipped} skipped. Total entries now: {len(existing) + added}")


if __name__ == "__main__":
    asyncio.run(main())
