import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  decideRefund, describeFinanceError, financeDateTime, getRefundRequests, paymentListKey, refundListKey, revenueKey, won,
  type FinanceEnvironment, type RefundAction, type RefundItem, type RefundStatus,
} from '@/lib/finance';
import { EnvironmentSelect, FinancePagination } from './FinanceControls';

const statuses: Record<RefundStatus, string> = {
  pending: '접수',
  processing: '처리 중',
  approved: '승인',
  rejected: '반려',
  action_required: '확인 필요',
};
const reasons: Record<RefundItem['reason'], string> = {
  change_of_mind: '단순 변심',
  technical_issue: '열람 또는 기술 문제',
  other: '기타',
};
const notifications: Record<RefundItem['notification_status'], string> = {
  none: '발송 대상 없음',
  pending: '발송 대기',
  sent: '발송 완료',
  action_required: '발송 확인 필요',
};

function RefundDetails({ item, disabled, onAction }: {
  item: RefundItem;
  disabled: boolean;
  onAction: (item: RefundItem, action: RefundAction, note: string) => void;
}) {
  const [note, setNote] = useState(item.admin_note ?? '');
  const hasDecision = item.can_approve || item.can_reject || item.can_retry;
  return (
    <details className="rounded-lg border border-gray-200 p-4">
      <summary className="cursor-pointer break-words">
        <strong>{item.item_title}</strong> · {won(item.amount)} · {statuses[item.status]}
        {item.environment === 'test' && <span className="ml-2 rounded bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-900">TEST</span>}
      </summary>
      <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-[auto_1fr]">
        <dt>결제 번호</dt><dd className="break-all">{item.payment_id}</dd>
        <dt>신청 일시</dt><dd>{financeDateTime(item.requested_at)}</dd>
        {item.resolved_at && <><dt>처리 일시</dt><dd>{financeDateTime(item.resolved_at)}</dd></>}
        <dt>사유</dt><dd>{reasons[item.reason]}</dd>
        {item.detail && <><dt>상세 설명</dt><dd className="whitespace-pre-wrap break-words">{item.detail}</dd></>}
        <dt>안내 메일</dt><dd>{notifications[item.notification_status]}</dd>
        {item.admin_note && !hasDecision && <><dt>관리자 메모</dt><dd className="whitespace-pre-wrap break-words">{item.admin_note}</dd></>}
      </dl>
      {hasDecision && <label className="mt-4 grid gap-1 text-sm">관리자 메모 {item.status === 'processing' ? '(읽기 전용)' : '(선택)'}
        <textarea className="rounded border border-gray-300 p-2" value={note} maxLength={1000} readOnly={item.status === 'processing'} disabled={disabled} onChange={(event) => setNote(event.target.value)} />
      </label>}
      <div className="mt-3 flex flex-wrap gap-2">
        {item.can_approve && <button type="button" className="admin-control admin-control-primary" disabled={disabled} onClick={() => onAction(item, 'approve', note)}>환불 승인</button>}
        {item.can_reject && <button type="button" className="admin-control admin-control-outline" disabled={disabled} onClick={() => onAction(item, 'reject', note)}>반려</button>}
        {item.can_retry && <button type="button" className="admin-control admin-control-outline" disabled={disabled} onClick={() => onAction(item, 'retry', note)}>환불 처리 재시도</button>}
        {item.can_retry_notification && <button type="button" className="admin-control admin-control-outline" disabled={disabled} onClick={() => onAction(item, 'retry-notification', note)}>안내 메일 다시 보내기</button>}
      </div>
    </details>
  );
}

export function RefundsPage() {
  const [environment, setEnvironment] = useState<FinanceEnvironment>('live');
  const [status, setStatus] = useState<RefundStatus | ''>('');
  const [page, setPage] = useState(1);
  const queryClient = useQueryClient();
  const inFlight = useRef(false);
  const list = useQuery({
    queryKey: [...refundListKey, environment, page, status],
    queryFn: ({ signal }) => getRefundRequests(environment, page, status, signal),
  });

  const action = useMutation({
    mutationFn: ({ id, action, note }: { id: string; action: RefundAction; note: string }) => decideRefund(id, action, note),
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: refundListKey }),
        queryClient.invalidateQueries({ queryKey: revenueKey }),
        queryClient.invalidateQueries({ queryKey: paymentListKey }),
      ]);
      inFlight.current = false;
    },
  });

  function changeEnvironment(value: FinanceEnvironment) {
    setEnvironment(value);
    setPage(1);
    action.reset();
  }

  function runAction(item: RefundItem, operation: RefundAction, note: string) {
    if (inFlight.current || list.isFetching) return;
    const confirmations = {
      approve: `${item.item_title}의 ${won(item.amount)} 결제를 환불할까요?`,
      reject: `${item.item_title}의 환불 요청을 반려할까요?`,
      retry: `${item.item_title}의 환불 처리를 다시 시도할까요?`,
      'retry-notification': '이미 받은 메일이 다시 발송될 수 있습니다. 안내 메일을 다시 보낼까요?',
    };
    if (!window.confirm(confirmations[operation])) return;
    inFlight.current = true;
    action.mutate({ id: item.id, action: operation, note });
  }

  return (
    <main className="mx-auto flex max-w-4xl flex-col gap-4 p-6">
      <h1 className="text-2xl font-bold">환불 요청 관리</h1>
      <div className="flex flex-wrap items-center gap-4">
        <EnvironmentSelect value={environment} onChange={changeEnvironment} />
        <label className="flex items-center gap-2">
          요청 상태
          <select className="admin-control admin-control-outline" value={status} onChange={(event) => { setStatus(event.target.value as RefundStatus | ''); setPage(1); action.reset(); }}>
            <option value="">전체</option>
            {Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <button type="button" className="admin-control admin-control-outline" disabled={list.isFetching || action.isPending} onClick={() => void list.refetch()}>새로고침</button>
      </div>
      {action.isPending && <p role="status">요청을 처리하는 중입니다.</p>}
      {action.isSuccess && <p role="status">처리 결과를 목록에 반영했습니다.</p>}
      {action.isError && <p role="alert" className="text-red-700">{describeFinanceError(action.error, '환불 요청 처리 결과를 확인하지 못했습니다. 목록에서 현재 상태를 확인해 주세요.')}</p>}
      {list.isPending && <p role="status">환불 요청을 불러오는 중입니다.</p>}
      {list.isError && <p role="alert" className="text-red-700">{describeFinanceError(list.error, '환불 요청을 불러오지 못했습니다. 다시 시도해 주세요.')}</p>}
      {!list.isError && list.data && <>
        {list.data.items.length === 0 && <p className="text-gray-600">해당하는 환불 요청이 없습니다.</p>}
        {list.data.items.map((item) => <RefundDetails key={item.id} item={item} disabled={list.isFetching || action.isPending} onAction={runAction} />)}
        <FinancePagination label="환불 요청 페이지" page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onChange={(value) => { setPage(value); action.reset(); }} />
      </>}
    </main>
  );
}
