import { useRef, useState, type SubmitEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  describeFinanceError, financeDateTime, getPaymentActions, getRevenue, paymentListKey,
  refundListKey, revenueKey, syncPayment, won,
  type FinanceEnvironment, type PaymentActionItem, type Revenue, type RevenueGroup,
} from '@/lib/finance';
import { EnvironmentSelect, FinancePagination } from './FinanceControls';

const paymentStatuses: Record<PaymentActionItem['status'], string> = {
  preparing: '결제 준비 중',
  ready: '결제 대기',
  expired: '결제 기한 만료',
  paid: '결제 완료',
  cancel_pending: '취소 처리 중',
  cancelled: '취소 완료',
  review_required: '확인 필요',
};

const actionReasons: Record<string, string> = {
  content_unavailable: '콘텐츠 제공 상태 확인 필요',
  refund_key_window_closed: '환불 처리 상태 직접 확인 필요',
  refund_cancellation_failed: '환불 취소 처리 확인 필요',
  checkout_changed: '결제 정보 변경',
  checkout_expired: '결제 기한 만료',
};

function PaymentActions({ environment }: { environment: FinanceEnvironment }) {
  const [page, setPage] = useState(1);
  const inFlight = useRef(false);
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: [...paymentListKey, environment, page],
    queryFn: ({ signal }) => getPaymentActions(environment, page, signal),
  });
  const sync = useMutation({
    mutationFn: syncPayment,
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: paymentListKey }),
        queryClient.invalidateQueries({ queryKey: revenueKey }),
        queryClient.invalidateQueries({ queryKey: refundListKey }),
      ]);
      inFlight.current = false;
    },
  });

  function checkPayment(id: string) {
    if (inFlight.current || list.isFetching) return;
    inFlight.current = true;
    sync.mutate(id);
  }

  return (
    <section className="flex flex-col gap-3 border-t border-gray-200 pt-6" aria-labelledby="payment-actions">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="payment-actions" className="text-xl font-bold">운영 확인이 필요한 결제</h2>
        <button type="button" className="admin-control admin-control-outline" disabled={list.isFetching || sync.isPending} onClick={() => void list.refetch()}>결제 목록 새로고침</button>
      </div>
      {sync.isPending && <p role="status">결제 상태를 확인 중입니다.</p>}
      {sync.isSuccess && <p role="status">상태 확인을 마쳤습니다.</p>}
      {sync.isError && <p role="alert" className="text-red-700">{describeFinanceError(sync.error, '결제 상태를 확인하지 못했습니다. 현재 상태를 확인하고 다시 시도해 주세요.')}</p>}
      {list.isPending && <p role="status">결제 목록을 불러오는 중입니다.</p>}
      {list.isError && <p role="alert" className="text-red-700">{describeFinanceError(list.error, '결제 목록을 불러오지 못했습니다. 다시 시도해 주세요.')}</p>}
      {!list.isError && list.data && <>
        {list.data.items.length === 0 && <p className="text-gray-600">운영 확인이 필요한 결제가 없습니다.</p>}
        {list.data.items.map((item) => (
          <article key={item.id} className="rounded-lg border border-gray-200 p-4">
            <h3 className="break-words font-semibold">{item.item_title}</h3>
            <dl className="mt-2 grid gap-2 text-sm sm:grid-cols-[auto_1fr]">
              <dt>결제 번호</dt><dd className="break-all">{item.payment_id}</dd>
              <dt>주문 금액</dt><dd>{won(item.expected_amount)}</dd>
              <dt>상태</dt><dd>{paymentStatuses[item.status]}</dd>
              {item.needs_action_reason && <><dt>사유</dt><dd>{actionReasons[item.needs_action_reason] ?? '운영 확인 필요'}</dd></>}
              <dt>생성 일시</dt><dd>{financeDateTime(item.created_at)}</dd>
              <dt>최근 확인</dt><dd>{item.last_synced_at ? financeDateTime(item.last_synced_at) : '확인 내역 없음'}</dd>
            </dl>
            {item.can_sync && <button type="button" className="admin-control admin-control-outline mt-3" disabled={list.isFetching || sync.isPending} onClick={() => checkPayment(item.id)}>상태 다시 확인</button>}
          </article>
        ))}
        <FinancePagination label="결제 확인 목록 페이지" page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onChange={(value) => { setPage(value); sync.reset(); }} />
      </>}
    </section>
  );
}

const groupLabels: Record<RevenueGroup, string> = { day: '일별', week: '주별', month: '월별' };
const amountLabels = { gross: '결제 합계', refund: '환불 합계', net: '순매출' } as const;

