from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, literal, or_, union_all
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.models.payment import (
    PaymentEnvironment,
    PaymentOrder,
    PaymentOrderKind,
    PaymentOrderStatus,
    Purchase,
)
from src.schemas.revenue import (
    PaymentActionItem,
    PaymentActionList,
    RevenueGroup,
    RevenuePeriod,
    RevenueRead,
)

KST = ZoneInfo("Asia/Seoul")
PAGE_SIZE = 20
MAX_REVENUE_DAYS = 366


def _period_start(day: date, group: RevenueGroup) -> date:
    if group == "week":
        return day - timedelta(days=day.weekday())
    if group == "month":
        return day.replace(day=1)
    return day


async def get_revenue(
    session: AsyncSession,
    environment: PaymentEnvironment,
    start: date,
    end: date,
    group: RevenueGroup,
) -> RevenueRead:
    start_utc = datetime.combine(start, time.min, KST).astimezone(UTC)
    end_utc = datetime.combine(end, time.min, KST).astimezone(UTC)

    conditions = (
        Purchase.environment == environment,
        PaymentOrder.environment == environment,
        PaymentOrder.kind == PaymentOrderKind.EPISODE_PURCHASE,
        PaymentOrder.currency == "KRW",
    )
    paid_at = col(Purchase.paid_at)
    refunded_at = col(Purchase.refunded_at)
    gross = (
        select(paid_at.label("occurred_at"), Purchase.amount, literal(False).label("is_refund"))
        .select_from(Purchase)
        .join(PaymentOrder, PaymentOrder.id == Purchase.payment_order_id)
        .where(*conditions, paid_at >= start_utc, paid_at < end_utc)
    )
    refunds = (
        select(refunded_at, Purchase.refund_amount, literal(True))
        .select_from(Purchase)
        .join(PaymentOrder, PaymentOrder.id == Purchase.payment_order_id)
        .where(
            *conditions,
            refunded_at >= start_utc,
            refunded_at < end_utc,
            col(Purchase.refund_amount).is_not(None),
        )
    )
    # Both approval and refund events must come from the same DB snapshot.
    events = union_all(gross, refunds).subquery()
    day = cast(func.timezone(KST.key, events.c.occurred_at), Date).label("day")
    daily = (
        await session.exec(
            select(day, events.c.is_refund, func.sum(events.c.amount)).group_by(
                day, events.c.is_refund
            )
        )
    ).all()

    periods = {
        _period_start(start + timedelta(days=offset), group): [0, 0]
        for offset in range((end - start).days)
    }
    for day, is_refund, amount in daily:
        periods[_period_start(day, group)][int(is_refund)] += amount

    items = [
        RevenuePeriod(period_start=period, gross=gross, refund=refund, net=gross - refund)
        for period, (gross, refund) in periods.items()
    ]
    gross_total = sum(item.gross for item in items)
    refund_total = sum(item.refund for item in items)
    return RevenueRead(
        environment=environment,
        start=start,
        end=end,
        group=group,
        gross=gross_total,
        refund=refund_total,
        net=gross_total - refund_total,
        items=items,
    )


async def get_payment_actions(
    session: AsyncSession,
    environment: PaymentEnvironment,
    page: int,
    status: PaymentOrderStatus | None,
) -> PaymentActionList:
    conditions = [PaymentOrder.environment == environment]
    if status is None:
        conditions.append(
            or_(
                col(PaymentOrder.status).in_(
                    (PaymentOrderStatus.CANCEL_PENDING, PaymentOrderStatus.REVIEW_REQUIRED)
                ),
                col(PaymentOrder.needs_action_reason).is_not(None),
                col(PaymentOrder.cancel_dispatch_token).is_not(None),
            )
        )
    else:
        conditions.append(PaymentOrder.status == status)

    total = (await session.exec(select(func.count(PaymentOrder.id)).where(*conditions))).one()
    orders = (
        await session.exec(
            select(PaymentOrder)
            .where(*conditions)
            .order_by(col(PaymentOrder.created_at).desc(), col(PaymentOrder.id).desc())
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        )
    ).all()
    return PaymentActionList(
        items=[PaymentActionItem.model_validate(order) for order in orders],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
    )
