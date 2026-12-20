import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import event

from src.config import settings
from src.models.refund import RefundRequest
from src.services import email_service
from src.services import refund_notification_service as notifications
from src.services.payment_intent_service import IntentError
from tests.factories import make_episode, make_purchase, make_work
from tests.test_payment_entrypoints import Provider

NOW = datetime(2026, 12, 5, tzinfo=UTC)


@pytest_asyncio.fixture
async def refund(db_session, user):
    episode = await make_episode(db_session, await make_work(db_session, user))
    purchase, _ = await make_purchase(db_session, user, episode)
    request = RefundRequest(
        purchase_id=purchase.id,
        requested_by=user.id,
        resolved_by=user.id,
        reason="other",
        detail="private-detail",
        admin_note="private-admin-note",
        status="approved",
        resolved_at=NOW,
        notification_status="pending",
        next_notification_at=NOW,
    )
    db_session.add(request)
    await db_session.commit()
    return request


async def current(factory, request_id):
    async with factory() as session:
        return await session.get(RefundRequest, request_id)


async def update(factory, request_id, **fields):
    async with factory() as session, session.begin():
        request = await session.get(RefundRequest, request_id)
        for key, value in fields.items():
            setattr(request, key, value)


@pytest.mark.parametrize("accepted,status", [(True, "sent"), (False, "pending")])
async def test_worker_attempts_pending_after_restart(
    session_factory, test_engine, refund, user, monkeypatch, accepted, status
):
    provider = Provider()
    event.listen(test_engine.sync_engine, "checkout", provider.checkout)
    event.listen(test_engine.sync_engine, "checkin", provider.checkin)
    calls = []

    async def sender(payload, key):
        assert asyncio.current_task() not in provider.connections.values()
        calls.append((payload, key))
        persisted = await current(session_factory, refund.id)
        assert persisted.notification_payload == payload
        assert persisted.notification_claim_token
        assert persisted.notification_attempts == 1
        return accepted

    monkeypatch.setattr(notifications, "send_refund_result_email", sender)
    try:
        assert await notifications.process_refund_notifications(session_factory, now=NOW) == 1
        assert await notifications.process_refund_notifications(session_factory, now=NOW) == 0
    finally:
        event.remove(test_engine.sync_engine, "checkout", provider.checkout)
        event.remove(test_engine.sync_engine, "checkin", provider.checkin)

    payload, key = calls[0]
    assert key == f"refund-result/{refund.id}/0"
    assert payload["to"] == [user.email]
    assert "승인" in payload["subject"]
    assert "private-" not in payload["html"]

    persisted = await current(session_factory, refund.id)
    assert persisted.notification_status == status
    assert persisted.notification_claim_token is None
    assert persisted.notified_at == (NOW if accepted else None)
    assert persisted.notification_payload == (None if accepted else payload)
    assert persisted.next_notification_at == (None if accepted else NOW + timedelta(minutes=1))
    if accepted:
        assert (
            await notifications.send_refund_notification(
                session_factory, refund.id, now=NOW + timedelta(days=2)
            )
            == "skipped"
        )
        assert len(calls) == 1


async def test_backoff_attempt_limit_exact_body_and_explicit_retry(
    session_factory, refund, user, monkeypatch
):
    sender = AsyncMock(return_value=False)
    monkeypatch.setattr(notifications, "send_refund_result_email", sender)
    now = NOW
    for attempt in range(1, 6):
        outcome = await notifications.send_refund_notification(session_factory, refund.id, now=now)
        request = await current(session_factory, refund.id)
        assert request.notification_attempts == attempt
        if attempt == 1:
            monkeypatch.setattr(settings, "email_from", "New sender <new@example.com>")
        if attempt < 5:
            assert outcome == "pending"
            assert request.next_notification_at == now + timedelta(minutes=2 ** (attempt - 1))
            now = request.next_notification_at
        else:
            assert outcome == "action_required"
            assert request.next_notification_at is None
            assert request.notification_payload is None

    assert sender.await_count == 5
    assert all(call == sender.await_args_list[0] for call in sender.await_args_list)
    assert await notifications.process_refund_notifications(session_factory, now=now) == 0
    sender.return_value = True
    request = await notifications.retry_refund_notification(
        session_factory, refund.id, user.id, now=now
    )
    payload, key = sender.await_args.args
    assert payload["from"] == "New sender <new@example.com>"
    assert key == f"refund-result/{refund.id}/1"
    assert request.notification_status == "sent"
    assert request.notification_attempts == 1
    assert request.notification_first_attempt_at == now
    with pytest.raises(IntentError) as error:
        await notifications.retry_refund_notification(session_factory, refund.id, user.id, now=now)
    assert error.value.status_code == 409
    assert sender.await_count == 6


