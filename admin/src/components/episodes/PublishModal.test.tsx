import type { ComponentProps } from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PublishModal } from './PublishModal';

type ModalOverrides = Partial<
  Pick<
    ComponentProps<typeof PublishModal>,
    'defaultPrice' | 'defaultPublishedAt' | 'workBasePrice' | 'hasPaidContent' | 'isLive'
  >
>;

function modal(onPublish: ComponentProps<typeof PublishModal>['onPublish'], overrides: ModalOverrides) {
  return (
    <PublishModal
      workName="작품"
      workBasePrice={1000}
      images={[]}
      defaultThumbnail={null}
      defaultPrice={800}
      defaultPublishedAt={null}
      hasPaidContent
      canPublish
      isLive={false}
      saving={false}
      error={null}
      onCancel={vi.fn()}
      onPublish={onPublish}
      {...overrides}
    />
  );
}

function setup(overrides: ModalOverrides = {}) {
  const onPublish = vi.fn();
  render(modal(onPublish, overrides));
  return onPublish;
}

describe('PublishModal 가격 검증', () => {
  it('상한 초과는 한국어 오류로 제출을 막고 경계값은 허용한다', async () => {
    const onPublish = setup();
    const price = screen.getByRole('spinbutton', { name: /판매가/ });
    expect(price).toHaveAttribute('max', '2147483647');
    fireEvent.change(price, { target: { value: '2147483648' } });
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    expect(await screen.findByText('가격은 2,147,483,647원 이하여야 합니다.')).toBeInTheDocument();
    expect(onPublish).not.toHaveBeenCalled();

    fireEvent.change(price, { target: { value: '2147483647' } });
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    await waitFor(() => expect(onPublish).toHaveBeenCalledTimes(1));
    expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: 2_147_483_647, publishedAt: null });
  });

  it('기존 판매가를 비우면 작품 기본가 상속을 위한 null을 제출한다', async () => {
    const onPublish = setup();
    expect(screen.getByText(/작품 기본가 1,000원/)).toBeInTheDocument();
    fireEvent.change(screen.getByRole('spinbutton', { name: /판매가/ }), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    await waitFor(() => expect(onPublish).toHaveBeenCalledTimes(1));
    expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: null, publishedAt: null });
  });

  it('유료 구간의 명시적 0원을 거절하고 1원으로 수정하면 제출한다', async () => {
    const onPublish = setup({ defaultPrice: 0 });
    const price = screen.getByRole('spinbutton', { name: /판매가/ });
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    expect(await screen.findByText(/유료 구간은 0원으로 발행할 수 없어요/)).toBeInTheDocument();
    expect(screen.getByText(/유료 시작선을 본문 끝으로 옮기거나/)).toBeInTheDocument();
    expect(onPublish).not.toHaveBeenCalled();

    fireEvent.change(price, { target: { value: '1' } });
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    await waitFor(() =>
      expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: 1, publishedAt: null }),
    );
  });

  it('상속된 0원으로 예약할 수 없다', async () => {
    const onPublish = setup({ workBasePrice: 0, defaultPrice: null });
    fireEvent.click(screen.getByRole('button', { name: '예약 공개' }));
    fireEvent.change(screen.getByLabelText('공개 일시'), {
      target: { value: '2099-01-01T00:00' },
    });
    fireEvent.click(screen.getByRole('button', { name: '예약하기' }));
    expect(await screen.findByText(/작품 기본가가 0원이에요/)).toBeInTheDocument();
    expect(onPublish).not.toHaveBeenCalled();
  });

  it('상속된 0원으로 공개 회차의 유료 구간을 수정 반영할 수 없다', async () => {
    const onPublish = setup({ workBasePrice: 0, defaultPrice: null, isLive: true });
    fireEvent.click(screen.getByRole('button', { name: '수정 반영' }));
    expect(await screen.findByText(/작품 기본가가 0원이에요/)).toBeInTheDocument();
    expect(onPublish).not.toHaveBeenCalled();
  });

  it('유료 구간이 없는 회차는 작품 기본가가 0원이어도 발행한다', async () => {
    const onPublish = setup({ workBasePrice: 0, hasPaidContent: false });
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    await waitFor(() =>
      expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: null, publishedAt: null }),
    );
  });

  it('작품 기본가를 모르면 확인 여부를 안내하고 상속 요청은 서버에서 판단한다', async () => {
    const onPublish = setup({ workBasePrice: null, defaultPrice: null });
    expect(screen.getByText(/작품 기본가를 확인할 수 없어요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '발행하기' }));
    await waitFor(() =>
      expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: null, publishedAt: null }),
    );
  });
});

