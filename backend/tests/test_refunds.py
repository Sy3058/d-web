import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlmodel import select

from src.config import settings
from src.models.payment import PaymentLog, PaymentLogSource
from src.models.user import RoleEnum, User
from src.routers import admin_refunds
from src.schemas.refund import RefundDecision, RefundRequestCreate
from src.services import episode_access_service, refund_notification_service, refund_service
from src.services.episode_read_service import EpisodeAccessConflictError, _confirm_full_issue
from src.services.payment_intent_service import IntentError
from src.services.payment_sync_service import sync_payment
from src.services.portone_rest import (
    PortOneApiError,
    PortOneCancellationSnapshot,
    PortOneTransportError,
)
from src.services.refund_state import load_refund
from src.services.revenue_service import get_payment_actions
from tests.factories import PAYWALL, doc, make_episode, make_purchase, make_work, para
from tests.test_payment_entrypoints import api as api
from tests.test_payment_entrypoints import login, no_store
from tests.test_payment_sync import Adapter
from tests.test_payment_sync import cleanup_adapters as cleanup_adapters

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def prevent_external_mail(monkeypatch):
    monkeypatch.setattr(
        refund_notification_service, "send_refund_result_email", AsyncMock(return_value=False)
    )


class RefundAdapter(Adapter):
    def __init__(self, engine):
        super().__init__(engine, {"storeId": "store-test"})
        self.response = None
        self.after_post = None
        self.error = PortOneTransportError("timeout")

    async def cancel_payment(self, **kwargs):
        assert asyncio.current_task() not in self.owners.values()
        self.posts.append(kwargs)
        if self.after_post:
            await self.after_post()
        if self.response is None:
            raise self.error
        return self.response


@pytest_asyncio.fixture
async def setup(db_session, user, monkeypatch, test_engine):
    monkeypatch.setattr(settings, "payment_environment", "test")
    work = await make_work(db_session, user)
    episode = await make_episode(db_session, work, content=doc(PAYWALL, para("본문")))
    purchase, order = await make_purchase(db_session, user, episode)
    order.provider_total_amount = 500
    await db_session.commit()
    return purchase, order, RefundAdapter(test_engine)


@pytest_asyncio.fixture
async def requested(db_session, setup):
    purchase, order, adapter = setup
    summary = await refund_service.create_refund_request(
        db_session, purchase.id, purchase.user_id, RefundRequestCreate(reason="other")
    )
    return summary.id, purchase, order, adapter


async def read(factory, request_id):
    async with factory() as session:
        return await load_refund(session, request_id)


async def decide(factory, requested, action, *, now=None):
    request_id, purchase, _, adapter = requested
    decision_time = now if now is not None else datetime.now(UTC)
    return await refund_service.decide_refund(
        factory,
        adapter,
        request_id,
        purchase.user_id,
        action,
        RefundDecision(),
        clock=lambda: decision_time,
    )


def cancellation(status, cancellation_id="cancel-1"):
    return {"id": cancellation_id, "status": status, "totalAmount": 500}


async def test_environment_and_owner_boundaries(async_client, db_session, user, setup, monkeypatch):
    purchase, _, _ = setup
    url = f"/purchases/{purchase.id}/refund-requests"
    admin_url = "/admin/refund-requests"
    body = {"reason": "technical_issue", "detail": "비공개 문의"}
    no_store(await async_client.post(url, json=body), 401)
    no_store(await async_client.get(admin_url), 401)
    other = User(email="other-refund@example.com", nickname="other", is_email_verified=True)
    db_session.add(other)
    await db_session.commit()
    login(async_client, other.id)
    no_store(await async_client.post(url, json=body), 404)
    login(async_client, user.id)
    no_store(await async_client.get(admin_url), 403)
    monkeypatch.setattr(settings, "payment_environment", "live")
    no_store(await async_client.post(url, json=body), 404)
    monkeypatch.setattr(settings, "payment_environment", "test")
    bad_request = await async_client.post(url, json={**body, "detail": "x" * 1001})
    no_store(bad_request, 422)
    created = await async_client.post(url, json=body)
    no_store(created, 200)
    assert set(created.json()) == {"id", "status", "requested_at"}
    assert (await async_client.post(url, json=body)).json() == created.json()
    history = await async_client.get("/my/purchases")
    no_store(history, 200)
    item = history.json()["items"][0]
    assert item["refund_request"] == created.json()
    assert item["refund_eligible"] is False
    assert item["refund_ineligible_reason"] == "request_open"
    assert body["detail"] not in history.text
    user.role = RoleEnum.OWNER
    await db_session.commit()
    no_store(await async_client.get(admin_url), 403)
    user.totp_confirmed_at = datetime.now(UTC)
    await db_session.commit()
    response = await async_client.get(admin_url)
    no_store(response, 200)
    assert response.json()["total"] == 0
    response = await async_client.get(
        admin_url, params={"environment": "test", "status": "pending"}
    )
    no_store(response, 200)
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["can_approve"]
    assert "notification_payload" not in response.text


