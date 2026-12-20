import { createFileRoute } from '@tanstack/react-router';
import { RevenuePage } from '@/components/finance/RevenuePage';

export const Route = createFileRoute('/_auth/revenue')({
  component: RevenuePage,
});