describe('PublishModal 공개 시점', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('예약이 없으면 지금 공개를 선택하고 예약으로 바꾸면 일시가 비어 있다', () => {
    const onPublish = setup();
    expect(screen.getByRole('button', { name: '지금 공개', pressed: true })).toBeInTheDocument();
    expect(screen.queryByLabelText('공개 일시')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '예약 공개', pressed: false }));
    expect(screen.getByLabelText('공개 일시')).toHaveValue('');
    expect(screen.getByLabelText('공개 일시')).toHaveAccessibleDescription(/브라우저의 현지 시간대/);
    expect(onPublish).not.toHaveBeenCalled();
  });

  it('저장된 예약이 현재 분에 있어도 아직 미래면 원래 초와 오프셋을 제출한다', async () => {
    const scheduledAt = '2027-01-02T00:05:30.123+14:00';
    vi.spyOn(Date, 'now').mockReturnValue(new Date(scheduledAt).getTime() - 10_000);
    const onPublish = setup({ defaultPublishedAt: scheduledAt });
    const local = new Date(scheduledAt);
    const expectedDate = new Intl.DateTimeFormat('sv-SE', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(local);
    const expectedTime = new Intl.DateTimeFormat('sv-SE', {
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    }).format(local);
    expect(screen.getByRole('button', { name: '예약 공개', pressed: true })).toBeInTheDocument();
    expect(screen.getByLabelText('공개 일시')).toHaveValue(`${expectedDate}T${expectedTime}`);

    fireEvent.click(screen.getByRole('button', { name: '예약하기' }));
    await waitFor(() =>
      expect(onPublish).toHaveBeenCalledWith({
        thumbnail: null,
        price: 800,
        publishedAt: scheduledAt,
      }),
    );
  });

  it('열린 모달은 회차가 갱신되어도 열 때의 예약을 유지하고 새 모달은 갱신된 예약을 표시한다', () => {
    const onPublish = vi.fn();
    const initial = '2099-01-02T04:05';
    const updated = '2099-01-02T08:10';
    const renderScheduled = (localTime: string) =>
      modal(onPublish, { defaultPublishedAt: new Date(localTime).toISOString() });
    const { rerender, unmount } = render(renderScheduled(initial));
    expect(screen.getByLabelText('공개 일시')).toHaveValue(initial);

    rerender(renderScheduled(updated));
    expect(screen.getByLabelText('공개 일시')).toHaveValue(initial);

    unmount();
    render(renderScheduled(updated));
    expect(screen.getByLabelText('공개 일시')).toHaveValue(updated);
  });

  it.each([
    ['예약 시각 전', -30_000],
    ['예약 시각 후', 1_000],
  ])('%s 공개 상태로 갱신되면 수정한 판매가를 유지하고 수정 반영한다', async (_, offset) => {
    const scheduledAt = '2099-01-02T03:04:00Z';
    const scheduledTime = new Date(scheduledAt).getTime();
    const now = vi.spyOn(Date, 'now').mockReturnValue(scheduledTime - 60_000);
    const onPublish = vi.fn();
    const overrides = { defaultPublishedAt: scheduledAt };
    const { rerender } = render(modal(onPublish, overrides));
    expect(screen.getByRole('button', { name: '예약 공개', pressed: true })).toBeInTheDocument();
    fireEvent.change(screen.getByRole('spinbutton', { name: /판매가/ }), {
      target: { value: '1250' },
    });

    now.mockReturnValue(scheduledTime + offset);
    rerender(modal(onPublish, { ...overrides, isLive: true }));
    expect(screen.queryByLabelText('공개 일시')).not.toBeInTheDocument();
    expect(screen.getByRole('spinbutton', { name: /판매가/ })).toHaveValue(1250);
    await act(async () => fireEvent.click(screen.getByRole('button', { name: '수정 반영' })));
    expect(onPublish).toHaveBeenCalledOnce();
    expect(onPublish).toHaveBeenCalledWith({ thumbnail: null, price: 1250, publishedAt: null });
  });

  it('예약 모달이 수정 반영으로 바뀐 뒤에도 유료 구간의 0원을 거절한다', async () => {
    const onPublish = vi.fn();
    const overrides = { defaultPublishedAt: '2099-01-02T03:04:00Z' };
    const { rerender } = render(modal(onPublish, overrides));
    const price = screen.getByRole('spinbutton', { name: /판매가/ });
    fireEvent.change(price, { target: { value: '0' } });

    rerender(modal(onPublish, { ...overrides, isLive: true }));
    expect(price).toHaveValue(0);
    fireEvent.click(screen.getByRole('button', { name: '수정 반영' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/유료 구간은 0원으로 발행할 수 없어요/);
    expect(onPublish).not.toHaveBeenCalled();
  });
});
