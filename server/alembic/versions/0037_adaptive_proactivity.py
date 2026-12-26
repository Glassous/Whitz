"""Adaptive proactivity, transient follow-ups and transactional notification jobs."""
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE user_proactive_settings
        ADD COLUMN legacy_limits boolean NOT NULL DEFAULT false,
        ADD COLUMN policy_version integer NOT NULL DEFAULT 2
    """)
    op.execute("""
        UPDATE user_proactive_settings SET policy_version=1,
        legacy_limits = NOT (
          (frequency='off' AND daily_limit=0 AND min_interval_hours=24)
          OR (frequency='low' AND daily_limit=1 AND min_interval_hours=10)
          OR (frequency='medium' AND daily_limit=2 AND min_interval_hours=4)
          OR (frequency='high' AND daily_limit=4 AND min_interval_hours=2))
    """)
    op.execute("""
        ALTER TABLE proactive_events
        ADD COLUMN delivery_key varchar(128),
        ADD COLUMN feedback varchar(16),
        ADD COLUMN feedback_at timestamptz,
        ADD COLUMN observe_until timestamptz,
        ADD COLUMN is_test boolean NOT NULL DEFAULT false,
        ADD CONSTRAINT uq_proactive_delivery UNIQUE (user_id, delivery_key)
    """)
    op.execute("UPDATE proactive_events SET is_test = true WHERE period LIKE 'test:%'")
    op.execute("""
        CREATE TABLE proactive_user_state (
            user_id UUID NOT NULL,
            due_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            review_at TIMESTAMP WITH TIME ZONE,
            calendar_at TIMESTAMP WITH TIME ZONE,
            lease_until TIMESTAMP WITH TIME ZONE,
            version INTEGER DEFAULT '0' NOT NULL,
            rhythm JSONB DEFAULT '{}' NOT NULL,
            skipped INTEGER DEFAULT '0' NOT NULL,
            PRIMARY KEY (user_id),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_proactive_state_due ON proactive_user_state (due_at, user_id)
    """)
    op.execute("""
        CREATE TABLE proactive_followups (
            id UUID NOT NULL,
            user_id UUID NOT NULL,
            source_id UUID NOT NULL,
            topic_key VARCHAR(96) NOT NULL,
            reason VARCHAR(240) NOT NULL,
            version INTEGER DEFAULT '1' NOT NULL,
            failures INTEGER DEFAULT 0 NOT NULL,
            earliest_at TIMESTAMP WITH TIME ZONE NOT NULL,
            review_at TIMESTAMP WITH TIME ZONE NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            status VARCHAR(16) DEFAULT 'pending' NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT uq_proactive_followup_key UNIQUE (user_id, topic_key),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY(source_id) REFERENCES messages (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_proactive_followups_expiry ON proactive_followups (expires_at)
    """)
    op.execute("""
        CREATE INDEX ix_proactive_followups_review ON proactive_followups (user_id, status, review_at)
    """)
    op.execute("""
        CREATE INDEX ix_proactive_followups_source_id ON proactive_followups (source_id)
    """)
    op.execute("""
        CREATE TABLE proactive_jobs (
            id UUID NOT NULL,
            user_id UUID NOT NULL,
            kind VARCHAR(16) NOT NULL,
            job_key VARCHAR(100) NOT NULL,
            source_id UUID NOT NULL,
            assistant_id UUID,
            event_id UUID,
            channel_id UUID,
            due_at TIMESTAMP WITH TIME ZONE NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            attempts INTEGER DEFAULT '0' NOT NULL,
            status VARCHAR(16) DEFAULT 'pending' NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT uq_proactive_job_key UNIQUE (user_id, job_key),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY(source_id) REFERENCES messages (id) ON DELETE CASCADE,
            FOREIGN KEY(assistant_id) REFERENCES messages (id) ON DELETE CASCADE,
            FOREIGN KEY(event_id) REFERENCES proactive_events (id) ON DELETE CASCADE,
            FOREIGN KEY(channel_id) REFERENCES user_notification_channels (id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_proactive_jobs_due ON proactive_jobs (user_id, kind, due_at)
    """)
    op.execute("""
        CREATE INDEX ix_proactive_jobs_dispatch ON proactive_jobs (kind, status, due_at)
    """)
    op.execute("""
        CREATE INDEX ix_proactive_jobs_expiry ON proactive_jobs (expires_at)
    """)
    op.execute("""
        CREATE INDEX ix_proactive_jobs_source_id ON proactive_jobs (source_id)
    """)


def downgrade() -> None:
    op.drop_table("proactive_jobs")
    op.drop_table("proactive_followups")
    op.drop_table("proactive_user_state")
    op.drop_constraint("uq_proactive_delivery", "proactive_events", type_="unique")
    for field in ("is_test", "observe_until", "feedback_at", "feedback", "delivery_key"):
        op.drop_column("proactive_events", field)
    op.drop_column("user_proactive_settings", "policy_version")
    op.drop_column("user_proactive_settings", "legacy_limits")
