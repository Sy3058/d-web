import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models.payment import PaymentEnvironment
from src.models.refund import RefundNotificationStatus, RefundReason, RefundStatus


class RefundRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: RefundReason
    detail: str | None = Field(default=None, max_length=1000)


class RefundDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_note: str | None = Field(default=None, max_length=1000)


class RefundRequestSummary(BaseModel):
    id: uuid.UUID
    status: RefundStatus
    requested_at: datetime


class RefundRequestRead(RefundRequestSummary):
    purchase_id: uuid.UUID
    payment_order_id: uuid.UUID
    payment_id: str
    item_title: str
    amount: int
    environment: PaymentEnvironment
    reason: RefundReason
    detail: str | None
    cancel_attempt_no: int
    admin_note: str | None
    notification_status: RefundNotificationStatus
    resolved_at: datetime | None
    can_approve: bool
    can_reject: bool
    can_retry: bool
    can_retry_notification: bool


class RefundRequestList(BaseModel):
    items: list[RefundRequestRead]
    total: int
    page: int
    page_size: int
