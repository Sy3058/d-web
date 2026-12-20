import type { FinanceEnvironment } from '@/lib/finance';

export function EnvironmentSelect({ value, onChange }: {
  value: FinanceEnvironment;
  onChange: (environment: FinanceEnvironment) => void;
}) {
  return (
    <label className="flex items-center gap-2">
      결제 환경
      <select className="admin-control admin-control-outline" value={value} onChange={(event) => onChange(event.target.value === 'test' ? 'test' : 'live')}>
        <option value="live">운영</option>
        <option value="test">테스트</option>
      </select>
      {value === 'test' && <span className="rounded bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-900">TEST</span>}
    </label>
  );
}

export function FinancePagination({ label, page, pageSize, total, onChange }: {
  label: string;
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}) {
  return (
    <nav aria-label={label} className="flex items-center gap-3">
      <button type="button" className="admin-control admin-control-outline" disabled={page <= 1} onClick={() => onChange(page - 1)}>이전 페이지</button>
      <span aria-current="page">{page}페이지</span>
      <button type="button" className="admin-control admin-control-outline" disabled={page * pageSize >= total} onClick={() => onChange(page + 1)}>다음 페이지</button>
    </nav>
  );
}
