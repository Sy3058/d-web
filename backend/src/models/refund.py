"""Refund request, decision, and notification state."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Column, DateTime, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlmodel import Field, SQLModel

from .payment import _pk_column, _uuid_fk_column


class RefundReason(StrEnum):
    CHANGE_OF_MIND = "change_of_mind"
    TECHNICAL_ISSUE = "technical_issue"
    OTHER = "other"


class RefundStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    APPROVED = "approved"
    REJECTED = "rejected"
    ACTION_REQUIRED = "action_required"


class RefundNotificationStatus(StrEnum):
    NONE = "none"
    PENDING = "pending"
    SENT = "sent"
    ACTION_REQUIRED = "action_required"


OPEN_REFUND_STATUSES = (RefundStatus.PENDING, RefundStatus.PROCESSING, RefundStatus.ACTION_REQUIRED)


class RefundRequest(SQLModel, table=True):
    __tablename__ = "refund_requests"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint(
            "reason IN ('change_of_mind', 'technical_issue', 'other')",
            name="ck_refund_requests_reason",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'approved', 'rejected', 'action_required')",
            name="ck_refund_requests_status",
        ),
        CheckConstraint("cancel_attempt_no >= 0", name="ck_refund_requests_cancel_attempt"),
        CheckConstraint(
            "notification_status IN ('none', 'pending', 'sent', 'action_required')",
            name="ck_refund_requests_notification_status",
        ),
        CheckConstraint(
            "notification_attempts >= 0 AND notification_generation >= 0",
            name="ck_refund_requests_notification_counters",
        ),
        CheckConstraint(
            "(notification_claim_token IS NULL) = (notification_claimed_at IS NULL)",
            name="ck_refund_requests_notification_claim",
        ),
        Index(
            "uq_refund_requests_open_purchase",
            "purchase_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'processing', 'action_required')"),
        ),
        Index("ix_refund_requests_purchase_requested", "purchase_id", "requested_at", "id"),
        Index("ix_refund_requests_requested", "requested_at", "id"),
        Index(
            "ix_refund_requests_notification_due",
            "next_notification_at",
            "id",
            postgresql_where=text("notification_status = 'pending'"),
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, sa_column=_pk_column())
    purchase_id: uuid.UUID = Field(sa_column=_uuid_fk_column("purchases.id"))
    requested_by: uuid.UUID = Field(sa_column=_uuid_fk_column("users.id"))
    resolved_by: uuid.UUID | None = Field(
        default=None, sa_column=_uuid_fk_column("users.id", nullable=True)
    )
    reason: RefundReason = Field(sa_column=Column(String(24), nullable=False))
    detail: str | None = Field(default=None, sa_column=Column(String(1000), nullable=True))
    admin_note: str | None = Field(default=None, sa_column=Column(String(1000), nullable=True))
    resolution_reason: str | None = Field(default=None, sa_column=Column(String(32), nullable=True))
    status: RefundStatus = Field(
        default=RefundStatus.PENDING,
        sa_column=Column(String(24), nullable=False, server_default="pending"),
    )
    cancel_attempt_no: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    failed_cancellation_ids: list[str] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False, server_default="[]")
    )
    requested_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    )
    resolved_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
        )
    )
    notification_status: RefundNotificationStatus = Field(
        default=RefundNotificationStatus.NONE,
        sa_column=Column(String(24), nullable=False, server_default="none"),
    )
    notification_attempts: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    next_notification_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    notified_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    notification_claim_token: uuid.UUID | None = Field(
        default=None, sa_column=Column(UUID(as_uuid=True), nullable=True)
    )
    notification_claimed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    notification_first_attempt_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    notification_payload: dict | None = Field(
        default=None, sa_column=Column(JSONB(none_as_null=True), nullable=True)
    )
    notification_generation: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
