import { api, ApiError } from './api';
import type { components } from '@/types/api.gen';

export type FinanceEnvironment = components['schemas']['PaymentEnvironment'];
export type RefundItem = components['schemas']['RefundRequestRead'];
export type RefundStatus = RefundItem['status'];
export type RefundAction = 'approve' | 'reject' | 'retry' | 'retry-notification';
export type Revenue = components['schemas']['RevenueRead'];
export type RevenueGroup = Revenue['group'];
export type PaymentActionItem = components['schemas']['PaymentActionItem'];

export const refundListKey = ['admin', 'refund-requests', 'list'];
export const revenueKey = ['admin', 'revenue'];
export const paymentListKey = ['admin', 'payments', 'list'];

export function getRefundRequests(environment: FinanceEnvironment, page: number, status: RefundStatus | '', signal: AbortSignal) {
  const params = new URLSearchParams({ environment, page: String(page) });
  if (status) params.set('status', status);
  return api.get<components['schemas']['RefundRequestList']>(`/admin/refund-requests?${params}`, { cache: 'no-store', signal });
}

export function decideRefund(id: string, action: RefundAction, adminNote: string) {
  const body = action === 'retry-notification' ? undefined : { admin_note: adminNote.trim() || null };
  return api.post<RefundItem>(`/admin/refund-requests/${encodeURIComponent(id)}/${action}`, body, { cache: 'no-store' });
}

export function getRevenue(environment: FinanceEnvironment, group: RevenueGroup, start: string, end: string, signal: AbortSignal) {
  const params = new URLSearchParams({ environment, group });
  if (start) params.set('start', start);
  if (end) params.set('end', end);
  return api.get<Revenue>(`/admin/revenue?${params}`, { cache: 'no-store', signal });
}

export function getPaymentActions(environment: FinanceEnvironment, page: number, signal: AbortSignal) {
  const params = new URLSearchParams({ environment, page: String(page) });
  return api.get<components['schemas']['PaymentActionList']>(`/admin/payments?${params}`, { cache: 'no-store', signal });
}

export function syncPayment(id: string) {
  return api.post(`/admin/payments/${encodeURIComponent(id)}/sync`, undefined, { cache: 'no-store' });
}

export function describeFinanceError(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.status === 403) return '관리자 로그인 상태를 확인해 주세요.';
    if (error.status === 409) return '현재 상태에서 이 작업을 처리할 수 없습니다. 갱신된 목록을 확인해 주세요.';
  }
  return fallback;
}

export const won = (amount: number) => `${amount.toLocaleString('ko-KR')}원`;
export const financeDateTime = (value: string) => new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul' });
