"""Add refund requests and durable result notification state."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d6e1f2a3b4c5"
down_revision = "c5d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "refund_requests",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("purchase_id", sa.Uuid(), sa.ForeignKey("purchases.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("resolved_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("detail", sa.String(1000), nullable=True),
        sa.Column("admin_note", sa.String(1000), nullable=True),
        sa.Column("resolution_reason", sa.String(32), nullable=True),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("cancel_attempt_no", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_cancellation_ids", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("notification_status", sa.String(24), server_default="none", nullable=False),
        sa.Column("notification_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_notification_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notification_claim_token", sa.Uuid(), nullable=True),
        sa.Column("notification_claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notification_first_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notification_payload", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("notification_generation", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("reason IN ('change_of_mind', 'technical_issue', 'other')", name="ck_refund_requests_reason"),
        sa.CheckConstraint("status IN ('pending', 'processing', 'approved', 'rejected', 'action_required')", name="ck_refund_requests_status"),
        sa.CheckConstraint("cancel_attempt_no >= 0", name="ck_refund_requests_cancel_attempt"),
        sa.CheckConstraint("notification_status IN ('none', 'pending', 'sent', 'action_required')", name="ck_refund_requests_notification_status"),
        sa.CheckConstraint("notification_attempts >= 0 AND notification_generation >= 0", name="ck_refund_requests_notification_counters"),
        sa.CheckConstraint("(notification_claim_token IS NULL) = (notification_claimed_at IS NULL)", name="ck_refund_requests_notification_claim"),
    )
    op.create_index("uq_refund_requests_open_purchase", "refund_requests", ["purchase_id"], unique=True, postgresql_where=sa.text("status IN ('pending', 'processing', 'action_required')"))
    op.create_index("ix_refund_requests_purchase_requested", "refund_requests", ["purchase_id", "requested_at", "id"])
    op.create_index("ix_refund_requests_requested", "refund_requests", ["requested_at", "id"])
    op.create_index("ix_refund_requests_notification_due", "refund_requests", ["next_notification_at", "id"], postgresql_where=sa.text("notification_status = 'pending'"))


def downgrade() -> None:
    op.drop_table("refund_requests")
