from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError

from src.models.payment import PaymentEnvironment, PaymentOrderStatus
from src.routers.admin_payments import OwnerDep
from src.routers.payments import NoStoreRoute, SessionDep
from src.schemas.revenue import PaymentActionList, RevenueGroup, RevenueRead
from src.services.revenue_service import KST, MAX_REVENUE_DAYS, get_payment_actions, get_revenue

router = APIRouter(prefix="/admin", tags=["admin-revenue"], route_class=NoStoreRoute)


@router.get("/revenue", response_model=RevenueRead)
async def revenue(
    owner: OwnerDep,
    session: SessionDep,
    environment: PaymentEnvironment = PaymentEnvironment.LIVE,
    start: date | None = None,
    end: date | None = None,
    group: RevenueGroup = "day",
) -> RevenueRead:
    today = datetime.now(KST).date()
    start = start or today.replace(day=1)
    end = end or today + timedelta(days=1)
    if start == date.min or not 0 < (end - start).days <= MAX_REVENUE_DAYS:
        raise HTTPException(422, "조회 기간은 1일 이상 366일 이하여야 합니다")
    try:
        return await get_revenue(session, environment, start, end, group)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "매출을 불러올 수 없습니다") from exc


@router.get("/payments", response_model=PaymentActionList)
async def payment_actions(
    owner: OwnerDep,
    session: SessionDep,
    environment: PaymentEnvironment = PaymentEnvironment.LIVE,
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    status: PaymentOrderStatus | None = None,
) -> PaymentActionList:
    try:
        return await get_payment_actions(session, environment, page, status)
    except SQLAlchemyError as exc:
        raise HTTPException(503, "결제 목록을 불러올 수 없습니다") from exc