function RevenueResults({ data }: { data: Revenue }) {
  return (
    <>
      <p className="text-sm text-gray-600">{data.start}부터 {data.end} 전까지 · {groupLabels[data.group]}</p>
      <dl className="grid gap-3 sm:grid-cols-3">
        {(Object.keys(amountLabels) as Array<keyof typeof amountLabels>).map((key) => (
          <div key={key} className="rounded-lg border border-gray-200 p-4">
            <dt className="text-sm text-gray-600">{amountLabels[key]}</dt><dd className="mt-1 text-xl font-semibold">{won(data[key])}</dd>
          </div>
        ))}
      </dl>
      {data.items.length === 0 ? <p className="text-gray-600">선택한 기간에 결제·환불 내역이 없습니다.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">기간별 매출 내역</caption>
            <thead className="border-b border-gray-200">
              <tr>
                <th className="p-2 text-left" scope="col">기간 시작일</th>
                {Object.values(amountLabels).map((label) => <th className="p-2 text-right" key={label} scope="col">{label}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr key={item.period_start} className="border-b border-gray-100">
                  <th scope="row" className="p-2 text-left font-normal">{item.period_start}</th>
                  <td className="p-2 text-right">{won(item.gross)}</td>
                  <td className="p-2 text-right">{won(item.refund)}</td>
                  <td className="p-2 text-right">{won(item.net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export function RevenuePage() {
  const [environment, setEnvironment] = useState<FinanceEnvironment>('live');
  const [filters, setFilters] = useState<{ start: string; end: string; group: RevenueGroup }>({ start: '', end: '', group: 'day' });
  const [draftStart, setDraftStart] = useState<string>();
  const [draftEnd, setDraftEnd] = useState<string>();
  const [draftGroup, setDraftGroup] = useState<RevenueGroup>('day');
  const [error, setError] = useState('');
  const { start, end, group } = filters;
  const report = useQuery({
    queryKey: [...revenueKey, environment, start, end, group],
    queryFn: ({ signal }) => getRevenue(environment, group, start, end, signal),
  });
  const startInput = draftStart ?? (start || report.data?.start || '');
  const endInput = draftEnd ?? (end || report.data?.end || '');

  function applyFilters(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const dayMilliseconds = 86_400_000;
    const span = (Date.parse(endInput) - Date.parse(startInput)) / dayMilliseconds;
    if (!Number.isFinite(span) || span <= 0 || span > 366) {
      setError('종료일은 시작일보다 뒤여야 하며 조회 기간은 최대 366일입니다.');
      return;
    }
    setError('');
    if (start === startInput && end === endInput && group === draftGroup) {
      void report.refetch();
    } else {
      setFilters({ start: startInput, end: endInput, group: draftGroup });
    }
  }

  return (
    <main className="mx-auto flex max-w-4xl flex-col gap-4 p-6">
      <h1 className="text-2xl font-bold">매출 집계</h1>
      <EnvironmentSelect value={environment} onChange={setEnvironment} />
      <p className="text-sm text-gray-600">회차 결제·환불을 한국 시간으로 집계합니다. 순매출은 결제 합계에서 환불 합계를 뺀 금액입니다.</p>
      <form className="flex flex-wrap items-end gap-3" onSubmit={applyFilters}>
        <label className="grid gap-1 text-sm">시작일
          <input type="date" className="admin-control admin-control-outline" required value={startInput} onChange={(event) => setDraftStart(event.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">종료일 (미포함)
          <input type="date" className="admin-control admin-control-outline" required value={endInput} onChange={(event) => setDraftEnd(event.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">집계 단위
          <select className="admin-control admin-control-outline" value={draftGroup} onChange={(event) => setDraftGroup(event.target.value as RevenueGroup)}>
            {Object.entries(groupLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
          </select>
        </label>
        <button type="submit" className="admin-control admin-control-primary" disabled={report.isFetching}>조회</button>
      </form>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {report.isPending && <p role="status">매출을 불러오는 중입니다.</p>}
      {report.isError && <div role="alert" className="text-red-700">
        <p>{describeFinanceError(report.error, '매출을 불러오지 못했습니다. 다시 시도해 주세요.')}</p>
        <button type="button" className="admin-control admin-control-outline mt-2" disabled={report.isFetching} onClick={() => void report.refetch()}>매출 다시 불러오기</button>
      </div>}
      {!report.isError && report.data && <RevenueResults data={report.data} />}
      <PaymentActions key={environment} environment={environment} />
    </main>
  );
}
