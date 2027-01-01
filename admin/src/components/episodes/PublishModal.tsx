import { useId, useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { PRICE_MAX, episodePublishSchema, type EpisodePublishInput } from '@/lib/validation';
import type { EpisodeImageUrl } from '@/types/index';

const resolvePublish = zodResolver(episodePublishSchema);

interface PublishModalProps {
  /** 발행 대상 작품(시리즈) 이름 - 선택은 에디터 상단에서 하고 여기선 확인만. */
  workName: string;
  /** 작품 기본가. 작품 정보를 불러오지 못한 상태는 null. */
  workBasePrice: number | null;
  /** 대표 이미지 후보(업로드된 본문 이미지). */
  images: EpisodeImageUrl[];
  defaultThumbnail: string | null;
  defaultPrice: number | null;
  defaultPublishedAt: string | null;
  /** 유료 경계 뒤에 내용이 있는가 - 있을 때만 판매가 입력을 노출한다. */
  hasPaidContent: boolean;
  /** 본문에 유의미 내용(글/이미지)이 있는가 - 없으면 발행 불가(서버도 거부). */
  canPublish: boolean;
  /** 공개 중인 회차의 수정 반영 모드(#86) - 이미 공개라 공개 시점(지금/예약) 선택이 없다. */
  isLive: boolean;
  saving: boolean;
  error: string | null;
  onCancel: () => void;
  onPublish: (values: {
    thumbnail: string | null;
    price: number | null;
    /** null = 지금 공개(is_published), ISO+offset 문자열 = 예약 공개(published_at). */
    publishedAt: string | null;
  }) => void;
}

/** datetime-local 입력용 로컬 문자열(YYYY-MM-DDThh:mm)로 변환. */
function localInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** 발행하기 모달: 대표 이미지(단일)·판매가(유료일 때만)·공개 시점(지금/예약) 확정 후 발행. */
export function PublishModal({
  workName,
  workBasePrice,
  images,
  defaultThumbnail,
  defaultPrice,
  defaultPublishedAt,
  hasPaidContent,
  canPublish,
  isLive,
  saving,
  error,
  onCancel,
  onPublish,
}: PublishModalProps) {
  const [thumbnail, setThumbnail] = useState<string | null>(defaultThumbnail);
  const [scheduledAt] = useState(() => (isLive ? null : defaultPublishedAt));
  const priceId = useId();
  const priceHelpId = `${priceId}-help`;
  const priceErrorId = `${priceId}-error`;
  const publishedAtId = useId();
  const publishedAtHelpId = `${publishedAtId}-help`;
  const publishedAtErrorId = `${publishedAtId}-error`;
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const {
    register,
    handleSubmit,
    control,
    setValue,
    setError,
    formState: { errors },
  } = useForm<EpisodePublishInput>({
    // 모달이 열린 동안 공개 상태가 바뀌어도 판매가 편집은 유지한다.
    resolver: (values, context, options) =>
      resolvePublish(
        isLive ? { ...values, mode: 'now', publishedAt: null } : values,
        context,
        options,
      ),
    defaultValues: {
      mode: scheduledAt ? 'schedule' : 'now',
      price: defaultPrice,
      publishedAt: scheduledAt,
    },
  });
  const mode = useWatch({ control, name: 'mode' });

  // 무료 회차면 가격은 항상 null(입력칸 자체를 안 띄운다).
  const submit = (values: EpisodePublishInput) => {
    if (hasPaidContent && (values.price ?? workBasePrice) === 0) {
      const reason =
        values.price === null ? '작품 기본가가 0원이에요.' : '유료 구간은 0원으로 발행할 수 없어요.';
      setError(
        'price',
        { message: `${reason} 판매가를 1원 이상으로 입력하세요.` },
        { shouldFocus: true },
      );
      return;
    }
    const publishedAt =
      values.mode === 'schedule' && values.publishedAt
        ? values.publishedAt === scheduledAt
          ? scheduledAt
          : new Date(values.publishedAt).toISOString()
        : null;
    onPublish({ thumbnail, price: hasPaidContent ? values.price : null, publishedAt });
  };

  const thumbButton = (selected: boolean) =>
    `h-16 w-16 shrink-0 overflow-hidden rounded border ${
      selected ? 'ring-2 ring-gray-900' : 'border-gray-200'
    }`;

  const segButton = (selected: boolean) =>
    `flex-1 rounded border px-3 py-2 text-sm ${
      selected ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-300 text-gray-700'
    }`;

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
    >
      <div className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-lg bg-white p-5 shadow-lg">
        <h2 className="mb-4 text-lg font-bold">{isLive ? '수정 반영' : '발행하기'}</h2>
        <form onSubmit={handleSubmit(submit)} noValidate className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <span className="text-sm font-medium">시리즈</span>
            <p className="rounded border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-700">
              {workName}
            </p>
          </div>

          <div className="flex flex-col gap-1">
            <span className="text-sm font-medium">대표 이미지</span>
            {images.length === 0 ? (
              <p className="text-sm text-gray-500">
                본문에 이미지를 넣으면 대표 이미지를 고를 수 있어요.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setThumbnail(null)}
                  className={`flex h-16 w-16 shrink-0 items-center justify-center rounded border text-xs text-gray-500 ${
                    thumbnail === null ? 'ring-2 ring-gray-900' : 'border-gray-200'
                  }`}
                >
                  없음
                </button>
                {images.map((image) => (
                  <button
                    key={image.key}
                    type="button"
                    onClick={() => setThumbnail(image.key)}
                    className={thumbButton(thumbnail === image.key)}
                  >
                    <img src={image.url} alt="" className="h-full w-full object-cover" />
                  </button>
                ))}
              </div>
            )}
          </div>

          {hasPaidContent && (
            <div className="flex flex-col gap-1">
              <label htmlFor={priceId} className="text-sm font-medium">
                판매가 (원)
              </label>
              <input
                id={priceId}
                type="number"
                min={1}
                max={PRICE_MAX}
                step={1}
                placeholder="비우면 작품 기본가"
                aria-invalid={!!errors.price}
                aria-describedby={errors.price ? `${priceErrorId} ${priceHelpId}` : priceHelpId}
                {...register('price', {
                  setValueAs: (v) => (v === '' || v == null ? null : Number(v)),
                })}
                className="rounded border border-gray-300 px-3 py-2"
              />
              {errors.price && (
                <p id={priceErrorId} role="alert" className="text-sm text-red-600">
                  {errors.price.message}
                </p>
              )}
              <p id={priceHelpId} className="text-xs text-gray-500">
                {workBasePrice === null
                  ? '작품 기본가를 확인할 수 없어요. 비워 두면 서버에서 작품 기본가를 확인해요.'
                  : `비워 두면 작품 기본가 ${workBasePrice.toLocaleString('ko-KR')}원이 적용돼요.`}
                {' 전체를 무료로 공개하려면 유료 시작선을 본문 끝으로 옮기거나 유료 구간의 내용을 제거하세요.'}
              </p>
            </div>
          )}

          {isLive && (
            <p className="text-sm text-gray-600">
              반영하면 지금 독자가 보는 발행본이 이 내용으로 바뀌어요. 남아 있던 임시저장본은
              지워집니다.
            </p>
          )}

          {!isLive && (
            <div className="flex flex-col gap-1">
              <span className="text-sm font-medium">공개 시점</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  aria-pressed={mode === 'now'}
                  onClick={() => setValue('mode', 'now')}
                  className={segButton(mode === 'now')}
                >
                  지금 공개
                </button>
                <button
                  type="button"
                  aria-pressed={mode === 'schedule'}
                  onClick={() => setValue('mode', 'schedule')}
                  className={segButton(mode === 'schedule')}
                >
                  예약 공개
                </button>
              </div>
              {mode === 'schedule' && (
                <div className="mt-1 flex flex-col gap-1">
                  <label htmlFor={publishedAtId} className="text-sm font-medium">
                    공개 일시
                  </label>
                  {/* 저장된 예약은 입력에 분까지만 표시하고 폼에는 원래 시각을 유지한다. */}
                  <Controller
                    name="publishedAt"
                    control={control}
                    render={({ field }) => (
                      <input
                        {...field}
                        id={publishedAtId}
                        type="datetime-local"
                        min={localInput(new Date())}
                        value={
                          scheduledAt && field.value === scheduledAt
                            ? localInput(new Date(scheduledAt))
                            : (field.value ?? '')
                        }
                        onChange={(event) => field.onChange(event.target.value || null)}
                        aria-invalid={!!errors.publishedAt}
                        aria-describedby={
                          errors.publishedAt
                            ? `${publishedAtErrorId} ${publishedAtHelpId}`
                            : publishedAtHelpId
                        }
                        className="rounded border border-gray-300 px-3 py-2"
                      />
                    )}
                  />
                  {errors.publishedAt && (
                    <p id={publishedAtErrorId} role="alert" className="text-sm text-red-600">
                      {errors.publishedAt.message}
                    </p>
                  )}
                  <p id={publishedAtHelpId} className="text-xs text-gray-500">
                    입력과 표시는 브라우저의 현지 시간대{timeZone ? `(${timeZone})` : ''}를 기준으로
                    해요. 예약 시각 이후 서버가 1분 간격으로 확인해 공개해요. 그 전까지는
                    예약 상태로 비공개예요.
                  </p>
                </div>
              )}
            </div>
          )}

          {!canPublish && (
            <p className="text-sm text-amber-600">
              본문에 내용(글 또는 이미지)이 있어야 발행할 수 있어요.
            </p>
          )}
          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onCancel}
              disabled={saving}
              className="rounded border border-gray-300 px-4 py-2 text-sm disabled:opacity-50"
            >
              취소
            </button>
            <button
              type="submit"
              disabled={saving || !canPublish}
              className="rounded bg-gray-900 px-4 py-2 text-sm text-white disabled:opacity-50"
            >
              {isLive
                ? saving
                  ? '반영 중...'
                  : '수정 반영'
                : saving
                  ? mode === 'schedule'
                    ? '예약 중...'
                    : '발행 중...'
                  : mode === 'schedule'
                    ? '예약하기'
                    : '발행하기'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
