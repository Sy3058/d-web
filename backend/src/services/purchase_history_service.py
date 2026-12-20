import uuid
from datetime import UTC, datetime

from sqlalchemy import func, true
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings
from src.lib.payment_receipt import safe_receipt_url
from src.models.payment import PaymentOrder, Purchase, PurchaseStatus
from src.models.refund import OPEN_REFUND_STATUSES, RefundRequest
from src.models.work import Episode, Work
from src.schemas.purchase import PurchaseHistoryItem, PurchaseHistoryRead
from src.schemas.refund import RefundRequestSummary
from src.services import r2_service
from src.services.episode_access_service import (
    EpisodeAccessScope,
    episode_access_columns,
    evaluate_episode_access,
)
from src.services.refund_state import eligibility_reason

PAGE_SIZE = 20


async def get_purchase_history(
    user_id: uuid.UUID, page: int, session: AsyncSession
) -> PurchaseHistoryRead:
    conditions = (Purchase.user_id == user_id, Purchase.environment == settings.payment_environment)
    latest_refund = (
        select(RefundRequest.id, RefundRequest.status, RefundRequest.requested_at)
        .where(RefundRequest.purchase_id == Purchase.id)
        .order_by(
            RefundRequest.status.in_(OPEN_REFUND_STATUSES).desc(),
            RefundRequest.requested_at.desc(),
            RefundRequest.id.desc(),
        )
        .limit(1)
        .correlate(Purchase)
        .lateral()
    )
    total = (await session.exec(select(func.count(Purchase.id)).where(*conditions))).one()
    rows = (
        await session.exec(
            select(
                Purchase.id,
                PaymentOrder.payment_id,
                PaymentOrder.status.label("order_status"),
                latest_refund.c.id.label("refund_request_id"),
                latest_refund.c.status.label("refund_request_status"),
                latest_refund.c.requested_at.label("refund_requested_at"),
                PaymentOrder.item_title,
                PaymentOrder.order_name,
                Purchase.amount,
                PaymentOrder.currency,
                Purchase.paid_at,
                Purchase.status,
                Purchase.first_viewed_at,
                Purchase.refunded_at,
                Purchase.refund_amount,
                PaymentOrder.receipt_url,
                Episode.id.label("episode_id"),
                Episode.public_id,
                Episode.deleted_at.label("episode_deleted_at"),
                Episode.thumbnail.label("episode_thumbnail"),
                Episode.updated_at.label("episode_updated_at"),
                Work.id.label("work_id"),
                Work.title.label("work_title"),
                Work.cover_image.label("work_cover_image"),
                Work.updated_at.label("work_updated_at"),
                Work.deleted_at.label("work_deleted_at"),
                *episode_access_columns(user_id),
            )
            .select_from(Purchase)
            .join(PaymentOrder, PaymentOrder.id == Purchase.payment_order_id)
            .outerjoin(latest_refund, true())
            .outerjoin(Episode, Episode.id == Purchase.episode_id)
            .outerjoin(Work, Work.id == Episode.work_id)
            .where(*conditions)
            .order_by(Purchase.paid_at.desc(), Purchase.id.desc())
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        )
    ).all()
    items = []
    now = datetime.now(UTC)
    for row in rows:
        viewer_path = None
        thumbnail_url = None
        if (
            row.episode_id is not None
            and row.work_id is not None
            and row.episode_deleted_at is None
            and row.work_deleted_at is None
        ):
            if row.episode_thumbnail is not None:
                thumbnail_url = r2_service.public_url(
                    r2_service.episode_thumb_key(row.work_id, row.episode_id),
                    version=row.episode_updated_at,
                )
            else:
                thumbnail_url = r2_service.public_url(
                    row.work_cover_image, version=row.work_updated_at
                )
        if (
            row.status == PurchaseStatus.ACTIVE
            and row.episode_id is not None
            and row.work_id is not None
            and row.episode_deleted_at is None
            and row.work_deleted_at is None
        ):
            access = evaluate_episode_access(
                episode_public=row.episode_public,
                work_public=row.work_public,
                content=row.content,
                image_keys=row.image_keys,
                active_purchase_id=row.active_purchase_id,
                viewed_at=row.viewed_at,
            ).access
            if access.scope == EpisodeAccessScope.FULL and access.purchase_id == row.id:
                viewer_path = f"/works/{row.work_id}/{row.public_id}"
        refund_reason = eligibility_reason(
            purchase_status=row.status,
            order_status=row.order_status,
            first_viewed_at=row.first_viewed_at,
            paid_at=row.paid_at,
            now=now,
        )
        refund_request = None
        if row.refund_request_id is not None:
            refund_request = RefundRequestSummary(
                id=row.refund_request_id,
                status=row.refund_request_status,
                requested_at=row.refund_requested_at,
            )
            if refund_request.status in OPEN_REFUND_STATUSES:
                refund_reason = "request_open"
        items.append(
            PurchaseHistoryItem(
                **{
                    key: row._mapping[key]
                    for key in PurchaseHistoryItem.model_fields
                    if key
                    not in {
                        "receipt_url",
                        "viewer_path",
                        "thumbnail_url",
                        "refund_eligible",
                        "refund_ineligible_reason",
                        "refund_request",
                    }
                },
                receipt_url=safe_receipt_url(row.receipt_url),
                viewer_path=viewer_path,
                thumbnail_url=thumbnail_url,
                refund_eligible=refund_reason is None,
                refund_ineligible_reason=refund_reason,
                refund_request=refund_request,
            )
        )
    return PurchaseHistoryRead(items=items, total=total, page=page)
