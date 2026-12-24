"""Initial schema from the irl. MVP spec (Database schema section).

The spec's SQL is used as written. Additions, each marked "ADDED" below:
- pgvector extension (Q8 default: embeddings in Postgres), needed by events.title_embedding.
- events.verified_by / verified_at: the detail response has a "verification" object
  ({ "by": "venue", "at": ... }) that nothing in the spec's schema stored.
- otp_codes.id and created_at: needed for "3 sends per phone per 10 minutes".
- a few plain indexes for the queries the API runs (signals, flags, mentions, otp lookups).

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


UPGRADE = """
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector; -- ADDED

CREATE TYPE event_category AS ENUM ('Music','Food','Outdoors','Art','Meetups');
CREATE TYPE event_status   AS ENUM ('pending','live','ended','flagged');
CREATE TYPE signal_type    AS ENUM ('going','saved','confirm');
CREATE TYPE platform       AS ENUM ('instagram','x','reddit','meetup','listing','telegram','whatsapp','user');

CREATE TABLE users (
  id              uuid PRIMARY KEY,
  phone           text UNIQUE,
  google_sub      text UNIQUE,
  display_name    text,
  home_locality   text,
  interests       event_category[] DEFAULT '{}',
  scout_points    int  NOT NULL DEFAULT 0,
  created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE venues (
  id               uuid PRIMARY KEY,
  name             text NOT NULL,
  address          text,
  locality         text NOT NULL,
  location         geography(Point, 4326) NOT NULL,
  verified_host_id uuid REFERENCES users(id),
  geocoder_ref     text,
  created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX venues_location_gix ON venues USING gist (location);

CREATE TABLE events (
  id           uuid PRIMARY KEY,
  title        text NOT NULL,
  category     event_category NOT NULL,
  vibe         text,
  starts_at    timestamptz NOT NULL,
  ends_at      timestamptz,
  venue_id     uuid NOT NULL REFERENCES venues(id),
  price_inr    int,
  trust_score  real NOT NULL DEFAULT 0,
  going_count  int  NOT NULL DEFAULT 0,
  status       event_status NOT NULL DEFAULT 'pending',
  dropped_by   uuid REFERENCES users(id),
  title_embedding vector(768),
  verified_by  text,          -- ADDED: 'host' or 'venue'
  verified_at  timestamptz,   -- ADDED
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_status_time_idx ON events (status, starts_at);
CREATE INDEX events_venue_idx ON events (venue_id);
CREATE INDEX events_dropped_by_idx ON events (dropped_by) WHERE dropped_by IS NOT NULL; -- ADDED

CREATE TABLE sources (
  id          uuid PRIMARY KEY,
  platform    platform NOT NULL,
  handle      text NOT NULL,
  reputation  real NOT NULL DEFAULT 0.5,
  is_partner  boolean NOT NULL DEFAULT false,
  active      boolean NOT NULL DEFAULT true,
  UNIQUE (platform, handle)
);

CREATE TABLE raw_posts (
  id           uuid PRIMARY KEY,
  source_id    uuid NOT NULL REFERENCES sources(id),
  external_id  text NOT NULL,
  url          text,
  raw_text     text,
  image_urls   text[] DEFAULT '{}',
  posted_at    timestamptz,
  collected_at timestamptz NOT NULL DEFAULT now(),
  stage        text NOT NULL DEFAULT 'collected',
  UNIQUE (source_id, external_id)
);

CREATE TABLE source_mentions (
  id             uuid PRIMARY KEY,
  event_id       uuid NOT NULL REFERENCES events(id),
  raw_post_id    uuid REFERENCES raw_posts(id),
  platform       platform NOT NULL,
  url            text,
  raw_text       text,
  extracted_json jsonb NOT NULL,
  seen_at        timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX source_mentions_url_uq ON source_mentions (url) WHERE url IS NOT NULL;
CREATE INDEX source_mentions_event_idx ON source_mentions (event_id); -- ADDED

CREATE TABLE signals (
  user_id    uuid NOT NULL REFERENCES users(id),
  event_id   uuid NOT NULL REFERENCES events(id),
  type       signal_type NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, event_id, type)
);
CREATE INDEX signals_event_type_idx ON signals (event_id, type); -- ADDED

CREATE TABLE flags (
  user_id    uuid NOT NULL REFERENCES users(id),
  event_id   uuid NOT NULL REFERENCES events(id),
  reason     text NOT NULL,
  note       text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, event_id)
);
CREATE INDEX flags_event_idx ON flags (event_id); -- ADDED

CREATE TABLE otp_codes (
  id         bigserial PRIMARY KEY,              -- ADDED
  phone      text NOT NULL,
  code_hash  text NOT NULL,
  expires_at timestamptz NOT NULL,
  attempts   int NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now()  -- ADDED
);
CREATE INDEX otp_codes_phone_idx ON otp_codes (phone, created_at); -- ADDED
"""

DOWNGRADE = """
DROP TABLE IF EXISTS otp_codes;
DROP TABLE IF EXISTS flags;
DROP TABLE IF EXISTS signals;
DROP TABLE IF EXISTS source_mentions;
DROP TABLE IF EXISTS raw_posts;
DROP TABLE IF EXISTS sources;
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS venues;
DROP TABLE IF EXISTS users;
DROP TYPE IF EXISTS platform;
DROP TYPE IF EXISTS signal_type;
DROP TYPE IF EXISTS event_status;
DROP TYPE IF EXISTS event_category;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