@pytest.mark.parametrize("before_edge", [True, False])
async def test_request_eligibility_boundary(db_session, setup, before_edge):
    purchase, _, _ = setup
    edge = purchase.paid_at + timedelta(hours=168)

    def clock():
        return edge - timedelta(microseconds=before_edge)

    if before_edge:
        await refund_service.create_refund_request(
            db_session,
            purchase.id,
            purchase.user_id,
            RefundRequestCreate(reason="other"),
            clock=clock,
        )
    else:
        with pytest.raises(IntentError) as error:
            await refund_service.create_refund_request(
                db_session,
                purchase.id,
                purchase.user_id,
                RefundRequestCreate(reason="other"),
                clock=clock,
            )
        assert error.value.status_code == 409


@pytest.mark.parametrize("outstanding", [False, True])
async def test_same_attempt_replay_after_168h_and_closed_key(
    session_factory, requested, outstanding
):
    request_id, purchase, _, adapter = requested
    initial_time = purchase.paid_at + timedelta(hours=168, seconds=-1)
    if outstanding:
        adapter.error = PortOneApiError(409, "IDEMPOTENCY_OUTSTANDING_REQUEST", retryable=True)
    await decide(session_factory, requested, "approve", now=initial_time)
    await decide(session_factory, requested, "retry", now=initial_time + timedelta(seconds=2))
    assert adapter.posts[0] == adapter.posts[1]
    assert adapter.posts[0]["idempotency_key"] == f"refund_{request_id.hex}_1"
    assert adapter.posts[0]["request"].snapshot() == {
        "storeId": "store-test",
        "reason": "customer_refund",
        "amount": 500,
        "currentCancellableAmount": 500,
        "requester": "CUSTOMER",
    }
    await decide(session_factory, requested, "retry", now=initial_time + timedelta(hours=3))
    current = await read(session_factory, request_id)
    assert len(adapter.posts) == 2
    assert current.order.needs_action_reason == "refund_key_window_closed"
    assert current.purchase.status == "refund_pending"
    assert current.request.cancel_attempt_no == 1


@pytest.mark.parametrize(
    "listing",
    [
        None,
        [],
        [cancellation("REQUESTED")],
        [
            cancellation("FAILED", "different"),
        ],
        [cancellation("unknown")],
    ],
)
async def test_failed_post_requires_current_latest_get(session_factory, requested, listing):
    request_id, _, _, adapter = requested
    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("FAILED"))
    adapter.changes["cancellations"] = listing
    if listing:
        # The first dispatch must see the checkout before any cancellation exists.
        async def set_listing():
            adapter.changes["cancellations"] = listing

        adapter.after_post = set_listing
        adapter.changes["cancellations"] = []
    result = await decide(session_factory, requested, "approve")
    assert result.status == "processing"
    current = await read(session_factory, request_id)
    assert current.order.cancellation_id == "cancel-1"
    assert current.order.cancel_dispatch_token is None
    assert current.purchase.status == "refund_pending"
    await decide(session_factory, requested, "retry")
    assert len(adapter.posts) == 1


async def fail_first_attempt(factory, requested):
    _, _, _, adapter = requested
    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("FAILED"))

    async def set_failed():
        adapter.changes["cancellations"] = [cancellation("FAILED")]

    adapter.after_post = set_failed
    result = await decide(factory, requested, "approve")
    assert result.status == "action_required"
    adapter.after_post = None
    adapter.response = None


