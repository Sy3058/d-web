"""Dispatch a customer refund with an attempt-scoped PortOne request reservation."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from src.models.payment import PaymentCancelReason, PaymentLogSource, PaymentOrder
from src.services.portone_rest import (
    PortOneAdapterError,
    PortOneCancellationState,
    PortOneCancelRequest,
    PortOnePaymentSnapshot,
    PortOneRestAdapter,
)
from src.services.refund_state import (
    RefundContext,
    apply_refund_observation,
    load_refund,
    matches_payment,
    notify_refund,
    refund_event,
    report_refund_anomaly,
)

_KEY_WINDOW = timedelta(hours=3)
_RETRY_DELAY = timedelta(minutes=1)


def utc_now() -> datetime:
    return datetime.now(UTC)


async def get_provider_payment(
    adapter: PortOneRestAdapter,
    order: PaymentOrder,
) -> PortOnePaymentSnapshot | None:
    try:
        return await adapter.get_payment(order.payment_id, store_id=order.store_id)
    except PortOneAdapterError:
        return None


def _valid_request(context: RefundContext) -> PortOneCancelRequest | None:
    order = context.order
    amount = order.provider_total_amount
    if type(amount) is not int or amount <= 0 or amount != order.expected_amount:
        return None
    expected_key = f"refund_{context.request.id.hex}_{context.request.cancel_attempt_no}"
    if order.cancel_idempotency_key != expected_key:
        return None
    request = PortOneCancelRequest(
        store_id=order.store_id,
        reason=PaymentCancelReason.CUSTOMER_REFUND,
        amount=amount,
        current_cancellable_amount=amount,
        requester="CUSTOMER",
    )
    return request if request.snapshot() == order.cancel_request_snapshot else None


def _may_post(context: RefundContext, payment: PortOnePaymentSnapshot | None) -> bool:
    order = context.order
    if (
        not context.processing
        or order.cancel_dispatch_token is not None
        or order.cancellation_id is not None
        or payment is None
        or payment.money_state != "PAID"
        or not matches_payment(order, payment)
    ):
        return False
    if payment.cancellations is None:
        # Omitting this optional list is safe for the first attempt. After a known
        # failure we require the current lookup to account for previous attempts.
        return not context.request.failed_cancellation_ids
    known_failures = set(context.request.failed_cancellation_ids)
    seen = {item.cancellation_id for item in payment.cancellations}
    return (
        seen == known_failures
        and len(seen) == len(payment.cancellations)
        and all(
            item.state == PortOneCancellationState.FAILED
            and (item.total_amount is None or item.total_amount == payment.total_amount)
            for item in payment.cancellations
        )
    )


async def dispatch_refund_cancellation(
    factory: async_sessionmaker[AsyncSession],
    adapter: PortOneRestAdapter,
    request_id: uuid.UUID,
    source: PaymentLogSource,
    *,
    clock: Callable[[], datetime] = utc_now,
    expected_attempt: int | None = None,
) -> str:
    async with factory() as session:
        captured = await load_refund(session, request_id)
        if captured is None or not captured.processing:
            return "not_dispatchable"
        if expected_attempt is not None and captured.request.cancel_attempt_no != expected_attempt:
            return "stale"
    payment = await get_provider_payment(adapter, captured.order)
    token = uuid.uuid4()
    send = False
    async with factory() as session, session.begin():
        current = await load_refund(session, request_id, lock=True)
        if current is None or current.version != captured.version or not current.processing:
            return "stale"
        now = clock()
        outcome = apply_refund_observation(session, current, payment, now, source)
        if outcome == "pending" and _may_post(current, payment):
            order = current.order
            request = _valid_request(current)
            issued_at = order.cancel_key_issued_at
            key = order.cancel_idempotency_key
            if request is None or issued_at is None:
                return "invalid_request"
            if not issued_at <= now < issued_at + _KEY_WINDOW:
                order.needs_action_reason = "refund_key_window_closed"
                return "key_window_closed"
            # The request and purchase row locks also pin attempt and entitlement.
            result = await session.exec(
                update(PaymentOrder)
                .where(
                    PaymentOrder.id == order.id,
                    PaymentOrder.status == "cancel_pending",
                    PaymentOrder.cancel_idempotency_key == key,
                    PaymentOrder.cancel_request_snapshot == request.snapshot(),
                    PaymentOrder.cancel_dispatch_token.is_(None),
                )
                .values(
                    cancel_dispatch_token=token,
                    cancel_dispatch_started_at=now,
                    next_reconcile_at=now + _RETRY_DELAY,
                )
            )
            send = result.rowcount == 1
    report_refund_anomaly(captured.order, current.order, outcome)
    if outcome == "approved":
        await notify_refund(factory, request_id, clock())
    if not send:
        return outcome

    response = None
    if issued_at <= clock() < issued_at + _KEY_WINDOW:
        try:
            response = await adapter.cancel_payment(
                payment_id=captured.order.payment_id, idempotency_key=key, request=request
            )
        except PortOneAdapterError:
            pass
    # Cancelled tasks and failed commits leave the token reserved.
    async with factory() as session, session.begin():
        current = await load_refund(session, request_id, lock=True)
        if current is None:
            return "stale"
        order = current.order
        if (
            not current.processing
            or current.request.cancel_attempt_no != captured.request.cancel_attempt_no
            or order.cancel_dispatch_token != token
            or order.cancel_idempotency_key != key
            or order.cancel_request_snapshot != request.snapshot()
        ):
            return "stale"
        order.cancel_dispatch_token = None
        order.cancel_dispatch_started_at = None
        order.next_reconcile_at = clock() + _RETRY_DELAY
        if response is not None:
            if response.cancellation_id in current.request.failed_cancellation_ids:
                refund_event(
                    session,
                    order,
                    "refund_stale_cancel_response",
                    source,
                    provider_status=response.state,
                )
                response = None
            elif response.cancellation_id:
                order.cancellation_id = response.cancellation_id
        if response is not None:
            refund_event(
                session,
                order,
                "refund_cancel_response",
                source,
                provider_status=response.state,
            )
    if response is not None:
        await _refresh_after_post(
            factory, adapter, request_id, source, clock, captured.request.cancel_attempt_no
        )
    return "dispatched" if response is not None else "pending"


async def _refresh_after_post(
    factory: async_sessionmaker[AsyncSession],
    adapter: PortOneRestAdapter,
    request_id: uuid.UUID,
    source: PaymentLogSource,
    clock: Callable[[], datetime],
    expected_attempt: int,
) -> None:
    # POST evidence is provisional. Even a terminal POST needs a separate
    # authoritative GET, and this path cannot recursively dispatch a POST.
    async with factory() as session:
        captured = await load_refund(session, request_id)
        if (
            captured is None
            or not captured.processing
            or captured.request.cancel_attempt_no != expected_attempt
        ):
            return
    payment = await get_provider_payment(adapter, captured.order)
    async with factory() as session, session.begin():
        current = await load_refund(session, request_id, lock=True)
        if current is None or current.version != captured.version:
            return
        outcome = apply_refund_observation(session, current, payment, clock(), source)
    report_refund_anomaly(captured.order, current.order, outcome)
    if outcome == "approved":
        await notify_refund(factory, request_id, clock())
