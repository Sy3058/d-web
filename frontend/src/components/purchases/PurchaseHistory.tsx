import { useEffect, useRef, useState, type SubmitEvent } from 'react';
import { ghostControl, paginationList, paginationCurrent } from '@/components/ui/controlStyles';
import { ApiError } from '@/lib/api';
import { getPurchaseHistory, MAX_PURCHASE_PAGE, parsePurchasePage, requestPurchaseRefund, safeReceiptUrl, safeViewerPath, type PurchaseHistoryItem, type PurchaseHistoryRead, type RefundReason, type RefundRequest } from '@/lib/purchases';

type State = { kind: 'loading' } | { kind: 'success'; data: PurchaseHistoryRead } | { kind: 'login' } | { kind: 'error' };
const money = (amount: number, currency: string) => `${amount.toLocaleString('ko-KR')}${currency === 'KRW' ? '원' : ` ${currency}`}`;
const date = (value: string) => new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul' });
const refundStatus: Record<RefundRequest['status'], string> = {
  pending: '환불 요청 접수',
  processing: '환불 처리 중',
  approved: '환불 완료',
  rejected: '환불 요청 반려',
  action_required: '환불 요청 확인 중',
};

const refundIneligibility = {
  viewed: '이미 유료 분량을 열람했어요.',
  window_expired: '결제 후 168시간이 지났어요.',
};

