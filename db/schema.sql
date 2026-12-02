-- CX Agent OS canonical schema.
--
-- Written to be SQLite compatible by default and portable to Postgres with minimal
-- change (TEXT timestamps become TIMESTAMPTZ, JSON text columns become JSONB, and
-- the chunks.vector column becomes a pgvector `vector(N)` with an HNSW index).
--
-- Tables created by runtime modules at first use, defined here for documentation and
-- for operators who provision schemas ahead of time:
--   chunks, chunks_fts, embedding_cache   (rag/store.py, rag/embeddings.py)
--   memory, memory_candidates             (memory/manager.py)
--   approvals                             (governance/approvals.py)
--   audit_log                             (governance/audit.py)
--   accounts, health_history, drafts      (accounts.py)
--
-- Everything below is additive and idempotent.

CREATE TABLE IF NOT EXISTS tenants (
    tenant_id       TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    region          TEXT,
    data_residency  TEXT,
    timezone        TEXT,
    created_at      TEXT NOT NULL,
    settings        TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS principals (
    principal_id    TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    display_name    TEXT,
    email           TEXT,
    roles           TEXT NOT NULL DEFAULT '[]',
    account_allowlist TEXT,
    is_human        INTEGER NOT NULL DEFAULT 1,
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    PRIMARY KEY (tenant_id, principal_id)
);

CREATE TABLE IF NOT EXISTS contacts (
    contact_id      TEXT NOT NULL,
    tenant_id       TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    name            TEXT,
    role            TEXT,
    level           TEXT,
    sentiment       TEXT,
    email_hash      TEXT,              -- hashed, never the address in clear
    last_contact    TEXT,
    notes           TEXT,
    PRIMARY KEY (tenant_id, contact_id)
);
CREATE INDEX IF NOT EXISTS idx_contacts_account ON contacts(tenant_id, account_id);

CREATE TABLE IF NOT EXISTS interactions (
    interaction_id  TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    account_id      TEXT,
    kind            TEXT NOT NULL,     -- meeting | email | ticket | call | qbr | note
    channel         TEXT,
    occurred_at     TEXT NOT NULL,
    participants    TEXT NOT NULL DEFAULT '[]',
    summary         TEXT,
    sentiment       REAL,
    source_system   TEXT,
    source_ref      TEXT,
    document_id     TEXT
);
CREATE INDEX IF NOT EXISTS idx_interactions_account ON interactions(tenant_id, account_id, occurred_at);

CREATE TABLE IF NOT EXISTS success_criteria (
    criterion_id    TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    name            TEXT NOT NULL,
    metric          TEXT,
    baseline        REAL,
    target          REAL,
    actual          REAL,
    direction       TEXT DEFAULT 'increase',
    value_per_unit  REAL,
    evidence_source TEXT,
    attribution     TEXT,
    status          TEXT,
    owner           TEXT,
    due_date        TEXT,
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_criteria_account ON success_criteria(tenant_id, account_id);

CREATE TABLE IF NOT EXISTS playbook_runs (
    run_id          TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    playbook_id     TEXT NOT NULL,
    account_id      TEXT,
    started_at      TEXT NOT NULL,
    completed_at    TEXT,
    status          TEXT NOT NULL DEFAULT 'running',
    steps_total     INTEGER DEFAULT 0,
    steps_completed INTEGER DEFAULT 0,
    outcome         TEXT,
    triggered_by    TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_account ON playbook_runs(tenant_id, account_id);

CREATE TABLE IF NOT EXISTS playbook_outcomes (
    outcome_id      TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    playbook_id     TEXT NOT NULL,
    account_id      TEXT,
    measured_at     TEXT NOT NULL,
    metric          TEXT NOT NULL,     -- health_delta | renewal_closed | risk_resolved
    value           REAL,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS metric_snapshots (
    snapshot_id     TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    captured_at     TEXT NOT NULL,
    period          TEXT,
    nrr             REAL,
    grr             REAL,
    logo_retention  REAL,
    arr_total       REAL,
    arr_at_risk     REAL,
    accounts_total  INTEGER,
    accounts_at_risk INTEGER,
    csat            REAL,
    nps             REAL,
    detail          TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_snapshots_time ON metric_snapshots(tenant_id, captured_at);

CREATE TABLE IF NOT EXISTS integration_state (
    tenant_id       TEXT NOT NULL,
    connector       TEXT NOT NULL,
    last_sync_at    TEXT,
    last_cursor     TEXT,
    last_status     TEXT,
    last_error      TEXT,
    records_synced  INTEGER DEFAULT 0,
    PRIMARY KEY (tenant_id, connector)
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    run_id          TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    suite           TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    passed          INTEGER,
    failed          INTEGER,
    score           REAL,
    detail          TEXT NOT NULL DEFAULT '{}'
);
