-- Designed for session_id-based sharding.
-- Production path: Cloud Spanner MySQL dialect with INTERLEAVE IN PARENT on session_id.
-- No application code changes needed — only DDL.

CREATE TABLE IF NOT EXISTS users (
    id            CHAR(36)     NOT NULL,
    username      VARCHAR(64)  NOT NULL,
    email         VARCHAR(255) NOT NULL,
    created_at    DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_username (username),
    UNIQUE KEY uq_users_email (email)
);

CREATE TABLE IF NOT EXISTS sessions (
    id         CHAR(36)     NOT NULL,
    type       ENUM('direct','group') NOT NULL,
    name       VARCHAR(128),
    created_by CHAR(36)     NOT NULL,
    created_at DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS session_members (
    session_id CHAR(36)    NOT NULL,
    user_id    CHAR(36)    NOT NULL,
    joined_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, user_id),
    FOREIGN KEY (session_id) REFERENCES sessions(id),
    FOREIGN KEY (user_id)    REFERENCES users(id)
);

CREATE INDEX idx_session_members_user ON session_members(user_id);

-- session_id leads the PK so all messages for a session co-locate on one shard.
CREATE TABLE IF NOT EXISTS messages (
    session_id CHAR(36)    NOT NULL,
    id         CHAR(36)    NOT NULL,
    sender_id  CHAR(36)    NOT NULL,
    body       TEXT        NOT NULL,
    type       ENUM('text','image','file') NOT NULL DEFAULT 'text',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, id),
    FOREIGN KEY (session_id) REFERENCES sessions(id),
    FOREIGN KEY (sender_id)  REFERENCES users(id)
);

CREATE INDEX idx_messages_session_time ON messages(session_id, created_at DESC);

CREATE TABLE IF NOT EXISTS message_statuses (
    session_id CHAR(36)    NOT NULL,
    msg_id     CHAR(36)    NOT NULL,
    user_id    CHAR(36)    NOT NULL,
    status     ENUM('sent','delivered','read') NOT NULL DEFAULT 'sent',
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (session_id, msg_id, user_id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