function RefundForm({ item, locked, beginRequest, finishRequest, onRefresh }: {
  item: PurchaseHistoryItem;
  locked: boolean;
  beginRequest: () => boolean;
  finishRequest: () => void;
  onRefresh: (notice: string, failed?: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<RefundReason | ''>('');
  const [detail, setDetail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reason || !beginRequest()) return;
    setBusy(true);
    setError('');
    try {
      await requestPurchaseRefund(item.id, reason, detail.trim());
      if (mounted.current) onRefresh('환불 요청을 접수했어요.');
    } catch (failure) {
      if (!mounted.current) return;
      if (failure instanceof ApiError && failure.status === 409) {
        onRefresh('환불 요청을 접수하지 못했어요. 갱신된 구매 내역에서 현재 상태를 확인해 주세요.', true);
      } else {
        setError('환불 요청을 접수하지 못했어요. 잠시 후 다시 시도해 주세요.');
      }
    } finally {
      if (mounted.current) {
        finishRequest();
        setBusy(false);
      }
    }
  }

  if (!open) return <button type="button" className={ghostControl} disabled={locked} onClick={() => setOpen(true)}>환불 요청</button>;
  return <form className="mt-3 grid gap-3 text-sm" onSubmit={submit} aria-label={`${item.item_title} 환불 요청`}>
    <label className="grid gap-1">환불 사유
      <select required disabled={busy} className="rounded-control border border-line bg-paper p-2" value={reason} onChange={(event) => setReason(event.target.value as RefundReason | '')}>
        <option value="">사유를 선택해 주세요</option>
        <option value="change_of_mind">단순 변심</option>
        <option value="technical_issue">열람 또는 기술 문제</option>
        <option value="other">기타</option>
      </select>
    </label>
    <label className="grid gap-1">상세 설명 (선택)
      <textarea maxLength={1000} disabled={busy} className="rounded-control border border-line bg-paper p-2" value={detail} onChange={(event) => setDetail(event.target.value)} />
    </label>
    {error && <p role="alert">{error}</p>}
    <div className="flex gap-2">
      <button type="submit" className={ghostControl} disabled={locked || !reason}>{busy ? '접수 중…' : '환불 요청 보내기'}</button>
      <button type="button" className={ghostControl} disabled={busy} onClick={() => setOpen(false)}>닫기</button>
    </div>
  </form>;
}

function PurchaseThumbnail({ url }: { url: string | null | undefined }) {
  const [failed, setFailed] = useState(false);
  return <span className="flex h-24 w-18 shrink-0 items-center justify-center overflow-hidden rounded-control bg-canvas text-xs text-muted">
    {url && !failed ? <img src={url} alt="" loading="lazy" className="h-full w-full object-cover" onError={() => setFailed(true)} /> : <span>이미지 없음</span>}
  </span>;
}

export default function PurchaseHistory() {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>({ kind: 'loading' });
  const [notice, setNotice] = useState<{ text: string; failed: boolean } | null>(null);
  const [requestInFlight, setRequestInFlight] = useState(false);
  const requestLock = useRef(false);
  useEffect(() => {
    let cancelled = false;
    const requestedPage = parsePurchasePage(new URLSearchParams(window.location.search).get('page'));
    getPurchaseHistory(requestedPage).then((data) => {
      if (!cancelled) {
        setState({ kind: 'success', data });
      }
    }, (error: unknown) => {
      if (!cancelled) {
        setState({ kind: error instanceof ApiError && error.status === 401 ? 'login' : 'error' });
      }
    });
    return () => { cancelled = true; };
  }, [attempt]);

  function navigate(next: number) {
    if (requestLock.current) return;
    const url = new URL(window.location.href);
    url.searchParams.set('page', String(next));
    window.history.replaceState(null, '', url);
    setNotice(null);
    setState({ kind: 'loading' });
    setAttempt((value) => value + 1);
  }
  function retry() {
    setState({ kind: 'loading' });
    setAttempt((value) => value + 1);
  }
  function refreshAfterRefund(text: string, failed = false) {
    setNotice({ text, failed });
    retry();
  }
  function beginRefundRequest() {
    if (requestLock.current) return false;
    requestLock.current = true;
    setRequestInFlight(true);
    return true;
  }
  function finishRefundRequest() {
    requestLock.current = false;
    setRequestInFlight(false);
  }
  const refundNotice = notice && <p role={notice.failed ? 'alert' : 'status'} className="mb-4 text-sm text-ink">{notice.text}</p>;

  if (state.kind === 'loading') return <>{refundNotice}<p role="status" className="text-sm text-muted">구매 내역을 불러오는 중이에요.</p></>;
  if (state.kind === 'login') return <div>{refundNotice}<p className="text-sm text-muted">구매 내역을 보려면 로그인해 주세요.</p><a href="/auth/login" data-astro-reload className={`${ghostControl} mt-4`}>로그인</a></div>;
  if (state.kind === 'error') return <div>{refundNotice}<p role="alert" className="text-sm text-muted">구매 내역을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.</p><button type="button" onClick={retry} className={`${ghostControl} mt-4`}>다시 시도</button></div>;
  const { items, total, page_size, page } = state.data;
  return <div>
    {refundNotice}
    <p className="text-sm text-muted mb-6">총 {total.toLocaleString('ko-KR')}건</p>
    {items.length > 0 && <p className="mb-6 text-sm text-muted">결제 후 168시간이 지나기 전까지 유료 분량을 열람하지 않은 구매는 환불을 요청할 수 있어요. 전문을 이미 제공받은 경우 단순 변심 환불 대상에서 제외돼요. 표시·광고와 내용이 다르거나 콘텐츠가 제공되지 않은 경우에는 별도로 문의해 주세요.</p>}
    {items.length === 0 ? <p className="text-sm text-muted">{page === 1 ? '구매 내역이 없어요.' : '이 페이지에 구매 내역이 없어요.'}</p> : <ul className="space-y-4">
      {items.map((item) => {
        const receipt = safeReceiptUrl(item.receipt_url);
        const viewer = safeViewerPath(item);
        const reason = item.refund_ineligible_reason;
        const ineligibility = reason === 'viewed' || reason === 'window_expired' ? refundIneligibility[reason] : null;
        const content = <>
          <PurchaseThumbnail key={item.thumbnail_url} url={item.thumbnail_url} />
          <span className="min-w-0">
            <span className="block text-sm text-muted break-words">{item.work_title || '작품 정보 없음'}</span>
            <span className="block mt-1 font-medium text-ink break-words">{item.item_title}</span>
          </span>
        </>;
        return <li key={item.id} className="rounded-control border border-line bg-paper p-4">
          <div className="flex items-center justify-between gap-4">
            {viewer ? <a href={viewer} data-astro-reload className="flex min-w-0 flex-1 items-center gap-4">{content}</a> : <div className="flex min-w-0 flex-1 items-center gap-4">{content}</div>}
            <span className="shrink-0 text-sm font-medium text-ink">{money(item.amount, item.currency)}</span>
          </div>
          <div className="mt-3 flex items-center justify-between gap-4 text-xs text-muted">
            <time dateTime={item.paid_at} className="text-muted">{date(item.paid_at)}</time>
            {receipt && <a href={receipt} target="_blank" rel="noopener noreferrer" className={`${ghostControl} shrink-0`}>영수증 보기</a>}
          </div>
          <div className="mt-3 text-sm text-muted">
            {item.status === 'refunded' ? <p>환불 완료</p>
              : item.refund_request ? <p>{refundStatus[item.refund_request.status]}</p>
              : item.status === 'refund_pending' ? <p>환불 처리 중</p>
              : item.status === 'review_required' ? <p>환불 상태 확인 중</p> : null}
            {item.refund_eligible && <RefundForm item={item} locked={requestInFlight} beginRequest={beginRefundRequest} finishRequest={finishRefundRequest} onRefresh={refreshAfterRefund} />}
            {!item.refund_eligible && item.status === 'active' && ineligibility && <p className="text-sm text-muted">{ineligibility}</p>}
          </div>
        </li>;
      })}
    </ul>}
    <nav aria-label="구매 내역 페이지" className="mt-8">
      <ul className={paginationList}>
        <li><button type="button" aria-label="이전 페이지" disabled={requestInFlight || page <= 1} onClick={() => navigate(page - 1)} className={ghostControl}><span aria-hidden="true">‹</span> 이전 페이지</button></li>
        <li><span aria-current="page" className={paginationCurrent}><span className="sr-only">현재 </span>{page}<span className="sr-only">페이지</span></span></li>
        <li><button type="button" aria-label="다음 페이지" disabled={requestInFlight || page >= MAX_PURCHASE_PAGE || page * page_size >= total} onClick={() => navigate(page + 1)} className={ghostControl}>다음 페이지 <span aria-hidden="true">›</span></button></li>
      </ul>
    </nav>
  </div>;
}
