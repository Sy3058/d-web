import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.models.payment import PaymentEnvironment, PaymentOrderStatus

RevenueGroup = Literal["day", "week", "month"]


class RevenueAmounts(BaseModel):
    gross: int
    refund: int
    net: int


class RevenuePeriod(RevenueAmounts):
    period_start: date


class RevenueRead(RevenueAmounts):
    environment: PaymentEnvironment
    start: date
    end: date
    group: RevenueGroup
    items: list[RevenuePeriod]


class PaymentActionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payment_id: str
    item_title: str
    expected_amount: int
    environment: PaymentEnvironment
    status: PaymentOrderStatus
    needs_action_reason: str | None
    last_synced_at: datetime | None
    created_at: datetime
    can_sync: Literal[True] = True


class PaymentActionList(BaseModel):
    items: list[PaymentActionItem]
    total: int
    page: int
    page_size: int