async def test_restore_new_attempt_and_authoritative_success(session_factory, requested):
    request_id, _, order, adapter = requested
    await fail_first_attempt(session_factory, requested)
    failed = await read(session_factory, request_id)
    assert failed.order.status == "paid"
    assert failed.purchase.status == "active"
    assert failed.request.notification_status == "none"
    adapter.response = PortOneCancellationSnapshot.from_payload(
        cancellation("SUCCEEDED", "cancel-2")
    )

    async def succeed():
        adapter.changes["cancellations"].append(cancellation("SUCCEEDED", "cancel-2"))

    adapter.after_post = succeed
    approved = await decide(session_factory, requested, "retry")
    assert approved.status == "approved"
    assert approved.cancel_attempt_no == 2
    assert adapter.posts[0]["request"] == adapter.posts[1]["request"]
    assert adapter.posts[1]["idempotency_key"] == f"refund_{request_id.hex}_2"
    assert (
        await sync_payment(session_factory, adapter, order.payment_id, "reconcile") == "cancelled"
    )
    current = await read(session_factory, request_id)
    assert current.order.needs_action_reason is None
    assert current.order.cancel_dispatch_token is None
    assert current.purchase.status == "refunded"
    assert current.purchase.refund_amount == 500
    assert current.request.notification_status == "pending"
    assert current.request.next_notification_at is not None


async def test_lost_dispatch_token_keeps_rights_closed_until_verified_cancelled(
    session_factory, requested
):
    request_id, _, order, adapter = requested
    post_started = asyncio.Event()

    async def post_blocks():
        post_started.set()
        await asyncio.Future()

    adapter.after_post = post_blocks
    task = asyncio.create_task(decide(session_factory, requested, "approve"))
    await asyncio.wait_for(post_started.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    lost = await read(session_factory, request_id)
    assert lost.order.cancel_dispatch_token is not None
    adapter.changes["cancellations"] = [cancellation("FAILED")]
    later = datetime.now(UTC) + timedelta(days=10)
    await sync_payment(
        session_factory, adapter, order.payment_id, PaymentLogSource.RECONCILE, now=later
    )
    current = await read(session_factory, request_id)
    assert current.order.cancel_dispatch_token == lost.order.cancel_dispatch_token
    assert current.purchase.status == "refund_pending"
    assert len(adapter.posts) == 1
    adapter.changes["status"] = "CANCELLED"
    await sync_payment(session_factory, adapter, order.payment_id, "reconcile", now=later)
    current = await read(session_factory, request_id)
    assert current.order.cancel_dispatch_token is None
    assert current.purchase.status == "refunded"
    assert current.request.status == "approved"


def synchronize_decisions(monkeypatch, parties):
    barrier = asyncio.Barrier(parties)

    async def synchronized_load(session, request_id, *, lock=False):
        if lock:
            await barrier.wait()
        return await load_refund(session, request_id, lock=lock)

    monkeypatch.setattr(refund_service, "load_refund", synchronized_load)
    return barrier


async def issue_content(factory, purchase, barrier=None):
    async with factory() as session:
        snapshot = await episode_access_service.load_episode_access(
            purchase.user_id, purchase.episode_id, session
        )
        assert snapshot.access.purchase_id == purchase.id
        if barrier is not None:
            await barrier.wait()
        await _confirm_full_issue(purchase.episode_id, purchase.user_id, snapshot, session)


@pytest.mark.parametrize("action", ["approve", "retry"])
async def test_first_issue_and_refund_have_one_winner(
    session_factory,
    requested,
    action,
    monkeypatch,
):
    request_id, purchase, _, adapter = requested
    if action == "retry":
        await fail_first_attempt(session_factory, requested)
    prior_posts = len(adapter.posts)
    barrier = synchronize_decisions(monkeypatch, 2)
    results = await asyncio.wait_for(
        asyncio.gather(
            issue_content(session_factory, purchase, barrier),
            decide(session_factory, requested, action),
            return_exceptions=True,
        ),
        timeout=10,
    )
    current = await read(session_factory, request_id)
    issue, refund = results
    if isinstance(issue, EpisodeAccessConflictError):
        assert refund.status == "processing"
        assert current.purchase.first_viewed_at is None
        assert current.purchase.status == "refund_pending"
        assert len(adapter.posts) == prior_posts + 1
    else:
        assert issue is None
        assert isinstance(refund, IntentError)
        assert refund.status_code == 409
        assert current.purchase.first_viewed_at is not None
        assert current.purchase.status == "active"
        assert current.request.status == ("rejected" if action == "retry" else "pending")
        assert len(adapter.posts) == prior_posts


@pytest.mark.parametrize("action", ["approve", "retry"])
async def test_owner_retry_or_approve_vs_reject(
    session_factory,
    requested,
    action,
    monkeypatch,
):
    request_id, purchase, _, adapter = requested
    if action == "retry":
        await fail_first_attempt(session_factory, requested)
        await issue_content(session_factory, purchase)
    prior_posts = len(adapter.posts)
    synchronize_decisions(monkeypatch, 2)
    results = await asyncio.wait_for(
        asyncio.gather(
            decide(session_factory, requested, action),
            decide(session_factory, requested, "reject"),
            return_exceptions=True,
        ),
        timeout=10,
    )
    assert any(isinstance(result, IntentError) and result.status_code == 409 for result in results)
    current = await read(session_factory, request_id)
    if current.request.status == "processing":
        assert action == "approve"
        assert len(adapter.posts) == prior_posts + 1
    else:
        assert current.request.status == "rejected"
        assert current.purchase.status == "active"
        assert len(adapter.posts) == prior_posts
        assert current.request.notification_status == "pending"
        async with session_factory() as session:
            rejected_events = (
                await session.exec(
                    select(PaymentLog).where(
                        PaymentLog.payment_order_id == current.order.id,
                        PaymentLog.event_type == "refund_rejected",
                    )
                )
            ).all()
        assert len(rejected_events) == 1


async def test_prior_attempt_response_cannot_restore_new_attempt(session_factory, requested):
    request_id, _, _, adapter = requested
    await fail_first_attempt(session_factory, requested)
    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("FAILED"))
    result = await decide(session_factory, requested, "retry")
    assert result.status == "processing"
    assert result.cancel_attempt_no == 2
    current = await read(session_factory, request_id)
    assert current.order.cancellation_id is None
    assert current.order.cancel_dispatch_token is None
    assert current.purchase.status == "refund_pending"
    assert len(adapter.posts) == 2


