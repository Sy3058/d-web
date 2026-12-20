"""Reader refund requests and owner decisions."""

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Literal

from sqlalchemy import func
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings
from src.models.payment import (
    PaymentCancelReason,
    PaymentEnvironment,
    PaymentLogSource,
    PaymentOrder,
    Purchase,
)
from src.models.refund import RefundNotificationStatus, RefundRequest, RefundStatus
from src.schemas.refund import (
    RefundDecision,
    RefundRequestCreate,
    RefundRequestList,
    RefundRequestRead,
    RefundRequestSummary,
)
from src.services.payment_intent_service import IntentError
from src.services.portone_rest import PortOneCancelRequest, PortOneRestAdapter
from src.services.refund_cancellation_service import (
    dispatch_refund_cancellation,
    get_provider_payment,
    utc_now,
)
from src.services.refund_state import (
    RefundContext,
    apply_refund_observation,
    confirmed_failure,
    context_eligibility,
    eligibility_reason,
    load_refund,
    lock_open_request,
    notify_refund,
    refund_event,
    report_refund_anomaly,
    reserve_purchase,
    resolve_request,
)

RefundAction = Literal["approve", "reject", "retry"]
PAGE_SIZE = 20


def _conflict() -> IntentError:
    return IntentError(409, "현재 상태에서는 환불 요청을 처리할 수 없습니다")


def _not_found() -> IntentError:
    return IntentError(404, "환불 요청을 찾을 수 없습니다")


def summarize_request(request: RefundRequest) -> RefundRequestSummary:
    return RefundRequestSummary(
        id=request.id, status=request.status, requested_at=request.requested_at
    )


