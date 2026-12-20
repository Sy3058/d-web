import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from src.models.payment import PaymentOrder, Purchase
from src.models.user import RoleEnum
from src.routers import admin_revenue
from tests.factories import make_episode, make_work
from tests.test_admin_payments import owner_login
from tests.test_payment_entrypoints import login, no_store

START = datetime(2026, 11, 29, 15, tzinfo=UTC)  # Monday 00:00 KST
MONTH = datetime(2026, 11, 30, 15, tzinfo=UTC)  # December 1 00:00 KST
END = datetime(2026, 12, 6, 15, tzinfo=UTC)  # Next Monday 00:00 KST


async def seed_order(
    session,
    user,
    episode,
    paid_at,
    *,
    environment="live",
    purchase_status="active",
    order_status="paid",
    refund_at=None,
    kind="episode_purchase",
    reason=None,
):
    order = PaymentOrder(
        id=uuid.uuid4(),
        payment_id=f"revenue-{uuid.uuid4()}",
        user_id=user.id,
        kind=kind,
        episode_id=episode.id if episode else None,
        expected_amount=500,
        store_id="private-store",
        requested_channel_key="private-channel",
        environment=environment,
        order_name="비공개 구매 설명",
        item_title="회차",
        status=order_status,
        checkout_notice_version="episode-immediate-v1" if episode else None,
        immediate_supply_consented_at=paid_at if episode else None,
        expires_at=paid_at + timedelta(minutes=30),
        paid_at=paid_at,
        needs_action_reason=reason,
    )
    session.add(order)
    await session.flush()
    if purchase_status:
        session.add(
            Purchase(
                payment_order_id=order.id,
                user_id=user.id,
                episode_id=episode.id,
                environment=environment,
                status=purchase_status,
                amount=500,
                paid_at=paid_at,
                refunded_at=refund_at,
                refund_amount=500 if refund_at else None,
            )
        )
    await session.commit()
    return order


@pytest.mark.parametrize(
    "group, expected",
    [
        (
            "day",
            [
                ("2026-11-30", 500, 500),
                ("2026-12-01", 500, 0),
                ("2026-12-02", 0, 0),
                ("2026-12-03", 0, 0),
                ("2026-12-04", 0, 0),
                ("2026-12-05", 0, 0),
                ("2026-12-06", 0, 0),
            ],
        ),
        ("week", [("2026-11-30", 1000, 500)]),
        ("month", [("2026-11-01", 500, 500), ("2026-12-01", 500, 0)]),
    ],
)
async def test_revenue_kst_boundaries(async_client, db_session, user, group, expected):
    await owner_login(async_client, user, db_session)
    work = await make_work(db_session, user)
    for paid_at, purchase_status, refund_at in (
        (START - timedelta(microseconds=1), "refunded", START),
        (START, "refund_pending", None),
        (MONTH, "refunded", END),
        (END, "review_required", None),
    ):
        await seed_order(
            db_session,
            user,
            await make_episode(db_session, work),
            paid_at,
            purchase_status=purchase_status,
            refund_at=refund_at,
        )
    await seed_order(
        db_session, user, await make_episode(db_session, work), START, purchase_status=None
    )
    await seed_order(db_session, user, None, START, purchase_status=None, kind="donation")
    await seed_order(
        db_session,
        user,
        await make_episode(db_session, work),
        START,
        environment="test",
    )
    params = {"start": "2026-11-30", "end": "2026-12-07", "group": group}
    response = await async_client.get("/admin/revenue", params=params)
    no_store(response, 200)
    data = response.json()
    assert {key: data[key] for key in ("environment", "gross", "refund", "net")} == {
        "environment": "live",
        "gross": 1000,
        "refund": 500,
        "net": 500,
    }
    assert data["items"] == [
        {"period_start": period, "gross": gross, "refund": refund, "net": gross - refund}
        for period, gross, refund in expected
    ]

    response = await async_client.get("/admin/revenue", params={**params, "environment": "test"})
    no_store(response, 200)
    assert (response.json()["gross"], response.json()["refund"]) == (500, 0)


async def test_prior_purchase_refunded_in_current_window(async_client, db_session, user):
    await owner_login(async_client, user, db_session)
    work = await make_work(db_session, user)
    await seed_order(
        db_session,
        user,
        await make_episode(db_session, work),
        START - timedelta(days=1),
        purchase_status="refunded",
        refund_at=START,
    )
    response = await async_client.get(
        "/admin/revenue", params={"start": "2026-11-30", "end": "2026-12-01"}
    )
    no_store(response, 200)
    assert response.json()["items"] == [
        {"period_start": "2026-11-30", "gross": 0, "refund": 500, "net": -500}
    ]


async def test_payment_action_projection_and_filters(async_client, db_session, user):
    await owner_login(async_client, user, db_session)
    work = await make_work(db_session, user)
    episode = await make_episode(db_session, work)
    expected = []
    for status, environment, reason in (
        ("paid", "live", None),
        ("paid", "live", "cancel_response_id_conflict"),
        ("review_required", "live", None),
        ("review_required", "test", None),
    ):
        order = await seed_order(
            db_session,
            user,
            episode,
            START,
            environment=environment,
            purchase_status=None,
            order_status=status,
            reason=reason,
        )
        if environment == "live" and (status == "review_required" or reason):
            expected.append(str(order.id))

    response = await async_client.get("/admin/payments")
    no_store(response, 200)
    data = response.json()
    assert (data["total"], data["page"], data["page_size"]) == (2, 1, 20)
    assert {item["id"] for item in data["items"]} == set(expected)
    for item in data["items"]:
        assert set(item) == {
            "id",
            "payment_id",
            "item_title",
            "expected_amount",
            "environment",
            "status",
            "needs_action_reason",
            "last_synced_at",
            "created_at",
            "can_sync",
        }
        assert item["can_sync"] is True

    response = await async_client.get(
        "/admin/payments", params={"environment": "test", "status": "review_required"}
    )
    no_store(response, 200)
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["environment"] == "test"

    response = await async_client.get("/admin/payments", params={"page": 2})
    no_store(response, 200)
    assert response.json()["items"] == []
    assert response.json()["total"] == 2


@pytest.mark.parametrize("role", [None, "reader", "moderator", "owner"])
async def test_admin_revenue_roles(async_client, db_session, user, role):
    if role:
        user.role = RoleEnum(role)
        await db_session.commit()
        login(async_client, user.id)

    for path in ("/admin/revenue", "/admin/payments"):
        no_store(await async_client.get(path), 403 if role else 401)


async def test_revenue_date_validation_and_safe_db_failure(
    async_client, db_session, user, monkeypatch
):
    await owner_login(async_client, user, db_session)
    for params in (
        {"start": "2026-12-01", "end": "2026-12-01"},
        {"start": "2026-01-01", "end": "2027-01-03"},
        {"start": "0001-01-01", "end": "0001-01-02"},
        {"start": "2026-13-01"},
        {"group": "year"},
    ):
        no_store(await async_client.get("/admin/revenue", params=params), 422)

    monkeypatch.setattr(
        admin_revenue, "get_revenue", AsyncMock(side_effect=SQLAlchemyError("private"))
    )
    monkeypatch.setattr(
        admin_revenue, "get_payment_actions", AsyncMock(side_effect=SQLAlchemyError("private"))
    )
    for path in ("/admin/revenue", "/admin/payments"):
        response = await async_client.get(path)
        no_store(response, 503)
        assert "private" not in response.text