async def test_late_post_reply_is_ignored_after_reconcile_finalizes(session_factory, requested):
    request_id, _, order, adapter = requested
    entered, release = asyncio.Event(), asyncio.Event()

    async def wait_for_reconcile():
        entered.set()
        await release.wait()

    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("FAILED"))
    adapter.after_post = wait_for_reconcile
    approving = asyncio.create_task(decide(session_factory, requested, "approve"))
    try:
        await asyncio.wait_for(entered.wait(), timeout=5)
        adapter.changes["status"] = "CANCELLED"
        assert (
            await sync_payment(session_factory, adapter, order.payment_id, "reconcile")
            == "cancelled"
        )
    finally:
        release.set()
        result = await asyncio.wait_for(approving, timeout=5)
    assert result.status == "approved"
    current = await read(session_factory, request_id)
    assert current.order.cancellation_id is None
    assert current.order.cancel_dispatch_token is None
    assert current.purchase.status == "refunded"
    assert len(adapter.posts) == 1


async def test_concurrent_retry_reserves_only_one_post(session_factory, requested):
    request_id, _, _, adapter = requested
    await decide(session_factory, requested, "approve")
    barrier = asyncio.Barrier(2)
    adapter.hook = barrier.wait
    results = await asyncio.wait_for(
        asyncio.gather(
            decide(session_factory, requested, "retry"),
            decide(session_factory, requested, "retry"),
            return_exceptions=True,
        ),
        timeout=10,
    )
    assert (
        sum(isinstance(result, IntentError) and result.status_code == 409 for result in results)
        == 1
    )
    assert len(adapter.posts) == 2
    assert adapter.posts[0] == adapter.posts[1]
    current = await read(session_factory, request_id)
    assert current.request.cancel_attempt_no == 1
    assert current.purchase.status == "refund_pending"


async def test_requested_cancellation_restores_only_after_reconcile_sees_failed(
    session_factory,
    requested,
):
    request_id, _, order, adapter = requested
    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("REQUESTED"))

    async def set_requested():
        adapter.changes["cancellations"] = [cancellation("REQUESTED")]

    adapter.after_post = set_requested
    result = await decide(session_factory, requested, "approve")
    assert result.status == "processing"
    assert (
        await sync_payment(session_factory, adapter, order.payment_id, "webhook")
        == "cancel_pending"
    )
    adapter.changes["cancellations"] = [cancellation("FAILED")]
    assert await sync_payment(session_factory, adapter, order.payment_id, "reconcile") == "paid"
    current = await read(session_factory, request_id)
    assert current.request.status == "action_required"
    assert current.purchase.status == "active"
    assert len(adapter.posts) == 1


