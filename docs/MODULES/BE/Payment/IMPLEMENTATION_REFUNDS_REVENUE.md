# M3 G 환불·기본 매출

## 범위와 계약

구매자의 환불 요청, owner의 승인·반려·재시도, 결제 동기화에 의한 취소 복구와 결과 메일 재시도를 연결한다. 독자는 구매 내역에서 신청·상태를 확인하고, owner는 `/refunds`와 `/revenue`에서 환불·매출·결제 재확인을 처리한다.

- 자격은 요청·최초 승인·실패 후 새 시도마다 서버에서 검증한다. 테스트 정책은 결제 후 168시간 미만, 전문 첫 발급 전, 활성 구매와 paid 주문이다. 첫 전문 발급과 승인은 같은 Purchase 조건부 UPDATE로 단일 승자를 정한다.
- `refund_requests`는 구매별 열린 요청 하나를 허용한다. `pending → processing → approved`가 승인 경로이며, 확정 실패 후 `action_required`로 복원한다. 반려는 시도 전 pending 또는 확정 실패 뒤 자격을 잃은 요청만 허용한다.
- 확정 실패 후 열람·기한 만료로 반려를 확정할 때 `refund_cancellation_failed` 조치 사유도 함께 해제한다. 종결된 주문은 운영 재확인 목록에서 제외하며 취소 식별자와 감사 기록은 유지한다.
- 요청 시에는 권한을 잠그지 않는다. 승인이 선점한 뒤에는 `refund_pending`으로 잠그고, 외부 실패를 확정하기 전까지 유지한다. 불명확한 자금 상태는 `review_required`로 닫는다.
- 최초 시도와 실패 뒤 새 시도는 번호에서 파생한 새 멱등 키를 저장한다. 같은 processing 시도의 복구는 168시간이 지나도 같은 번호·키·본문을 사용하며 3시간 보장 창 밖에서는 자동 POST하지 않는다.
- PortOne 호출 중 DB 연결을 보유하지 않는다. POST는 저장된 시도·키·본문과 발송 token 선점으로 제한하고, 늦은 응답은 같은 token·시도·키일 때만 반영한다. 유실된 결제 token은 시간만으로 회수하지 않는다.
- POST 결과만으로 권한을 복원하거나 환불을 확정하지 않는다. 최신 GET의 현재 취소 ID·전체 금액·상태로 확인한다. 확정 취소는 주문·구매·요청·결과 메일 예약을 한 transaction에서 종결한다.
- 금융 격리는 DB commit 성공 뒤 주문 ID·이전/다음 상태·제한된 사유 코드만 ERROR 로그로 알린다. 같은 사유의 재조회와 rollback은 추가 알림을 만들지 않는다.

## 결과 메일

승인·반려 transaction에서 메일을 pending으로 예약하고 commit 뒤 즉시 시도한다. 발송 실패는 확정된 환불 결과를 실패 응답으로 바꾸지 않는다. 60초 scheduler가 재시작 뒤에도 미발송 요청을 처리한다.

Resend가 수락한 응답만 sent로 기록한다. 동일 세대는 24시간 안에서 같은 멱등 키와 수신자·본문 snapshot을 재사용하며, HTTP 중에는 DB 연결을 놓는다. 최대 5회 backoff 또는 보장 창 경과 후에는 action_required로 남긴다. owner가 명시적으로 다시 보내면 새 세대를 만든다. 이 수동 재발송에는 중복 수신 가능성을 안내한다.

메일 payload·사용자 상세 사유·내부 메모는 독자 응답과 로그에 포함하지 않는다. 독자에게는 요청 ID·상태·시각 및 서버가 계산한 자격만 전달한다. 관리자 응답도 메일 payload와 발송 token을 포함하지 않는다.

## 기본 구매 매출

기본 매출의 원천은 검증된 구매 확정 시 생성된 Purchase다. 구매 amount·paid_at을 gross로, 확인된 refund_amount·refunded_at을 refund로 각각 집계하고 net=gross-refund로 계산한다. 취소 처리 중에도 gross는 유지하며, 이전 기간 구매의 이번 기간 환불은 음수 net이 될 수 있다.

구매 권한 없이 수행되는 시스템 보상 취소와 후원은 구매 매출에서 제외한다. 기본 구매 매출은 PG 전체 자금 이동·수수료·정산·세금 보고서가 아니다. 미종결·이상 주문은 별도 운영 목록에서 조회하고 기존 owner sync로 확인한다.

