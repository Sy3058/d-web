import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings
from src.models.refund import RefundNotificationStatus, RefundRequest, RefundStatus
from src.models.user import User
from src.services.email_service import send_refund_result_email
from src.services.payment_intent_service import IntentError

logger = structlog.get_logger(__name__)

_MAX_ATTEMPTS = 5
_MAX_BATCH_SIZE = 10
_CLAIM_LEASE = timedelta(minutes=5)
_KEY_LIFETIME = timedelta(hours=24)
_SEND_TIMEOUT = timedelta(seconds=5)
_TERMINAL_STATUSES = (RefundStatus.APPROVED, RefundStatus.REJECTED)
type Factory = async_sessionmaker[AsyncSession]
type Sender = Callable[[dict[str, object], str], Awaitable[bool]]


@dataclass(frozen=True, slots=True)
class _Claim:
    token: uuid.UUID
    attempt: int
    generation: int
    payload: dict[str, object]
    expires_at: datetime


def _due(now: datetime) -> tuple:
    claimed_at = col(RefundRequest.notification_claimed_at)
    return (
        RefundRequest.notification_status == RefundNotificationStatus.PENDING,
        col(RefundRequest.status).in_(_TERMINAL_STATUSES),
        col(RefundRequest.next_notification_at) <= now,
        or_(claimed_at.is_(None), claimed_at <= now - _CLAIM_LEASE),
    )


def _clear_claim(request: RefundRequest) -> None:
    request.notification_claim_token = None
    request.notification_claimed_at = None


def _stop_attempts(request: RefundRequest, status: RefundNotificationStatus) -> None:
    request.notification_status = status
    request.next_notification_at = None
    request.notification_payload = None
    _clear_claim(request)


async def _claim(
    factory: Factory, request_id: uuid.UUID, now: datetime
) -> _Claim | RefundNotificationStatus | None:
    async with factory() as session, session.begin():
        request = (
            await session.exec(
                select(RefundRequest)
                .where(RefundRequest.id == request_id, *_due(now))
                .with_for_update()
            )
        ).first()
        if request is None:
            return None

        first_attempt = request.notification_first_attempt_at or now
        expires_at = first_attempt + _KEY_LIFETIME
        if request.notification_attempts >= _MAX_ATTEMPTS or now + _SEND_TIMEOUT >= expires_at:
            _stop_attempts(request, RefundNotificationStatus.ACTION_REQUIRED)
            return RefundNotificationStatus.ACTION_REQUIRED

        email = (
            await session.exec(
                select(User.email).where(
                    User.id == request.requested_by, col(User.deleted_at).is_(None)
                )
            )
        ).first()
        if email is None:
            _stop_attempts(request, RefundNotificationStatus.ACTION_REQUIRED)
            return RefundNotificationStatus.ACTION_REQUIRED

        if request.notification_payload is None:
            result = "승인" if request.status == RefundStatus.APPROVED else "거절"
            request.notification_payload = {
                "to": [email],
                "from": settings.email_from,
                "subject": f"[dweb] 환불 요청이 {result}되었습니다",
                "html": (
                    f"<p>환불 요청이 {result}되었습니다.</p>"
                    "<p>자세한 내용은 구매 내역에서 확인해 주세요.</p>"
                ),
            }
        token = uuid.uuid4()
        request.notification_first_attempt_at = first_attempt
        request.notification_claim_token = token
        request.notification_claimed_at = now
        request.notification_attempts += 1
        return _Claim(
            token,
            request.notification_attempts,
            request.notification_generation,
            request.notification_payload,
            expires_at,
        )


