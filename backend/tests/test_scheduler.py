"""스케줄러 잡 테스트 (M1.5 E1, ADM-04 + #57).

잡 본체(session 주입 순수 함수)에 conftest test_engine 세션을 직접 주입해
검증한다 - APScheduler 기동 없이 잡 로직만(트리거·리스너는 라이브러리 영역).
published_at/expires_at은 timestamptz라 픽스처 시각은 전부 tz-aware(UTC)로
구성한다(naive는 asyncpg에서 어긋남 - MISTAKES).
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from fastapi import BackgroundTasks
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.lib.scheduler import cleanup_expired_tokens, publish_due_episodes
from src.models.user import (
    EmailVerification,
    PasswordReset,
    RefreshToken,
    SignupEmailVerification,
    TrustedDevice,
    User,
)
from src.models.work import Episode, Work
from src.services import signup_service
from tests.factories import PAYWALL, doc, img, make_episode, make_work, para


def _past(minutes: int = 5) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)


def _future(days: int = 1) -> datetime:
    return datetime.now(UTC) + timedelta(days=days)


@pytest_asyncio.fixture
async def work(db_session: AsyncSession, user: User) -> Work:
    w = Work(title="스케줄러 작품", author_id=user.id)
    db_session.add(w)
    await db_session.commit()
    await db_session.refresh(w)
    return w


async def _make_episode(
    session: AsyncSession,
    work: Work,
    no: int,
    *,
    published_at: datetime | None,
    is_published: bool = False,
    pages: int = 1,
    first_published_at: datetime | None = None,
) -> Episode:
    # F3 재설계: 공개 가드의 기준은 content 문서(pages=0 = EMPTY_DOC = 빈 본문).
    # no는 키·제목 구분용 파라미터(회차 번호 폐기 이후 도메인 필드 아님) - db_session
    # teardown이 매 테스트마다 전 테이블을 지우므로 이 결정적 매핑으로 유니크 충분.
    keys = [f"works/{work.id}/episodes/{no}/{i}.webp" for i in range(pages)]
    ep = Episode(
        work_id=work.id,
        public_id=10_000_000 + no,
        sort_order=no,
        title=f"{no}화",
        image_keys=keys,
        content={
            "type": "doc",
            "content": [{"type": "image", "attrs": {"key": k}} for k in keys],
        },
        is_published=is_published,
        published_at=published_at,
        first_published_at=first_published_at,
    )
    session.add(ep)
    await session.commit()
    await session.refresh(ep)
    return ep


# ---------------------------------------------------------------------------
# 공개 전환 잡
# ---------------------------------------------------------------------------


async def test_publish_due_past_episode(db_session: AsyncSession, work: Work):
    # DoD: 과거 시각 예약도 다음 틱에 공개된다
    ep = await _make_episode(db_session, work, 1, published_at=_past())
    assert await publish_due_episodes(db_session) == 1
    await db_session.refresh(ep)
    assert ep.is_published is True
    assert ep.published_at is not None  # 공개 시각 데이터로 보존(NULL 리셋 안 함)


async def test_publish_due_stamps_first_published_at(db_session: AsyncSession, work: Work):
    # E3: 최초 공개 시각 스탬프. 예약 목표 시각보다 실제 전환이 나중이므로 둘을
    # 구분해, first_published_at에 published_at을 복사하는 회귀를 잡는다.
    ts = _past()
    ep = await _make_episode(db_session, work, 1, published_at=ts)
    assert ep.first_published_at is None
    assert await publish_due_episodes(db_session) == 1
    await db_session.refresh(ep)
    assert ep.first_published_at is not None
    assert ep.first_published_at > ts


async def test_delayed_publish_stamps_actual_first_published_at(
    db_session: AsyncSession, work: Work
):
    # 빈 본문으로 예약 시각을 넘긴 뒤 나중에 본문이 생기는 경로. 첫 실행은 공개를
    # 보류하고, 실제 공개 전환 시각은 과거 예약 목표 시각과 달라야 한다.
    ts = _past(minutes=100)
    ep = await _make_episode(db_session, work, 1, published_at=ts, pages=0)
    assert await publish_due_episodes(db_session) == 0
    assert ep.first_published_at is None

    ep.content = {"type": "doc", "content": [{"type": "paragraph"}]}
    db_session.add(ep)
    await db_session.commit()

    assert await publish_due_episodes(db_session) == 1
    await db_session.refresh(ep)
    assert ep.published_at == ts
    assert ep.first_published_at is not None
    assert ep.first_published_at > ts


async def test_publish_due_keeps_existing_first_published_at(db_session: AsyncSession, work: Work):
    # E3: 이미 first_published_at이 있으면(예: 과거 백필) 스케줄러가 덮어쓰지 않는다
    # (coalesce) - 시작값(과거 고정 시각) ≠ 새 published_at 시각이라 판별력 있음.
    original = _past(minutes=100)
    ts = _past()
    ep = await _make_episode(db_session, work, 1, published_at=ts, first_published_at=original)
    assert await publish_due_episodes(db_session) == 1
    await db_session.refresh(ep)
    assert ep.first_published_at == original


async def test_future_reservation_stays_draft(db_session: AsyncSession, work: Work):
    ep = await _make_episode(db_session, work, 1, published_at=_future())
    assert await publish_due_episodes(db_session) == 0
    await db_session.refresh(ep)
    assert ep.is_published is False


async def test_empty_draft_reservation_not_published(db_session: AsyncSession, work: Work):
    # D3 인계 + F3: 빈 본문(EMPTY_DOC) draft는 예약 시각이 지나도 공개하지 않는다
    ep = await _make_episode(db_session, work, 1, published_at=_past(), pages=0)
    assert await publish_due_episodes(db_session) == 0
    await db_session.refresh(ep)
    assert ep.is_published is False


async def test_plain_draft_untouched(db_session: AsyncSession, work: Work):
    # published_at NULL(예약 없음) draft는 폴링 대상이 아니다
    ep = await _make_episode(db_session, work, 1, published_at=None)
    assert await publish_due_episodes(db_session) == 0
    await db_session.refresh(ep)
    assert ep.is_published is False


async def test_second_run_idempotent(db_session: AsyncSession, work: Work):
    # 멱등: 한 번 공개된 행은 폴링 대상에서 영구히 빠진다(중복 발화 무해)
    await _make_episode(db_session, work, 1, published_at=_past())
    assert await publish_due_episodes(db_session) == 1
    assert await publish_due_episodes(db_session) == 0


async def test_due_publish_skips_legacy_zero_price_paywalls_only(db_session, work, user):
    zero_base = await make_work(db_session, user, episode_base_price=0)
    at = _past()
    key = "works/w/episodes/e/paid.webp"
    paid = doc(para("무료"), PAYWALL, para("유료"), img(key))
    blocked = [
        await make_episode(
            db_session,
            parent,
            content=paid,
            image_keys=[key],
            price=price,
            is_free=True,
            is_published=False,
            published_at=at,
        )
        for parent, price in [(work, 0), (zero_base, None)]
    ]
    payable = await make_episode(
        db_session,
        zero_base,
        content=paid,
        image_keys=[key],
        price=500,
        is_published=False,
        published_at=at,
    )
    free = await make_episode(
        db_session,
        zero_base,
        content=doc(para("무료"), img(key), PAYWALL, para(" ")),
        image_keys=[key],
        is_free=False,
        is_published=False,
        published_at=at,
    )

    assert await publish_due_episodes(db_session) == 2
    assert await publish_due_episodes(db_session) == 0
    for episode in blocked:
        await db_session.refresh(episode)
        assert episode.is_published is False
        assert episode.published_at == at
        assert episode.first_published_at is None
        assert episode.content == paid
    for episode in (payable, free):
        await db_session.refresh(episode)
        assert episode.is_published is True
        assert episode.first_published_at > at


async def test_deleted_episode_not_republished(db_session: AsyncSession, work: Work):
    # #85 가드. soft delete는 published_at도 NULL로 밀어서 정상 경로로는 "삭제됐는데
    # 예약이 남은" 이 상태가 안 만들어진다 - 그래서 행을 직접 만들어 deleted_at 조건
    # 자체를 검증한다. 이 잡은 비공개→공개를 자동으로 뒤집는 유일한 경로고 그 전환은
    # 되돌릴 수 없으니, 삭제 정책이 바뀌어도 가드가 살아 있는지 여기서 잡아야 한다.
    ep = await _make_episode(db_session, work, 1, published_at=_past())
    ep.deleted_at = datetime.now(UTC)
    db_session.add(ep)
    await db_session.commit()

    assert await publish_due_episodes(db_session) == 0
    await db_session.refresh(ep)
    assert ep.is_published is False


# ---------------------------------------------------------------------------
# 만료 토큰 cleanup 잡 (#57)
# ---------------------------------------------------------------------------


def _refresh(user: User, *, expires_at: datetime, revoked_at: datetime | None = None):
    return RefreshToken(
        user_id=user.id,
        token_hash=f"hash-{uuid.uuid4().hex}",  # UNIQUE 인덱스 - 행마다 고유값
        expires_at=expires_at,
        original_issued_at=_past(minutes=60),
        revoked_at=revoked_at,
    )


async def test_cleanup_deletes_expired_keeps_valid_and_revoked(
    db_session: AsyncSession, user: User
):
    expired = _refresh(user, expires_at=_past())
    valid = _refresh(user, expires_at=_future())
    # revoked라도 미만료면 보존 - 회전 재사용 탐지(M1 C4)의 근거 데이터
    revoked_unexpired = _refresh(user, expires_at=_future(), revoked_at=_past())
    db_session.add_all([expired, valid, revoked_unexpired])
    await db_session.commit()

    deleted = await cleanup_expired_tokens(db_session)

    assert deleted["refresh_tokens"] == 1
    remaining = {t.token_hash for t in (await db_session.exec(select(RefreshToken))).all()}
    assert remaining == {valid.token_hash, revoked_unexpired.token_hash}


async def test_cleanup_covers_trusted_devices_and_email_verifications(
    db_session: AsyncSession, user: User
):
    db_session.add_all(
        [
            TrustedDevice(user_id=user.id, token_hash=f"td-{uuid.uuid4().hex}", expires_at=_past()),
            TrustedDevice(
                user_id=user.id, token_hash=f"td-{uuid.uuid4().hex}", expires_at=_future()
            ),
            EmailVerification(user_id=user.id, token=f"ev-{uuid.uuid4().hex}", expires_at=_past()),
            EmailVerification(
                user_id=user.id, token=f"ev-{uuid.uuid4().hex}", expires_at=_future()
            ),
        ]
    )
    await db_session.commit()

    deleted = await cleanup_expired_tokens(db_session)

    assert deleted["trusted_devices"] == 1
    assert deleted["email_verifications"] == 1


async def test_cleanup_password_resets_keeps_unexpired_cooldown_row(
    db_session: AsyncSession, user: User
):
    expired = PasswordReset(
        user_id=user.id,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        credential_tag=uuid.uuid4().hex + uuid.uuid4().hex,
        expires_at=_past(),
        used_at=_past(),
    )
    valid = PasswordReset(
        user_id=user.id,
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        credential_tag=uuid.uuid4().hex + uuid.uuid4().hex,
        expires_at=_future(),
        used_at=_past(),
    )
    db_session.add_all([expired, valid])
    await db_session.commit()

    deleted = await cleanup_expired_tokens(db_session)

    assert deleted["password_resets"] == 1
    assert (await db_session.exec(select(PasswordReset))).all() == [valid]


def _signup_verification(
    email: str,
    *,
    expires_at: datetime,
    last_sent_at: datetime,
    proof_expires_at: datetime | None = None,
    used_at: datetime | None = None,
) -> SignupEmailVerification:
    return SignupEmailVerification(
        email=email,
        challenge_id=uuid.uuid4(),
        token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        expires_at=expires_at,
        last_sent_at=last_sent_at,
        proof_hash=(uuid.uuid4().hex + uuid.uuid4().hex) if proof_expires_at else None,
        proof_expires_at=proof_expires_at,
        used_at=used_at,
    )


async def test_cleanup_signup_verifications_respects_all_lifetimes_and_is_idempotent(
    db_session: AsyncSession,
):
    now = datetime.now(UTC)
    old_send = now - signup_service.RESEND_COOLDOWN - timedelta(seconds=1)
    expired = now - timedelta(seconds=1)
    future = now + timedelta(minutes=5)
    rows = [
        _signup_verification(
            "expired-unused@example.com", expires_at=expired, last_sent_at=old_send
        ),
        _signup_verification(
            "completed-old@example.com",
            expires_at=expired,
            last_sent_at=old_send,
            proof_expires_at=expired,
            used_at=expired,
        ),
        _signup_verification("active-code@example.com", expires_at=future, last_sent_at=old_send),
        _signup_verification(
            "active-proof@example.com",
            expires_at=expired,
            last_sent_at=old_send,
            proof_expires_at=future,
        ),
        _signup_verification(
            "expired-proof-active-code@example.com",
            expires_at=future,
            last_sent_at=old_send,
            proof_expires_at=expired,
        ),
        _signup_verification("recent-cooldown@example.com", expires_at=expired, last_sent_at=now),
    ]
    db_session.add_all(rows)
    await db_session.commit()

    deleted = await cleanup_expired_tokens(db_session)

    assert deleted["signup_email_verifications"] == 2
    remaining = {
        row.email for row in (await db_session.exec(select(SignupEmailVerification))).all()
    }
    assert remaining == {
        "active-code@example.com",
        "active-proof@example.com",
        "expired-proof-active-code@example.com",
        "recent-cooldown@example.com",
    }
    second = await cleanup_expired_tokens(db_session)
    assert second["signup_email_verifications"] == 0


async def test_cleanup_signup_verification_releases_email_but_keeps_recent_cooldown(
    db_session: AsyncSession,
):
    now = datetime.now(UTC)
    db_session.add_all(
        [
            _signup_verification(
                "released@example.com",
                expires_at=now - timedelta(seconds=1),
                last_sent_at=now - signup_service.RESEND_COOLDOWN - timedelta(seconds=1),
            ),
            _signup_verification(
                "cooldown@example.com",
                expires_at=now - timedelta(seconds=1),
                last_sent_at=now,
            ),
        ]
    )
    await db_session.commit()

    await cleanup_expired_tokens(db_session)

    released_tasks = BackgroundTasks()
    await signup_service.send_verification("released@example.com", db_session, released_tasks)
    assert len(released_tasks.tasks) == 1
    with pytest.raises(signup_service.SignupCooldownError):
        await signup_service.send_verification(
            "cooldown@example.com", db_session, BackgroundTasks()
        )


def test_webhook_worker_is_registered_without_starting_scheduler():
    from src.lib import scheduler as jobs

    scheduler = jobs.create_scheduler()
    job = scheduler.get_job("payment_webhook_receipts")
    assert job is not None
    assert job.func is jobs._run_payment_webhook_job
    assert job.trigger.interval == timedelta(seconds=15)
    assert job.next_run_time is not None
    assert scheduler.running is False
    assert scheduler._job_defaults["max_instances"] == 1
    assert scheduler._job_defaults["coalesce"] is True


async def test_webhook_worker_skips_unconfigured_provider(monkeypatch):
    from pydantic import SecretStr

    from src.lib import scheduler as jobs

    monkeypatch.setattr(jobs.settings, "portone_v2_api_secret", SecretStr(""))

    def unexpected(*args):
        raise AssertionError("설정이 없으면 provider나 DB에 접근하지 않는다")

    monkeypatch.setattr(jobs, "PortOneRestAdapter", unexpected)
    monkeypatch.setattr(jobs, "async_session_maker", unexpected)
    await jobs._run_payment_webhook_job()


async def test_webhook_worker_uses_factory_and_closes_provider(monkeypatch):
    from unittest.mock import AsyncMock

    from pydantic import SecretStr

    from src.lib import scheduler as jobs

    factory = object()
    adapter = AsyncMock()
    adapter.__aenter__.return_value = adapter
    process = AsyncMock()
    monkeypatch.setattr(jobs.settings, "portone_v2_api_secret", SecretStr("scheduler-test"))
    monkeypatch.setattr(jobs, "async_session_maker", factory)
    monkeypatch.setattr(jobs, "PortOneRestAdapter", lambda secret: adapter)
    monkeypatch.setattr(jobs, "process_webhook_receipts", process)
    await jobs._run_payment_webhook_job()
    process.assert_awaited_once_with(factory, adapter)
    adapter.__aexit__.assert_awaited_once()


def test_reconciliation_worker_registered_with_immediate_startup():
    from src.lib import scheduler as jobs

    scheduler = jobs.create_scheduler()
    job = scheduler.get_job("payment_reconciliation")
    assert job.func is jobs._run_payment_reconciliation_job
    assert job.trigger.interval == timedelta(seconds=30)
    assert job.next_run_time is not None
    assert scheduler.running is False


async def test_reconciliation_worker_provider_guard_and_kill_switch(monkeypatch):
    from unittest.mock import AsyncMock

    from pydantic import SecretStr

    from src.lib import scheduler as jobs

    factory = object()
    adapter = AsyncMock()
    adapter.__aenter__.return_value = adapter
    process = AsyncMock()
    monkeypatch.setattr(jobs.settings, "portone_v2_api_secret", SecretStr(""))
    monkeypatch.setattr(jobs.settings, "payments_accept_new", False)
    monkeypatch.setattr(jobs, "async_session_maker", factory)
    monkeypatch.setattr(jobs, "PortOneRestAdapter", lambda secret: adapter)
    monkeypatch.setattr(jobs, "reconcile_payments", process)
    await jobs._run_payment_reconciliation_job()
    process.assert_not_awaited()
    monkeypatch.setattr(jobs.settings, "portone_v2_api_secret", SecretStr("configured"))
    await jobs._run_payment_reconciliation_job()
    process.assert_awaited_once_with(factory, adapter)
    adapter.__aexit__.assert_awaited_once()


async def test_refund_notifications_recover_when_new_payments_are_closed(monkeypatch):
    from unittest.mock import AsyncMock

    from src.lib import scheduler as jobs

    factory = object()
    process = AsyncMock()
    monkeypatch.setattr(jobs.settings, "payments_accept_new", False)
    monkeypatch.setattr(jobs, "async_session_maker", factory)
    monkeypatch.setattr(jobs, "process_refund_notifications", process)

    scheduler = jobs.create_scheduler()
    job = scheduler.get_job("refund_notifications")
    assert job is not None
    assert job.next_run_time is not None
    assert not scheduler.running
    await job.func()
    process.assert_awaited_once_with(factory)
