"""Pipeline tables and columns (spec tasks P1 to P7, added by the Pipeline agent).

Everything here is ADDED to the spec's schema, for the five pipeline stages:
- sources: config (non-secret settings such as a feed URL or an account id, and the NAME of the
  environment variable that holds a partner's token, never the token itself), health fields for
  "unhealthy sources pause for a day", and last_collected_at for the schedule.
- raw_posts: the extract stage's draft and confidence, an error note, and the event it ended in,
  so any stage can be re-run alone from what the previous one wrote.
- dead_letters: jobs that failed 3 times (P1).
- reputation_ledger: one row per feedback credit (P7), so a confirm or flag is never counted twice
  however often the job runs.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


UPGRADE = """
ALTER TABLE sources
  ADD COLUMN config            jsonb NOT NULL DEFAULT '{}',
  ADD COLUMN failures          int   NOT NULL DEFAULT 0,
  ADD COLUMN unhealthy_until   timestamptz,
  ADD COLUMN last_error        text,
  ADD COLUMN last_collected_at timestamptz;

ALTER TABLE raw_posts
  ADD COLUMN draft        jsonb,
  ADD COLUMN confidence   real,
  ADD COLUMN error        text,
  ADD COLUMN event_id     uuid REFERENCES events(id),
  ADD COLUMN processed_at timestamptz;
CREATE INDEX raw_posts_stage_idx ON raw_posts (stage, collected_at);

CREATE TABLE dead_letters (
  id        bigserial PRIMARY KEY,
  task      text NOT NULL,
  args      jsonb NOT NULL DEFAULT '[]',
  error     text NOT NULL,
  failed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE reputation_ledger (
  id         bigserial PRIMARY KEY,
  kind       text NOT NULL,          -- going, confirm, flag_upheld, flag_overturned, accurate
  event_id   uuid NOT NULL REFERENCES events(id),
  source_id  uuid NOT NULL REFERENCES sources(id),
  user_id    uuid REFERENCES users(id),
  delta      real NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT (kind, event_id, source_id, user_id)
);

CREATE INDEX events_title_embedding_idx ON events USING hnsw (title_embedding vector_cosine_ops);
"""

DOWNGRADE = """
DROP INDEX IF EXISTS events_title_embedding_idx;
DROP TABLE IF EXISTS reputation_ledger;
DROP TABLE IF EXISTS dead_letters;
DROP INDEX IF EXISTS raw_posts_stage_idx;
ALTER TABLE raw_posts
  DROP COLUMN IF EXISTS processed_at,
  DROP COLUMN IF EXISTS event_id,
  DROP COLUMN IF EXISTS error,
  DROP COLUMN IF EXISTS confidence,
  DROP COLUMN IF EXISTS draft;
ALTER TABLE sources
  DROP COLUMN IF EXISTS last_collected_at,
  DROP COLUMN IF EXISTS last_error,
  DROP COLUMN IF EXISTS unhealthy_until,
  DROP COLUMN IF EXISTS failures,
  DROP COLUMN IF EXISTS config;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