async def _settle(
    factory: Factory, request_id: uuid.UUID, claim: _Claim, accepted: bool, now: datetime
) -> str:
    async with factory() as session, session.begin():
        request = (
            await session.exec(
                select(RefundRequest)
                .where(
                    RefundRequest.id == request_id,
                    RefundRequest.notification_status == RefundNotificationStatus.PENDING,
                    RefundRequest.notification_claim_token == claim.token,
                    RefundRequest.notification_attempts == claim.attempt,
                    RefundRequest.notification_generation == claim.generation,
                )
                .with_for_update()
            )
        ).first()
        if request is None:
            return "skipped"

        if accepted:
            request.notified_at = now
            _stop_attempts(request, RefundNotificationStatus.SENT)
        else:
            next_attempt = now + timedelta(minutes=2 ** (claim.attempt - 1))
            if claim.attempt >= _MAX_ATTEMPTS or next_attempt + _SEND_TIMEOUT >= claim.expires_at:
                _stop_attempts(request, RefundNotificationStatus.ACTION_REQUIRED)
            else:
                _clear_claim(request)
                request.next_notification_at = next_attempt
        return request.notification_status


async def send_refund_notification(
    factory: Factory,
    request_id: uuid.UUID,
    *,
    sender: Sender | None = None,
    now: datetime | None = None,
) -> str:
    """Attempt one committed refund notification without affecting the refund result."""
    try:
        claim = await _claim(factory, request_id, now or datetime.now(UTC))
        if claim is None:
            return "skipped"
        if isinstance(claim, RefundNotificationStatus):
            return claim

        accepted = False
        if (now or datetime.now(UTC)) + _SEND_TIMEOUT < claim.expires_at:
            try:
                async with asyncio.timeout(_SEND_TIMEOUT.total_seconds()):
                    accepted = await (sender or send_refund_result_email)(
                        claim.payload, f"refund-result/{request_id}/{claim.generation}"
                    )
            except Exception:
                logger.warning("refund_notification_attempt_failed", request_id=str(request_id))
        return await _settle(factory, request_id, claim, accepted, now or datetime.now(UTC))
    except Exception:
        logger.warning("refund_notification_state_unavailable", request_id=str(request_id))
        return "unavailable"


async def process_refund_notifications(
    factory: Factory, *, batch_size: int = _MAX_BATCH_SIZE, now: datetime | None = None
) -> int:
    """Process at most one bounded batch of scheduled or abandoned claims."""
    if batch_size < 1:
        return 0
    async with factory() as session:
        request_ids = (
            await session.exec(
                select(RefundRequest.id)
                .where(*_due(now or datetime.now(UTC)))
                .order_by(RefundRequest.next_notification_at, RefundRequest.id)
                .limit(min(batch_size, _MAX_BATCH_SIZE))
            )
        ).all()
    for request_id in request_ids:
        await send_refund_notification(factory, request_id, now=now)
    return len(request_ids)


async def retry_refund_notification(
    factory: Factory, request_id: uuid.UUID, owner_id: uuid.UUID, *, now: datetime | None = None
) -> RefundRequest:
    """Reserve a new generation after an explicit owner retry."""
    async with factory() as session, session.begin():
        request = (
            await session.exec(
                select(RefundRequest).where(RefundRequest.id == request_id).with_for_update()
            )
        ).first()
        if request is None:
            raise IntentError(404, "환불 요청을 찾을 수 없습니다")
        now_at = now or datetime.now(UTC)
        if (
            request.status not in _TERMINAL_STATUSES
            or request.notification_status != RefundNotificationStatus.ACTION_REQUIRED
            or (
                request.notification_claimed_at is not None
                and request.notification_claimed_at > now_at - _CLAIM_LEASE
            )
        ):
            raise IntentError(409, "결과 메일을 재시도할 수 없는 상태입니다")
        request.notification_generation += 1
        request.notification_attempts = 0
        request.notification_status = RefundNotificationStatus.PENDING
        request.next_notification_at = now_at
        request.notification_first_attempt_at = None
        request.notification_payload = None
        _clear_claim(request)
    await send_refund_notification(factory, request_id, now=now)
    async with factory() as session:
        return (
            await session.exec(select(RefundRequest).where(RefundRequest.id == request_id))
        ).one()
