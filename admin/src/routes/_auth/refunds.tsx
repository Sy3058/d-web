import { createFileRoute } from '@tanstack/react-router';
import { RefundsPage } from '@/components/finance/RefundsPage';

export const Route = createFileRoute('/_auth/refunds')({
  component: RefundsPage,
});
