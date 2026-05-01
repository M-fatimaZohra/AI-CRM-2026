-- =============================================================================
-- CUSTOMER SUCCESS FTE — CRM/TICKET MANAGEMENT SYSTEM
-- PostgreSQL 16 + pgvector
-- =============================================================================

-- Enable pgvector extension for semantic search
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================================
-- CUSTOMERS — unified across all channels
-- =============================================================================
CREATE TABLE IF NOT EXISTS customers (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       VARCHAR(255) UNIQUE,
    phone       VARCHAR(50),
    name        VARCHAR(255),
    created_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    metadata    JSONB DEFAULT '{}'
);

-- Cross-channel identity mapping (email ↔ phone ↔ whatsapp)
CREATE TABLE IF NOT EXISTS customer_identifiers (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id       UUID REFERENCES customers(id) ON DELETE CASCADE,
    identifier_type   VARCHAR(50) NOT NULL,   -- 'email', 'phone', 'whatsapp'
    identifier_value  VARCHAR(255) NOT NULL,
    verified          BOOLEAN DEFAULT FALSE,
    created_at        TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(identifier_type, identifier_value)
);

-- =============================================================================
-- CONVERSATIONS — one per support session (may span channels)
-- =============================================================================
CREATE TABLE IF NOT EXISTS conversations (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id      UUID REFERENCES customers(id) ON DELETE CASCADE,
    initial_channel  VARCHAR(50) NOT NULL,   -- 'email', 'whatsapp', 'web_form'
    started_at       TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    ended_at         TIMESTAMP WITH TIME ZONE,
    status           VARCHAR(50) DEFAULT 'active',  -- 'active', 'resolved', 'escalated'
    sentiment_score  DECIMAL(3,2),                  -- 0.00 (negative) → 1.00 (positive)
    resolution_type  VARCHAR(50),                   -- 'resolved', 'escalated', 'abandoned'
    escalated_to     VARCHAR(255),
    metadata         JSONB DEFAULT '{}'
);

-- =============================================================================
-- MESSAGES — every inbound/outbound message with channel tracking
-- =============================================================================
CREATE TABLE IF NOT EXISTS messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id     UUID REFERENCES conversations(id) ON DELETE CASCADE,
    channel             VARCHAR(50) NOT NULL,    -- 'email', 'whatsapp', 'web_form'
    direction           VARCHAR(20) NOT NULL,    -- 'inbound', 'outbound'
    role                VARCHAR(20) NOT NULL,    -- 'customer', 'agent', 'system'
    content             TEXT NOT NULL,
    created_at          TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    tokens_used         INTEGER,
    latency_ms          INTEGER,
    tool_calls          JSONB DEFAULT '[]',
    channel_message_id  VARCHAR(255),            -- Gmail message ID / Twilio SID
    delivery_status     VARCHAR(50) DEFAULT 'pending'  -- 'pending','sent','delivered','failed'
);

-- =============================================================================
-- TICKETS — support ticket lifecycle
-- =============================================================================
CREATE TABLE IF NOT EXISTS tickets (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id   UUID REFERENCES conversations(id) ON DELETE CASCADE,
    customer_id       UUID REFERENCES customers(id) ON DELETE CASCADE,
    source_channel    VARCHAR(50) NOT NULL,
    category          VARCHAR(100),   -- 'technical', 'billing', 'general', 'bug_report', 'feedback'
    priority          VARCHAR(20) DEFAULT 'medium',   -- 'low', 'medium', 'high', 'urgent'
    status            VARCHAR(50) DEFAULT 'open',     -- 'open', 'processing', 'resolved', 'escalated'
    created_at        TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    resolved_at       TIMESTAMP WITH TIME ZONE,
    resolution_notes  TEXT
);

-- =============================================================================
-- KNOWLEDGE BASE — product docs for semantic search via pgvector
-- =============================================================================
CREATE TABLE IF NOT EXISTS knowledge_base (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       VARCHAR(500) NOT NULL,
    content     TEXT NOT NULL,
    category    VARCHAR(100),
    embedding   VECTOR(1536),   -- OpenAI text-embedding-3-small output dimension
    created_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- CHANNEL CONFIGS — per-channel settings
-- =============================================================================
CREATE TABLE IF NOT EXISTS channel_configs (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel              VARCHAR(50) UNIQUE NOT NULL,
    enabled              BOOLEAN DEFAULT TRUE,
    config               JSONB NOT NULL DEFAULT '{}',
    response_template    TEXT,
    max_response_length  INTEGER,
    created_at           TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Seed default channel configs
INSERT INTO channel_configs (channel, enabled, max_response_length, config) VALUES
    ('email',    TRUE, 2000, '{"style": "formal", "include_signature": true}'),
    ('whatsapp', TRUE, 300,  '{"style": "conversational", "split_long_messages": true}'),
    ('web_form', TRUE, 1000, '{"style": "semi_formal", "send_email_copy": true}')
ON CONFLICT (channel) DO NOTHING;

-- =============================================================================
-- AGENT METRICS — performance tracking per channel
-- =============================================================================
CREATE TABLE IF NOT EXISTS agent_metrics (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    metric_name   VARCHAR(100) NOT NULL,
    metric_value  DECIMAL(10,4) NOT NULL,
    channel       VARCHAR(50),
    dimensions    JSONB DEFAULT '{}',
    recorded_at   TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================================================
-- INDEXES — performance
-- =============================================================================
CREATE INDEX IF NOT EXISTS idx_customers_email              ON customers(email);
CREATE INDEX IF NOT EXISTS idx_customers_phone              ON customers(phone);
CREATE INDEX IF NOT EXISTS idx_customer_identifiers_value   ON customer_identifiers(identifier_value);
CREATE INDEX IF NOT EXISTS idx_conversations_customer       ON conversations(customer_id);
CREATE INDEX IF NOT EXISTS idx_conversations_status         ON conversations(status);
CREATE INDEX IF NOT EXISTS idx_conversations_channel        ON conversations(initial_channel);
CREATE INDEX IF NOT EXISTS idx_conversations_started        ON conversations(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_messages_conversation        ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_channel             ON messages(channel);
CREATE INDEX IF NOT EXISTS idx_messages_created             ON messages(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_status               ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_channel              ON tickets(source_channel);
CREATE INDEX IF NOT EXISTS idx_tickets_customer             ON tickets(customer_id);
CREATE INDEX IF NOT EXISTS idx_metrics_channel              ON agent_metrics(channel, recorded_at DESC);

-- pgvector IVFFlat index for fast approximate nearest-neighbor search
-- NOTE: Only create after loading knowledge base data (needs rows to train)
-- Run manually after seeding: CREATE INDEX idx_knowledge_embedding ON knowledge_base USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
