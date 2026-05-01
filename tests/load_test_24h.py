"""
24-hour hardening run — imports all user classes from load_test.py
but overrides wait times to hit spec minimums without excess API cost.

Expected yield at --users 5:
  WebFormUser      (~2 active) → ~280 submissions  over 24h  [target: 100+]
  GmailWebhookUser (~1 active) → ~60  notifications over 24h  [target: 50+]
  WhatsAppUser     (~1 active) → ~80  messages      over 24h  [target: 50+]
  CrossChannelUser (~0.5)      → ~12  cross-channel over 24h  [target: 10+]
  HealthCheckUser  (~0.5)      → continuous uptime probes

Cost estimate: ~$15-20 OpenAI (web form + WhatsApp fully process; Gmail uses fake historyId so
               agent is called via polling fallback only — actual Gmail agent cost is low).
"""

from tests.load_test import (  # noqa: F401  — re-export all user classes
    WebFormUser,
    GmailWebhookUser,
    WhatsAppWebhookUser,
    CrossChannelUser,
    HealthCheckUser,
)
from locust import between

# Override wait times for 24h pacing
WebFormUser.wait_time      = between(240, 720)   # 4-12 min  → ~6 submits/hr per user
GmailWebhookUser.wait_time = between(480, 1440)  # 8-24 min  → ~3 notifs/hr per user
WhatsAppWebhookUser.wait_time = between(360, 900) # 6-15 min → ~5 msgs/hr per user
CrossChannelUser.wait_time = between(1200, 3600)  # 20-60 min → ~1 cross/hr per user
HealthCheckUser.wait_time  = between(20, 60)      # continuous health probes
