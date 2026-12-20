"""Refund transitions shared by owner actions and payment synchronization."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.models.payment import (
    PaymentCancelReason,
    PaymentLog,
    PaymentLogSource,
    PaymentOrder,
    Purchase,
)
from src.models.refund import (
    OPEN_REFUND_STATUSES,
    RefundNotificationStatus,
    RefundRequest,
    RefundStatus,
)
from src.services.portone_rest import PortOneCancellationState, PortOnePaymentSnapshot

REFUND_WINDOW = timedelta(hours=168)
_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RefundContext:
    order: PaymentOrder
    purchase: Purchase
    request: RefundRequest

    @property
    def version(self) -> tuple:
        return (
            self.order.updated_at,
            self.order.status,
            self.order.cancellation_id,
            self.order.cancel_idempotency_key,
            self.order.cancel_dispatch_token,
            self.request.status,
            self.request.cancel_attempt_no,
        )

    @property
    def processing(self) -> bool:
        return (
            self.order.status == "cancel_pending"
            and self.order.cancel_reason == PaymentCancelReason.CUSTOMER_REFUND
            and self.purchase.status == "refund_pending"
            and self.request.status == RefundStatus.PROCESSING
        )


async def load_refund(
    session: AsyncSession, request_id: uuid.UUID, *, lock: bool = False
) -> RefundContext | None:
    row = (
        await session.exec(
            select(PaymentOrder, Purchase, RefundRequest)
            .select_from(RefundRequest)
            .join(Purchase, Purchase.id == RefundRequest.purchase_id)
            .join(PaymentOrder, PaymentOrder.id == Purchase.payment_order_id)
            .where(RefundRequest.id == request_id)
        )
    ).one_or_none()
    if row is None:
        return None
    order, purchase, request = row
    if lock:
        order = await session.get(
            PaymentOrder, order.id, with_for_update=True, populate_existing=True
        )
        purchase = await session.get(
            Purchase, purchase.id, with_for_update=True, populate_existing=True
        )
        request = await session.get(
            RefundRequest, request.id, with_for_update=True, populate_existing=True
        )
    return RefundContext(order, purchase, request)


async def lock_open_request(session: AsyncSession, purchase_id: uuid.UUID) -> RefundRequest | None:
    return (
        await session.exec(
            select(RefundRequest)
            .where(
                RefundRequest.purchase_id == purchase_id,
                RefundRequest.status.in_(OPEN_REFUND_STATUSES),
            )
            .with_for_update()
        )
    ).one_or_none()


def eligibility_reason(
    *,
    purchase_status: str,
    order_status: str,
    first_viewed_at: datetime | None,
    paid_at: datetime,
    now: datetime,
) -> str | None:
    if purchase_status != "active" or order_status != "paid":
        return "inactive"
    if first_viewed_at is not None:
        return "viewed"
    if now >= paid_at + REFUND_WINDOW:
        return "window_expired"
    return None


def context_eligibility(context: RefundContext, now: datetime) -> str | None:
    return eligibility_reason(
        purchase_status=context.purchase.status,
        order_status=context.order.status,
        first_viewed_at=context.purchase.first_viewed_at,
        paid_at=context.purchase.paid_at,
        now=now,
    )


async def reserve_purchase(session: AsyncSession, purchase: Purchase, now: datetime) -> bool:
    result = await session.exec(
        update(Purchase)
        .where(
            Purchase.id == purchase.id,
            Purchase.status == "active",
            Purchase.first_viewed_at.is_(None),
            Purchase.paid_at > now - REFUND_WINDOW,
        )
        .values(status="refund_pending")
    )
    return result.rowcount == 1


def refund_event(
    session: AsyncSession,
    order: PaymentOrder,
    event: str,
    source: PaymentLogSource,
    *,
    before: str | None = None,
    provider_status: str | None = None,
    reason: str | None = None,
) -> None:
    session.add(
        PaymentLog(
            payment_order_id=order.id,
            source=source,
            event_type=event,
            from_status=before or order.status,
            to_status=order.status,
            provider_status=provider_status,
            failure_code=reason,
        )
    )


def report_refund_anomaly(before: PaymentOrder, after: PaymentOrder, outcome: str) -> None:
    """Emit only newly committed refund quarantines."""
    reason = after.needs_action_reason
    if (
        outcome == "review_required"
        and reason
        and (before.status != after.status or before.needs_action_reason != reason)
    ):
        _logger.error(
            "payment_sync_anomaly",
            extra={
                "payment_order_id": str(after.id),
                "from_status": before.status,
                "to_status": after.status,
                "failure_code": reason,
            },
        )


def resolve_request(
    request: RefundRequest, status: RefundStatus, now: datetime, *, reason: str | None = None
) -> None:
    request.status = status
    request.resolved_at = now
    request.resolution_reason = reason
    request.notification_status = RefundNotificationStatus.PENDING
    request.next_notification_at = now


async def notify_refund(
    factory: async_sessionmaker[AsyncSession], request_id: uuid.UUID, now: datetime | None = None
) -> None:
    from src.services.refund_notification_service import send_refund_notification

    try:
        await send_refund_notification(factory, request_id, now=now)
    except Exception:
        _logger.error(
            "refund_notification_attempt_failed", extra={"refund_request_id": str(request_id)}
        )


def matches_payment(order: PaymentOrder, payment: PortOnePaymentSnapshot) -> bool:
    return (
        payment.payment_id == order.payment_id
        and payment.store_id == order.store_id
        and payment.currency == order.currency == "KRW"
        and type(payment.total_amount) is int
        and payment.total_amount > 0
        and payment.total_amount == (order.provider_total_amount or order.expected_amount)
    )


def confirmed_failure(order: PaymentOrder, payment: PortOnePaymentSnapshot | None) -> bool:
    if payment is None or not matches_payment(order, payment) or payment.money_state != "PAID":
        return False
    match = payment.match_cancellation(order.cancellation_id)
    if (
        order.cancel_reason != PaymentCancelReason.CUSTOMER_REFUND
        or order.cancel_dispatch_token is not None
        or match is None
        or match.state != PortOneCancellationState.FAILED
    ):
        return False
    return all(
        item.cancellation_id is not None
        and item.state == PortOneCancellationState.FAILED
        and (item.total_amount is None or item.total_amount == payment.total_amount)
        for item in payment.cancellations
    )


def apply_refund_observation(
    session: AsyncSession,
    context: RefundContext,
    payment: PortOnePaymentSnapshot | None,
    now: datetime,
    source: PaymentLogSource,
) -> str:
    """Apply a fresh GET under Order -> Purchase -> RefundRequest row locks."""
    order, purchase, request = context.order, context.purchase, context.request
    if payment is None or request.status not in OPEN_REFUND_STATUSES:
        return "pending"
    identity = matches_payment(order, payment)
    match = payment.match_cancellation(order.cancellation_id)
    full_cancellation = identity and (
        payment.money_state == "CANCELLED"
        or (
            payment.money_state == "PAID"
            and match is not None
            and match.state == PortOneCancellationState.SUCCEEDED
            and match.total_amount == payment.total_amount
        )
    )
    before = order.status
    if full_cancellation:
        order.status = "cancelled"
        order.provider_total_amount = payment.total_amount
        order.cancelled_amount = payment.total_amount
        cancelled_at = payment.cancelled_at
        order.cancelled_at = (
            cancelled_at if cancelled_at and cancelled_at.utcoffset() is not None else now
        )
        order.cancel_dispatch_token = None
        order.cancel_dispatch_started_at = None
        order.needs_action_reason = None
        order.next_reconcile_at = None
        purchase.status = "refunded"
        purchase.refunded_at = order.cancelled_at
        purchase.refund_amount = purchase.amount
        resolve_request(request, RefundStatus.APPROVED, now)
        refund_event(
            session,
            order,
            "refund_approved",
            source,
            before=before,
            provider_status=payment.money_state,
        )
        return "approved"
    reason = None
    if not identity:
        reason = "refund_payment_mismatch"
    elif payment.money_state in {"PARTIAL_CANCELLED", "UNKNOWN", "VIRTUAL_ACCOUNT_ISSUED"}:
        reason = "refund_unsupported_money_state"
    elif match and match.total_amount is not None and match.total_amount != payment.total_amount:
        reason = "refund_cancel_amount_mismatch"
    if reason:
        order.status = "review_required"
        order.needs_action_reason = reason
        purchase.status = "review_required"
        refund_event(session, order, "refund_review_required", source, before=before, reason=reason)
        return "review_required"
    if context.processing and confirmed_failure(order, payment):
        order.status = "paid"
        order.needs_action_reason = "refund_cancellation_failed"
        purchase.status = "active"
        request.status = RefundStatus.ACTION_REQUIRED
        refund_event(
            session,
            order,
            "refund_cancellation_failed",
            source,
            before=before,
            provider_status="FAILED",
        )
        return "action_required"
    return "pending"
