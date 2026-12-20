import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { PaymentActionItem, RefundItem, Revenue } from '@/lib/finance';
import { RefundsPage } from './RefundsPage';
import { RevenuePage } from './RevenuePage';

const refund: RefundItem = {
  id: 'request-id',
  purchase_id: 'purchase-id',
  payment_order_id: 'order-id',
  payment_id: 'portone-id',
  item_title: '운영 회차',
  amount: 2500,
  environment: 'live',
  reason: 'technical_issue',
  detail: '열람 시 화면이 멈췄습니다.',
  status: 'pending',
  cancel_attempt_no: 0,
  admin_note: null,
  notification_status: 'none',
  requested_at: '2026-12-04T16:00:00Z',
  resolved_at: null,
  can_approve: true,
  can_reject: false,
  can_retry: false,
  can_retry_notification: false,
};

const page = <T,>(items: T[], current = 1, total = items.length) => ({ items, page: current, page_size: 20, total });
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

function mount(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it('환불 목록은 운영으로 시작하고 승인 후 다시 읽으며, 테스트 내역은 명시적으로 선택해야 보인다', async () => {
  const updated: RefundItem = { ...refund, status: 'approved', can_approve: false, notification_status: 'action_required', can_retry_notification: true };
  const testItem: RefundItem = { ...refund, id: 'test-request', environment: 'test', item_title: '테스트 회차' };
  const fetch = vi.fn()
    .mockResolvedValueOnce(json(page([refund])))
    .mockResolvedValueOnce(json(updated))
    .mockResolvedValueOnce(json(page([updated])))
    .mockResolvedValueOnce(json(page([testItem])));
  vi.stubGlobal('fetch', fetch);
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
  mount(<RefundsPage />);

  fireEvent.click(await screen.findByText('운영 회차'));
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    expect.stringContaining('/admin/refund-requests?environment=live&page=1'),
    expect.objectContaining({ cache: 'no-store', credentials: 'include' }),
  );
  expect(screen.queryByRole('button', { name: '반려' })).toBeNull();
  fireEvent.change(screen.getByLabelText('관리자 메모 (선택)'), { target: { value: ' 구매 검토 완료 ' } });
  fireEvent.click(screen.getByRole('button', { name: '환불 승인' }));
  await screen.findByRole('button', { name: '안내 메일 다시 보내기' });
  expect(fetch.mock.calls[1][0]).toContain('/admin/refund-requests/request-id/approve');
  expect(fetch.mock.calls[1][1]).toMatchObject({
    method: 'POST', cache: 'no-store', credentials: 'include', body: JSON.stringify({ admin_note: '구매 검토 완료' }),
  });
  expect(fetch.mock.calls[2][0]).toContain('/admin/refund-requests?environment=live&page=1');
  expect(screen.queryByRole('button', { name: '환불 승인' })).toBeNull();

  confirm.mockReturnValueOnce(false);
  fireEvent.click(screen.getByRole('button', { name: '안내 메일 다시 보내기' }));
  expect(confirm).toHaveBeenLastCalledWith(expect.stringContaining('이미 받은 메일이 다시 발송될 수 있습니다'));
  expect(fetch).toHaveBeenCalledTimes(3);
  fireEvent.change(screen.getByLabelText('결제 환경'), { target: { value: 'test' } });
  expect(await screen.findByText('테스트 회차')).toBeInTheDocument();
  expect(screen.getAllByText('TEST')).toHaveLength(2);
  expect(screen.queryByText('운영 회차')).toBeNull();
  expect(fetch.mock.calls[3][0]).toContain('/admin/refund-requests?environment=test&page=1');
});

it('매출 날짜 검증과 운영 목록 재조회는 각각 해당 데이터만 요청한다', async () => {
  const report: Revenue = {
    environment: 'live', start: '2026-12-01', end: '2026-12-06', group: 'day',
    gross: 2000, refund: 2500, net: -500, items: [],
  };
  const payment: PaymentActionItem = {
    id: 'order-id', payment_id: 'portone-id', item_title: '확인할 회차',
    expected_amount: 2500, environment: 'live', status: 'review_required', needs_action_reason: 'private_reason',
    last_synced_at: null, created_at: '2026-12-04T16:00:00Z', can_sync: true,
  };
  let synced = false;
  const fetch = vi.fn((url: string) => {
    if (url.includes('/sync')) {
      synced = true;
      return Promise.resolve(json({ payment_id: payment.payment_id, status: 'paid' }));
    }
    if (url.includes('/admin/payments')) return Promise.resolve(json(page(synced ? [] : [payment])));
    return Promise.resolve(json(report));
  });
  vi.stubGlobal('fetch', fetch);
  mount(<RevenuePage />);

  expect(await screen.findByText('-500원')).toBeInTheDocument();
  expect(screen.queryByText('private_reason')).toBeNull();
  const syncButton = await screen.findByRole('button', { name: '상태 다시 확인' });
  expect(fetch.mock.calls.map(([url]) => new URL(url).search).sort()).toEqual(['?environment=live&group=day', '?environment=live&page=1']);
  fireEvent.change(screen.getByLabelText('종료일 (미포함)'), { target: { value: '2026-12-01' } });
  fireEvent.click(screen.getByRole('button', { name: '조회' }));
  expect(screen.getByRole('alert')).toHaveTextContent('최대 366일');
  expect(fetch).toHaveBeenCalledTimes(2);
  fireEvent.change(screen.getByLabelText('종료일 (미포함)'), { target: { value: '2026-12-05' } });
  fireEvent.change(screen.getByLabelText('집계 단위'), { target: { value: 'week' } });
  fireEvent.click(screen.getByRole('button', { name: '조회' }));
  await waitFor(() => expect(fetch.mock.calls[2][0]).toContain('/admin/revenue?environment=live&group=week&start=2026-12-01&end=2026-12-05'));
  fireEvent.click(syncButton);
  expect(await screen.findByText('운영 확인이 필요한 결제가 없습니다.')).toBeInTheDocument();
  expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/admin/payments/order-id/sync'), expect.objectContaining({
    method: 'POST', cache: 'no-store', credentials: 'include',
  }));
});
