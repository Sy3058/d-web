"""Owner refund decisions and result notification retry."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError

from src.config import settings
from src.lib.rate_limit import RateLimit
from src.models.payment import PaymentEnvironment
from src.models.refund import RefundStatus
from src.routers.admin_payments import OwnerDep
from src.routers.payments import FactoryDep, NoStoreRoute, SessionDep
from src.schemas.refund import RefundDecision, RefundRequestList, RefundRequestRead
from src.services.payment_intent_service import IntentError
from src.services.portone_rest import PortOneRestAdapter
from src.services.refund_service import (
    RefundAction,
    decide_refund,
    get_refund_request,
    list_refund_requests,
)

router = APIRouter(
    prefix="/admin/refund-requests", tags=["admin-refunds"], route_class=NoStoreRoute
)
_decision_limit = Depends(RateLimit("20/minute", scope="admin_refund_decision"))


@router.get(
    "",
    response_model=RefundRequestList,
    dependencies=[Depends(RateLimit("60/minute", scope="admin_refund_list"))],
)
async def get_refunds(
    owner: OwnerDep,
    session: SessionDep,
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    environment: PaymentEnvironment = PaymentEnvironment.LIVE,
    status: RefundStatus | None = None,
) -> RefundRequestList:
    try:
        return await list_refund_requests(
            session, page=page, environment=environment, status=status
        )
    except SQLAlchemyError as exc:
        raise HTTPException(503, "환불 요청 목록을 불러올 수 없습니다") from exc


async def _decision(
    request_id: uuid.UUID,
    owner_id: uuid.UUID,
    action: RefundAction,
    body: RefundDecision,
    session: SessionDep,
    factory: FactoryDep,
) -> RefundRequestRead:
    await session.close()
    try:
        secret = settings.portone_v2_api_secret
        if secret.get_secret_value():
            async with PortOneRestAdapter(secret) as adapter:
                return await decide_refund(factory, adapter, request_id, owner_id, action, body)
        if action in {"approve", "retry"}:
            raise IntentError(503, "결제 서비스를 사용할 수 없습니다")
        return await decide_refund(factory, None, request_id, owner_id, action, body)
    except IntentError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "환불 상태를 저장할 수 없습니다. 다시 확인해 주세요") from exc


@router.post(
    "/{request_id}/approve", response_model=RefundRequestRead, dependencies=[_decision_limit]
)
async def approve_refund(
    request_id: uuid.UUID,
    owner: OwnerDep,
    session: SessionDep,
    factory: FactoryDep,
    body: RefundDecision,
) -> RefundRequestRead:
    return await _decision(request_id, owner.id, "approve", body, session, factory)


@router.post(
    "/{request_id}/reject", response_model=RefundRequestRead, dependencies=[_decision_limit]
)
async def reject_refund(
    request_id: uuid.UUID,
    owner: OwnerDep,
    session: SessionDep,
    factory: FactoryDep,
    body: RefundDecision,
) -> RefundRequestRead:
    return await _decision(request_id, owner.id, "reject", body, session, factory)


@router.post(
    "/{request_id}/retry", response_model=RefundRequestRead, dependencies=[_decision_limit]
)
async def retry_refund(
    request_id: uuid.UUID,
    owner: OwnerDep,
    session: SessionDep,
    factory: FactoryDep,
    body: RefundDecision,
) -> RefundRequestRead:
    return await _decision(request_id, owner.id, "retry", body, session, factory)


@router.post(
    "/{request_id}/retry-notification",
    response_model=RefundRequestRead,
    dependencies=[_decision_limit],
)
async def retry_notification(
    request_id: uuid.UUID,
    owner: OwnerDep,
    session: SessionDep,
    factory: FactoryDep,
) -> RefundRequestRead:
    from src.services.refund_notification_service import retry_refund_notification

    owner_id = owner.id
    await session.close()
    try:
        await retry_refund_notification(factory, request_id, owner_id)
        return await get_refund_request(factory, request_id)
    except IntentError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "환불 결과 안내를 다시 보낼 수 없습니다") from exc
