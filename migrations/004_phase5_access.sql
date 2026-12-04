CREATE SCHEMA IF NOT EXISTS access;
REVOKE ALL ON SCHEMA access FROM PUBLIC;

CREATE TABLE access.account (
    account_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('student', 'institution', 'policymaker', 'administrator')),
    institution text,
    enabled boolean NOT NULL DEFAULT true,
    CHECK ((role = 'institution') = (institution IS NOT NULL))
);

CREATE TABLE access.session (
    token_hash text PRIMARY KEY,
    account_id bigint NOT NULL REFERENCES access.account ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX access_session_expiry ON access.session (expires_at);

CREATE TABLE access.profile (
    account_id bigint NOT NULL REFERENCES access.account ON DELETE CASCADE,
    skill_id text NOT NULL,
    PRIMARY KEY (account_id, skill_id)
);

CREATE TABLE access.audit (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor_id bigint NOT NULL REFERENCES access.account,
    action text NOT NULL,
    subject_id bigint REFERENCES access.account
);
