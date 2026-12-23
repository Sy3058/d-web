import type { ComponentProps } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PublishModal } from './PublishModal';

describe('PublishModal 가격 검증', () => {
  function setup(
    overrides: Partial<
      Pick<ComponentProps<typeof PublishModal>, 'defaultPrice' | 'workBasePrice' | 'hasPaidContent' | 'isLive'>
    > = {},
  ) {
    const onPublish = vi.fn();
    render(
      <PublishModal
        workName="작품"
        workBasePrice={1000}
        images={[]}
        defaultThumbnail={null}
        defaultPrice={800}
        hasPaidContent
        canPublish
        isLive={false}
        saving={false}
        error={null}
        onCancel={vi.fn()}
        onPublish={onPublish}
        {...overrides}
      />,
    );
    return onPublish;
  }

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
    fireEvent.change(document.querySelector('input[type="datetime-local"]')!, {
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