async def create_refund_request(
    session: AsyncSession,
    purchase_id: uuid.UUID,
    user_id: uuid.UUID,
    body: RefundRequestCreate,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> RefundRequestSummary:
    order_id = (
        await session.exec(
            select(Purchase.payment_order_id).where(
                Purchase.id == purchase_id,
                Purchase.user_id == user_id,
                Purchase.environment == settings.payment_environment,
            )
        )
    ).one_or_none()
    if order_id is None:
        raise _not_found()
    order = await session.get(PaymentOrder, order_id, with_for_update=True, populate_existing=True)
    purchase = await session.get(
        Purchase, purchase_id, with_for_update=True, populate_existing=True
    )
    if order is None or purchase is None or order.environment != settings.payment_environment:
        raise _not_found()
    existing = await lock_open_request(session, purchase_id)
    if existing is not None:
        return summarize_request(existing)
    now = clock()
    if eligibility_reason(
        purchase_status=purchase.status,
        order_status=order.status,
        first_viewed_at=purchase.first_viewed_at,
        paid_at=purchase.paid_at,
        now=now,
    ):
        raise _conflict()
    request = RefundRequest(
        purchase_id=purchase_id,
        requested_by=user_id,
        reason=body.reason,
        detail=body.detail,
        requested_at=now,
    )
    session.add(request)
    await session.commit()
    return summarize_request(request)


def _read(context: RefundContext, now: datetime) -> RefundRequestRead:
    order, purchase, request = context.order, context.purchase, context.request
    reason = context_eligibility(context, now)
    pending = request.status == RefundStatus.PENDING and request.cancel_attempt_no == 0
    failed = (
        request.status == RefundStatus.ACTION_REQUIRED
        and order.status == "paid"
        and purchase.status == "active"
        and order.cancel_dispatch_token is None
        and bool(order.cancellation_id)
    )
    return RefundRequestRead(
        id=request.id,
        status=request.status,
        requested_at=request.requested_at,
        purchase_id=purchase.id,
        payment_order_id=order.id,
        payment_id=order.payment_id,
        item_title=order.item_title,
        amount=purchase.amount,
        environment=order.environment,
        reason=request.reason,
        detail=request.detail,
        cancel_attempt_no=request.cancel_attempt_no,
        admin_note=request.admin_note,
        notification_status=request.notification_status,
        resolved_at=request.resolved_at,
        can_approve=pending and reason is None,
        can_reject=pending or (failed and reason in {"viewed", "window_expired"}),
        can_retry=failed or (context.processing and order.cancel_dispatch_token is None),
        can_retry_notification=request.notification_status
        == RefundNotificationStatus.ACTION_REQUIRED,
    )


async def get_refund_request(
    factory: async_sessionmaker[AsyncSession],
    request_id: uuid.UUID,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> RefundRequestRead:
    async with factory() as session:
        context = await load_refund(session, request_id)
        if context is None:
            raise _not_found()
        return _read(context, clock())


async def list_refund_requests(
    session: AsyncSession,
    page: int,
    environment: PaymentEnvironment,
    status: RefundStatus | None,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> RefundRequestList:
    query = (
        select(PaymentOrder, Purchase, RefundRequest)
        .select_from(RefundRequest)
        .join(Purchase, Purchase.id == RefundRequest.purchase_id)
        .join(PaymentOrder, PaymentOrder.id == Purchase.payment_order_id)
        .where(Purchase.environment == environment, PaymentOrder.environment == environment)
    )
    if status is not None:
        query = query.where(RefundRequest.status == status)
    total = (await session.exec(select(func.count()).select_from(query.subquery()))).one()
    rows = (
        await session.exec(
            query.order_by(RefundRequest.requested_at.desc(), RefundRequest.id.desc())
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        )
    ).all()
    now = clock()
    return RefundRequestList(
        items=[_read(RefundContext(*row), now) for row in rows],
        page=page,
        page_size=PAGE_SIZE,
        total=total,
    )


def _reserve_attempt(
    session: AsyncSession,
    context: RefundContext,
    actor: uuid.UUID,
    body: RefundDecision,
    now: datetime,
) -> None:
    order, request = context.order, context.request
    if request.cancel_attempt_no == 0:
        amount = order.provider_total_amount
        if (
            type(amount) is not int
            or amount <= 0
            or amount != order.expected_amount
            or order.cancel_reason is not None
            or order.cancel_dispatch_token is not None
            or order.cancellation_id is not None
        ):
            raise _conflict()
        order.cancel_reason = PaymentCancelReason.CUSTOMER_REFUND
        order.cancel_request_snapshot = PortOneCancelRequest(
            store_id=order.store_id,
            reason=PaymentCancelReason.CUSTOMER_REFUND,
            amount=amount,
            current_cancellable_amount=amount,
            requester="CUSTOMER",
        ).snapshot()
    else:
        request.failed_cancellation_ids = [*request.failed_cancellation_ids, order.cancellation_id]
    request.cancel_attempt_no += 1
    request.status = RefundStatus.PROCESSING
    request.resolved_by = actor
    request.admin_note = body.admin_note
    order.status = "cancel_pending"
    order.cancel_idempotency_key = f"refund_{request.id.hex}_{request.cancel_attempt_no}"
    order.cancel_key_issued_at = now
    order.cancellation_id = None
    order.needs_action_reason = None
    order.next_reconcile_at = now
    refund_event(session, order, "refund_attempt_reserved", PaymentLogSource.ADMIN, before="paid")


async def decide_refund(
    factory: async_sessionmaker[AsyncSession],
    adapter: PortOneRestAdapter | None,
    request_id: uuid.UUID,
    actor: uuid.UUID,
    action: RefundAction,
    body: RefundDecision,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> RefundRequestRead:
    async with factory() as session:
        captured = await load_refund(session, request_id)
        if captured is None:
            raise _not_found()
    if action == "retry" and captured.processing:
        if adapter is None:
            raise IntentError(503, "결제 서비스를 사용할 수 없습니다")
        outcome = await dispatch_refund_cancellation(
            factory,
            adapter,
            request_id,
            PaymentLogSource.ADMIN,
            clock=clock,
            expected_attempt=captured.request.cancel_attempt_no,
        )
        if outcome in {"stale", "not_dispatchable"}:
            raise _conflict()
        return await get_refund_request(factory, request_id, clock=clock)

    payment = None
    if captured.request.status == RefundStatus.ACTION_REQUIRED and action in {"retry", "reject"}:
        if adapter is None:
            raise IntentError(503, "결제 서비스를 사용할 수 없습니다")
        payment = await get_provider_payment(adapter, captured.order)
    send = notify = conflict = False
    observed = None
    async with factory() as session, session.begin():
        current = await load_refund(session, request_id, lock=True)
        if current is None or current.version != captured.version:
            raise _conflict()
        now = clock()
        order, purchase, request = current.order, current.purchase, current.request
        reason = context_eligibility(current, now)
        if request.status == RefundStatus.PENDING and request.cancel_attempt_no == 0:
            if action == "reject":
                request.resolved_by = actor
                request.admin_note = body.admin_note
                resolve_request(request, RefundStatus.REJECTED, now)
                refund_event(session, order, "refund_rejected", PaymentLogSource.ADMIN)
                notify = True
            elif (
                action == "approve"
                and reason is None
                and await reserve_purchase(session, purchase, now)
            ):
                _reserve_attempt(session, current, actor, body, now)
                send = True
            else:
                raise _conflict()
        elif request.status == RefundStatus.ACTION_REQUIRED and action in {"retry", "reject"}:
            observed = apply_refund_observation(
                session, current, payment, now, PaymentLogSource.ADMIN
            )
            if observed == "approved":
                notify = True
            elif observed == "review_required":
                conflict = True
            elif (
                order.status != "paid"
                or purchase.status != "active"
                or not confirmed_failure(order, payment)
            ):
                raise _conflict()
            elif reason in {"viewed", "window_expired"}:
                request.resolved_by = actor
                request.admin_note = body.admin_note
                resolve_request(request, RefundStatus.REJECTED, now, reason=reason)
                if order.needs_action_reason == "refund_cancellation_failed":
                    order.needs_action_reason = None
                refund_event(
                    session, order, "refund_rejected", PaymentLogSource.ADMIN, reason=reason
                )
                notify = True
                conflict = action == "retry"
            elif (
                action == "retry"
                and reason is None
                and await reserve_purchase(session, purchase, now)
            ):
                _reserve_attempt(session, current, actor, body, now)
                send = True
            else:
                raise _conflict()
        else:
            raise _conflict()
    if observed is not None:
        report_refund_anomaly(captured.order, order, observed)
    if send and adapter is not None:
        await dispatch_refund_cancellation(
            factory,
            adapter,
            request_id,
            PaymentLogSource.ADMIN,
            clock=clock,
            expected_attempt=request.cancel_attempt_no,
        )
    if notify:
        await notify_refund(factory, request_id, clock())
    if conflict:
        raise _conflict()
    return await get_refund_request(factory, request_id, clock=clock)
