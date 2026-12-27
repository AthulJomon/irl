"""Remember when an admin last approved an event (fixes the approved-then-flagged-again bug).

ADDED to the spec's schema: events.reviewed_at. When an admin approves a flagged event, the flags
it already had have been reviewed. The flag threshold (Q9: 3 flags hide an event) then counts only
flags made after that review, so the 5-minute lifecycle job no longer flags the event again.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE events ADD COLUMN reviewed_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE events DROP COLUMN IF EXISTS reviewed_at")
