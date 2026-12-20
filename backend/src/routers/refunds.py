"""Authenticated reader refund requests."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from src.lib.rate_limit import RateLimit
from src.routers.payments import CurrentUserDep, NoStoreRoute, SessionDep
from src.schemas.refund import RefundRequestCreate, RefundRequestSummary
from src.services.payment_intent_service import IntentError
from src.services.refund_service import create_refund_request

router = APIRouter(prefix="/purchases", tags=["refunds"], route_class=NoStoreRoute)


@router.post(
    "/{purchase_id}/refund-requests",
    response_model=RefundRequestSummary,
    dependencies=[Depends(RateLimit("10/minute", scope="refund_request_create"))],
)
async def request_refund(
    purchase_id: uuid.UUID,
    body: RefundRequestCreate,
    user: CurrentUserDep,
    session: SessionDep,
) -> RefundRequestSummary:
    try:
        return await create_refund_request(session, purchase_id, user.id, body)
    except IntentError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(503, "환불 요청을 저장할 수 없습니다") from exc