@pytest.mark.parametrize("age", [timedelta(minutes=5), timedelta(hours=24)])
async def test_abandoned_claim_window(session_factory, refund, age):
    sender = AsyncMock(return_value=True)
    payload = {
        "from": "old@example.com",
        "to": ["old@example.com"],
        "subject": "fixed",
        "html": "x",
    }
    await update(
        session_factory,
        refund.id,
        notification_first_attempt_at=NOW,
        notification_claimed_at=NOW,
        notification_claim_token=refund.id,
        notification_attempts=1,
        notification_payload=payload,
    )
    assert (
        await notifications.send_refund_notification(
            session_factory, refund.id, now=NOW + timedelta(minutes=4), sender=sender
        )
        == "skipped"
    )
    result = await notifications.send_refund_notification(
        session_factory, refund.id, now=NOW + age, sender=sender
    )
    if age == timedelta(minutes=5):
        sender.assert_awaited_once_with(payload, f"refund-result/{refund.id}/0")
        assert result == "sent"
    else:
        sender.assert_not_awaited()
        assert result == "action_required"


async def test_stale_claim_completion_cannot_overwrite_new_generation(
    session_factory, refund, user, monkeypatch
):
    later = NOW + timedelta(hours=24)
    next_sender = AsyncMock(return_value=False)
    monkeypatch.setattr(notifications, "send_refund_result_email", next_sender)

    async def old_sender(payload, key):
        assert key == f"refund-result/{refund.id}/0"
        assert (
            await notifications.send_refund_notification(session_factory, refund.id, now=later)
            == "action_required"
        )
        request = await notifications.retry_refund_notification(
            session_factory, refund.id, user.id, now=later
        )
        assert request.notification_status == "pending"
        return True

    assert (
        await notifications.send_refund_notification(
            session_factory, refund.id, sender=old_sender, now=NOW
        )
        == "skipped"
    )
    request = await current(session_factory, refund.id)
    assert request.notification_status == "pending"
    assert request.notification_attempts == 1
    assert request.notification_generation == 1
    assert request.notified_at is None
    assert next_sender.await_args.args[1] == f"refund-result/{refund.id}/1"


async def test_missing_provider_key_is_retried(session_factory, refund, monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", SecretStr(""))
    client = AsyncMock(side_effect=AssertionError("network should never be opened"))
    monkeypatch.setattr(email_service.httpx, "AsyncClient", client)
    result = await notifications.send_refund_notification(session_factory, refund.id, now=NOW)
    assert result == "pending"
    client.assert_not_called()
    assert (await current(session_factory, refund.id)).notified_at is None


@pytest.mark.parametrize("code,expected", [(200, True), (302, False), (500, False)])
async def test_strict_sender_resend_http_boundary(monkeypatch, code, expected):
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("mock-resend"))
    payload = {"from": "sender@example.com", "to": ["reader@example.com"]}
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(code)

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        email_service.httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(handle), **kwargs),
    )
    assert await email_service.send_refund_result_email(payload, "dedupe-key") is expected
    assert calls[0].headers["idempotency-key"] == "dedupe-key"
    assert calls[0].headers["authorization"] == "Bearer mock-resend"
