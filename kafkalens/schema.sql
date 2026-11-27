-- Kafkalens Topic Browser schema. Applied idempotently on every boot.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    username      TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);

CREATE TABLE IF NOT EXISTS topics (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT NOT NULL UNIQUE,
    partition_count  INTEGER NOT NULL CHECK (partition_count BETWEEN 1 AND 50),
    replication_factor INTEGER NOT NULL CHECK (replication_factor BETWEEN 1 AND 3),
    cleanup_policy   TEXT NOT NULL DEFAULT 'delete',
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS partitions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id        INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    partition_index INTEGER NOT NULL,
    leader          TEXT NOT NULL,
    log_end_offset  INTEGER NOT NULL DEFAULT 0,
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    UNIQUE (topic_id, partition_index)
);

CREATE INDEX IF NOT EXISTS idx_partitions_topic ON partitions (topic_id);

CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    partition_id INTEGER NOT NULL REFERENCES partitions (id) ON DELETE CASCADE,
    topic_id     INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    "offset"     INTEGER NOT NULL,
    key          TEXT,
    value        TEXT NOT NULL,
    timestamp    TEXT NOT NULL,
    UNIQUE (partition_id, "offset")
);

CREATE INDEX IF NOT EXISTS idx_messages_partition ON messages (partition_id, "offset" DESC);
CREATE INDEX IF NOT EXISTS idx_messages_topic ON messages (topic_id, id DESC);

CREATE TABLE IF NOT EXISTS consumer_groups (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    state        TEXT NOT NULL CHECK (state IN ('Stable', 'Empty', 'Dead')),
    member_count INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS group_offsets (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id         INTEGER NOT NULL REFERENCES consumer_groups (id) ON DELETE CASCADE,
    topic_id         INTEGER NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    partition_id     INTEGER NOT NULL REFERENCES partitions (id) ON DELETE CASCADE,
    committed_offset INTEGER NOT NULL,
    log_end_offset   INTEGER NOT NULL,
    lag              INTEGER NOT NULL,
    UNIQUE (group_id, partition_id)
);

CREATE INDEX IF NOT EXISTS idx_group_offsets_group ON group_offsets (group_id);

CREATE TABLE IF NOT EXISTS lag_samples (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id    INTEGER NOT NULL REFERENCES consumer_groups (id) ON DELETE CASCADE,
    captured_at TEXT NOT NULL,
    total_lag   INTEGER NOT NULL,
    UNIQUE (group_id, captured_at)
);

CREATE INDEX IF NOT EXISTS idx_lag_samples_group ON lag_samples (group_id, captured_at);