async def test_expired_action_required_retry_resolves_without_new_post(session_factory, requested):
    request_id, purchase, _, adapter = requested
    await fail_first_attempt(session_factory, requested)
    edge = purchase.paid_at + timedelta(hours=168)
    with pytest.raises(IntentError) as error:
        await decide(session_factory, requested, "retry", now=edge)
    assert error.value.status_code == 409
    current = await read(session_factory, request_id)
    assert current.request.status == "rejected"
    assert current.request.resolution_reason == "window_expired"
    assert current.request.notification_status == "pending"
    assert current.purchase.status == "active"
    assert len(adapter.posts) == 1


@pytest.mark.parametrize("action", ["reject", "retry"])
@pytest.mark.parametrize("reason", ["viewed", "window_expired"])
async def test_closed_failed_refund_leaves_payment_action_list(
    session_factory, requested, action, reason
):
    request_id, purchase, order, adapter = requested
    await fail_first_attempt(session_factory, requested)
    async with session_factory() as session:
        assert (await get_payment_actions(session, "test", 1, None)).total == 1
    now = datetime.now(UTC)
    if reason == "viewed":
        async with session_factory() as session, session.begin():
            current = await load_refund(session, request_id, lock=True)
            current.purchase.first_viewed_at = now
    else:
        now = purchase.paid_at + timedelta(hours=168)
    if action == "retry":
        with pytest.raises(IntentError) as error:
            await decide(session_factory, requested, action, now=now)
        assert error.value.status_code == 409
    else:
        assert (await decide(session_factory, requested, action, now=now)).status == "rejected"
    current = await read(session_factory, request_id)
    assert current.request.status == "rejected"
    assert current.request.resolution_reason == reason
    assert current.request.notification_status == "pending"
    assert current.order.status == "paid"
    assert current.purchase.status == "active"
    assert current.order.needs_action_reason is None
    assert current.order.cancellation_id == "cancel-1"
    assert len(adapter.posts) == 1
    async with session_factory() as session:
        assert (await get_payment_actions(session, "test", 1, None)).total == 0
    adapter.changes.update(
        paidAt=purchase.paid_at.isoformat(),
        channel={"type": "TEST", "key": "channel-test"},
    )
    assert await sync_payment(session_factory, adapter, order.payment_id, "reconcile") == "paid"
    async with session_factory() as session:
        assert (await get_payment_actions(session, "test", 1, None)).total == 0


async def test_commit_failure_after_successful_post_is_recovered_from_latest_get(
    session_factory,
    requested,
):
    request_id, _, order, adapter = requested
    adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("SUCCEEDED"))
    failures = []

    async def record_provider_success():
        adapter.changes["status"] = "CANCELLED"

    def fail_result_commit(session):
        if not failures and any(
            isinstance(row, PaymentLog) and row.event_type == "refund_cancel_response"
            for row in session.new
        ):
            failures.append(True)
            raise SQLAlchemyError("injected refund result commit failure")

    adapter.after_post = record_provider_success
    event.listen(Session, "before_commit", fail_result_commit)
    try:
        with pytest.raises(SQLAlchemyError, match="injected refund result"):
            await decide(session_factory, requested, "approve")
    finally:
        event.remove(Session, "before_commit", fail_result_commit)

    pending = await read(session_factory, request_id)
    assert failures == [True]
    assert pending.request.status == "processing"
    assert pending.request.notification_status == "none"
    assert pending.order.cancel_dispatch_token is not None
    assert pending.order.cancellation_id is None
    assert pending.order.status == "cancel_pending"
    assert pending.purchase.status == "refund_pending"
    assert len(adapter.posts) == 1

    assert (
        await sync_payment(session_factory, adapter, order.payment_id, "reconcile") == "cancelled"
    )
    recovered = await read(session_factory, request_id)
    assert recovered.request.status == "approved"
    assert recovered.request.notification_status == "pending"
    assert recovered.request.next_notification_at is not None
    assert recovered.order.cancel_dispatch_token is None
    assert recovered.purchase.status == "refunded"
    assert recovered.purchase.refund_amount == 500
    assert len(adapter.posts) == 1