환경 기본값은 live이며 test는 명시적 선택과 TEST 배지로 분리한다. 일·주·월은 KST 달력 기준이며 조회는 UTC half-open 범위를 사용한다. 시작일 포함·종료일 미포함, 최대 366일이다. 매출·환불 API는 owner·2FA와 no-store를 적용한다.

## 구현 경계

- 모델·migration: `models/refund.py`, revision `d6e1f2a3b4c5`.
- 환불 전이·발송: `refund_state.py`, `refund_service.py`, `refund_cancellation_service.py`, 기존 `payment_sync_service.py`.
- 메일·집계: `refund_notification_service.py`, `revenue_service.py`, strict Resend sender.
- 공개·관리 API: `routers/refunds.py`, `admin_refunds.py`, `admin_revenue.py`.
- 구매 내역의 자격·최근 요청은 같은 조회에 포함해 화면에서 별도로 권한을 추측하지 않는다. 관리자 API 타입은 OpenAPI에서 재생성한다.

## 검증과 남은 확인

독립 PostgreSQL 세션으로 첫 발급·승인/재시도, 승인/재시도·반려, 취소 worker 선점을 검증한다. 시간 경계, timeout·outstanding, 현재 취소 목록 누락·미매칭, token 유실, 오래된 시도 응답, 확정 취소 이후 늦은 응답, 결과 메일 재시작·backoff·발송 세대와 KST 매출 경계를 회귀에 포함한다.

2026-12-05 최종 검증:

- Backend Ruff format 147개 파일·Ruff check와 전체 pytest **1,367개** 통과. 환불 실패 후 열람·기한 만료로 반려·재시도 종결 시 운영 목록에서 제외되고 상태 재확인 후에도 제외됨을 4개 회귀로 검증했다. 기존 HTTPX TestClient 사용 중단 예고 경고 1건은 유지한다.
- Frontend lint·Astro check·**411개** 테스트·build 통과. 기존 unused import hint 1건과 Sentry token 미설정·transitions sourcemap 경고는 유지한다.
- Admin lint·**141개** 테스트·build 통과. 최종 OpenAPI 정의로 API 타입을 재생성했다.
- scratch DB에서 `upgrade head → check → downgrade c5d0e1f2a3b4 → upgrade head → check` 통과. 두 drift 검사 모두 새 연산이 없었다.
- 금융 격리의 네 진입점은 commit 성공 시에만 비민감 ERROR를 남기며 rollback과 같은 사유의 반복 조회에서는 추가 알림이 없음을 확인했다.

2026-12-20 최신 develop 보안 수정과 통합한 로컬 검증:

- Backend Ruff format·check와 전체 pytest **1,370개**, Frontend **411개**, Admin **141개**, SSR HTTP **20개** 테스트와 각 앱의 lint·타입 검사·build를 통과했다. 기존 HTTPX TestClient 사용 중단 예고와 Sentry token 미설정·sourcemap 경고는 남아 있다.
- 환불 테스트 helper는 한 결정 작업의 시각을 한 번 캡처한다. 전체 검사 최초 실행에서 환불 fixture 1건이 실패했으나 단독 재실행과 helper 수정 후 전체 검사는 통과했다. 최초 실패 원인은 확정하지 않았다.
- 개발 DB를 Git에서 제외한 로컬 위치에 백업하고 `upgrade head`와 `alembic check`를 완료했다. 로컬 API·독자·관리자 서버를 기동했다. localhost의 신규 결제는 공개 HTTPS 검증 조건에 따라 차단한다.
- staging 배포와 실제 결제·환불 확인은 아직 수행하지 않았다.

실제 PortOne 취소·webhook ack 시간·Resend 수신과 브라우저 실기능은 별도 확인 대상이다. 독자용 예외 환불 문의는 안내 문구만 제공하며 실제 문의 채널 연결은 별도다. 부분 환불, 전문 발급 뒤 자동 환불, 후원·상세 매출과 M7 법무·운영 활성화는 이번 범위에 포함하지 않는다.

공식 근거: [PortOne 멱등·timeout 정책](https://developers.portone.io/api/rest-v2), [결제 조회의 취소 내역](https://portone-io.github.io/server-sdk/js/types/Payment.PaidPayment.html), [Resend 멱등 정책](https://resend.com/docs/dashboard/emails/idempotency-keys).