async def test_owner_approve_endpoint_returns_public_decision_and_releases_auth_session(
    api,
    db_session,
    user,
    requested,
    monkeypatch,
):
    request_id, _, _, adapter = requested
    url = f"/admin/refund-requests/{request_id}/approve"
    body = {"admin_note": "승인 메모"}

    @asynccontextmanager
    async def use_provider(secret):
        assert not db_session.in_transaction()
        yield adapter

    async def assert_auth_session_closed():
        assert not db_session.in_transaction()

    monkeypatch.setattr(settings, "portone_v2_api_secret", SecretStr("refund-unit-test"))
    monkeypatch.setattr(admin_refunds, "PortOneRestAdapter", use_provider)
    adapter.hook = assert_auth_session_closed
    adapter.after_post = assert_auth_session_closed

    no_store(await api.post(url, json=body), 401)
    login(api, user.id)
    no_store(await api.post(url, json=body), 403)
    user.role = RoleEnum.OWNER
    await db_session.commit()
    no_store(await api.post(url, json=body), 403)
    assert adapter.posts == []

    user.totp_confirmed_at = datetime.now(UTC)
    await db_session.commit()
    db_session.expire_all()
    response = await api.post(url, json=body)
    no_store(response, 200)
    result = response.json()
    assert result["id"] == str(request_id)
    assert result["status"] == "processing"
    assert result["cancel_attempt_no"] == 1
    assert result["admin_note"] == body["admin_note"]
    assert result["can_approve"] is False
    assert "notification_payload" not in result
    assert "cancel_request_snapshot" not in result
    assert len(adapter.posts) == 1


@pytest.mark.parametrize("entry", ["dispatch", "after_post", "owner_retry", "sync"])
@pytest.mark.parametrize("rollback", [False, True])
async def test_refund_quarantine_reports_only_committed_anomaly_once(
    session_factory,
    requested,
    entry,
    rollback,
    caplog,
):
    request_id, purchase, order, adapter = requested
    private_provider_value = "private-provider-customer-address@example.test"

    def wrong_payment():
        adapter.changes["storeId"] = private_provider_value

    async def observe():
        if entry == "dispatch":
            wrong_payment()
            return await decide(session_factory, requested, "approve")
        if entry == "after_post":

            async def after_post():
                wrong_payment()

            adapter.after_post = after_post
            adapter.response = PortOneCancellationSnapshot.from_payload(cancellation("REQUESTED"))
            return await decide(session_factory, requested, "approve")
        wrong_payment()
        if entry == "owner_retry":
            with pytest.raises(IntentError) as error:
                await decide(session_factory, requested, "retry")
            assert error.value.status_code == 409
            return
        assert (
            await sync_payment(session_factory, adapter, order.payment_id, "reconcile")
            == "review_required"
        )

    async def prepare():
        if entry == "owner_retry":
            await fail_first_attempt(session_factory, requested)
        elif entry == "sync":
            await decide(session_factory, requested, "approve")

    failures = []

    def fail_quarantine_commit(session):
        if not failures and any(
            isinstance(row, PaymentLog) and row.event_type == "refund_review_required"
            for row in session.new
        ):
            failures.append(True)
            raise SQLAlchemyError("injected quarantine commit failure")

    def anomalies():
        return [record for record in caplog.records if record.msg == "payment_sync_anomaly"]

    await prepare()
    if rollback:
        event.listen(Session, "before_commit", fail_quarantine_commit)
        try:
            with pytest.raises(SQLAlchemyError, match="injected quarantine commit failure"):
                await observe()
        finally:
            event.remove(Session, "before_commit", fail_quarantine_commit)
        assert failures == [True]
        assert not anomalies()
        pending = await read(session_factory, request_id)
        assert pending.order.status in {"paid", "cancel_pending"}
        assert pending.purchase.status in {"active", "refund_pending"}
        assert (
            await sync_payment(session_factory, adapter, order.payment_id, "admin")
            == "review_required"
        )
    else:
        await observe()
    assert (
        await sync_payment(session_factory, adapter, order.payment_id, "reconcile")
        == "review_required"
    )
    (record,) = anomalies()
    assert record.levelname == "ERROR"
    assert record.payment_order_id == str(order.id)
    assert record.from_status == ("paid" if entry == "owner_retry" else "cancel_pending")
    assert record.to_status == "review_required"
    assert record.failure_code == "refund_payment_mismatch"
    assert private_provider_value not in repr(record.__dict__)
    assert str(purchase.user_id) not in repr(record.__dict__)
