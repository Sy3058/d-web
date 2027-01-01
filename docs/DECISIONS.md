# 기술 스택 & 기획 결정 기록

이 문서는 프로젝트 초기 기획 단계에서 내린 결정들과 그 이유를 기록한다.
스택 선택 이유, 기능 범위, 보류된 것들을 추적하기 위한 문서.

## Codex 모델과 작업 위임 (2026-09-11)

사용자 결정으로 메인 Astra는 기본 Medium으로 계획·오케스트레이션과 일반적인 최종 검토를 맡고, 필요하면 High로 올린다. 어려운 DB·동시성·보안·아키텍처 판단은 Astra가 XHigh 이상으로 직접 맡는다. 구현은 기본 `gpt-5.6-sol` Low에 위임하고, 막힌 디버깅은 Sol Medium/High를 사용한다. 단순 검색·파일 탐색·확정된 규칙의 반복 수정은 저비용 subagent(기본 Luna Low)에 위임하며, 어려운 판단이 끝난 뒤에도 Astra를 Low로 낮추지 않는다. 구현 담당 subagent는 아키텍처·보안 결정을 대신하지 않고 최종 판정은 Astra가 독립적으로 수행한다. 기존의 작업 분야별 모델 변경 사전 확인 규칙을 이 정책으로 대체한다. 실제 전환 가능 여부와 위임 절차는 [워크플로우 가이드](guides/GUIDE_WORKFLOW.md#모델과-작업-위임)를 따른다.

### 작업 지침 간소화 (2026-09-10)

사용자 요청으로 문서·스킬의 형식적 중단과 중복 절차를 줄인다. 관련 문서의 필요한 절을 재사용하고, harness는 장기 작업이나 명시적 요청에 적용한다. 원인 불확실성은 진단을 계속할 이유이며, 이미 승인된 구현의 내부 계획에 재승인을 요구하지 않는다. 리뷰 지적은 실제 근거로 판단하고 의무 칭찬·빈 섹션을 없앤다. 학습 퀴즈와 첫 시도 기록은 유지하되 답변 대기를 독립적인 구현의 선행조건으로 삼지 않는다. 보안 불변조건, 사용자 변경 보호, 브랜치·커밋·push·tag 승인 규칙은 유지한다.

---

## 서비스 개요

1인 웹툰 작가의 개인 판매 플랫폼.
- 작품 열람 + 유료 결제 + 팬 소통 기능을 갖춘 미니 웹툰 플랫폼
- 상업 플랫폼(네이버, 카카오)이 아닌 작가 직영 사이트
- 모바일 웹 위주, 누적 사용자 5천명 규모 목표
- 1인 운영, TypeScript + Python 기반

### 단일 작가 개인 홈 - 의도적 범위 결정

**이 플랫폼은 특정 1인 작가의 개인 홈이다. 다작가 플랫폼으로의 확장은 목표가 아니다.**

- `users.role`(owner/moderator 등 관리자 권한), R2 버킷, 작가 프로필 등 모든 설계가 1인 기준
- 여러 작가를 지원하려면 `작가` 엔티티 분리, 권한 모델 재설계, 콘텐츠 격리 등 아키텍처 전면 재설계가 필요 - 단순 확장이 아님
- 따라서 다작가 지원을 위한 추상화나 유연성을 미리 넣지 않는다

### 에피소드 가격 정책

**가격은 작가가 업로드 시 회차별로 설정한다. 기본값은 무료(0원).**

- `episodes.price` 필드로 회차별 개별 설정 가능
- `works.episode_base_price`로 작품 단위 기본값 설정 가능 (회차에서 오버라이드)
- 무료 공개분 → 유료 전환은 작가 재량
- 코드에 특정 가격이 하드코딩되어선 안 됨 - 금액은 항상 DB에서 읽어야 함

---

## 프론트엔드 스택 결정

### 결정: Astro (독자용) + Vite React SPA (관리자)

**이유**
- 서비스 성격이 콘텐츠 중심 (작품 목록, 에피소드, 작가 소개)
- SEO와 모바일 초기 로딩이 핵심 - Astro의 정적 HTML 서빙이 최적
- 인터랙티브 기능(결제, 댓글, 후원)은 React 아일랜드로 처리 가능한 수준
- 관리자 페이지는 SEO 불필요 + 동적 화면 중심 → SPA가 적합
- React 경험 활용 가능 (Astro 안에서 React 아일랜드로 그대로 사용)

**탈락한 후보들**
- Next.js: 이 프로젝트엔 과함. 복잡한 앱 기능이 독자용 사이트에 없음
- Vite+React SPA 단독: SEO 약해서 검색 유입 불가
- SvelteKit/React Router v7: 한국 자료/결제 가이드 부족

### 공통 UI 참고 기준: shadcn/ui Base UI

**2026-11-13 사용자 합의**
- 페이지네이션, 드롭다운을 비롯한 공통 UI 요소는 shadcn/ui의 공식 Base UI 예제를 우선 참고한다.
- 사이트의 기존 색상, 타이포그래피와 디자인 토큰에 맞춰 적용한다. 현재 직접 구현한 요소가 모두 shadcn/ui 기반으로 전환된 상태는 아니다.
- 페이지네이션: https://ui.shadcn.com/docs/components/base/pagination
- 드롭다운: https://ui.shadcn.com/docs/components/base/dropdown-menu
- 2026-11-15 U1: Astro·React가 공통 controlStyles를 사용하고 ghost 컨트롤은 회색 hover·최소 44px·focus-visible·disabled 상태를 공유한다. 작품·구매내역 페이지네이션은 같은 목록 구조와 현재 페이지 의미를 사용하되 SSR 링크와 클라이언트 버튼의 기존 탐색 계약을 각각 유지한다. 콘텐츠 링크·원고 밑줄 서식은 변경하지 않는다.

### Vite 버전: 8로 workspace 통일, Astro 7 migration 완료

**현재 상태 (2026-11-23 보안 수정 준비)**
- frontend는 `astro@^7.4.7`, `@astrojs/node@^11.1.4`, `@astrojs/react@^6.0.4`를 사용한다. Astro 요구 범위에 맞춰 frontend Vite는 잠금 파일 기준 `8.3.8`이다.
- admin은 `vite@^8.2.6`, `@vitejs/plugin-react@^6.1.0`을 사용한다.
- Astro 6 시기의 frontend `vite@^7` 직접 고정은 제거했다. 현재 frontend는 Vite `8.3.8`, admin은 Vite `8.2.6`으로 구분한다.
- Astro 보안 권고 GHSA-r3h5-4585-7x3w는 Astro `7.4.7`에서 수정됐다. Astro가 사용하는 `@astrojs/internal-helpers@0.13.1`과 adapter가 별도로 사용하는 `@astrojs/internal-helpers@0.10.4`가 함께 잠겨 있다는 사실만으로 해당 취약점이 잔존한다고 판정하지 않는다. [공식 권고](https://github.com/withastro/astro/security/advisories/GHSA-r3h5-4585-7x3w)
- 프로젝트에 `build.rollupOptions`가 없어 `build.rolldownOptions` 전환은 필요하지 않았다. `@tailwindcss/vite@4.3.0`도 Vite 8 peer 범위를 지원하고 양쪽 빌드를 통과해 유지한다.
- Astro 7의 Rust 컴파일러, `compressHTML: 'jsx'` 기본값, `src/fetch.ts` 예약, Sätteri 기본 Markdown 처리기를 공식 migration 문서와 대조했다. 현재 소스에는 충돌하는 실험 플래그, `src/fetch.ts`, Markdown/MDX, 제거 API가 없다.
- 인증과 상태는 FastAPI의 HttpOnly 쿠키로 관리하며 Astro 세션을 사용하지 않으므로 `session: false`로 Node adapter의 기본 파일시스템 세션을 끈다.
- 자동 검증은 frontend lint, Astro check, 테스트, 빌드와 admin lint, 테스트, 빌드를 모두 통과했다. Astro 7의 JSX 공백 처리에 따른 시각 결과는 사용자 브라우저 확인 대상으로 남긴다.
- 2026-11-28 `js-yaml` 보안 수정은 상위 Astro·OpenAPI 도구의 일괄 업데이트 대신 workspace override로 취약한 4.x 간접 의존성을 `4.3.2`로 통일한다. [적용 근거와 검증](MODULES/INFRA/Security/IMPLEMENTATION_DEPENDENCY_SECURITY_UPDATES.md#2026-11-28-js-yaml-업데이트).

공식 근거: https://astro.build/blog/astro-7/ , https://docs.astro.build/en/guides/upgrade-to/v7/ , https://docs.astro.build/en/guides/sessions/

### Node 버전: 24 LTS

**이유**
- Node 20은 2026-04-30 EOL (이미 만료)
- Node 22 (LTS, 2027-04까지) / Node 24 (Active LTS, 더 긴 지원 + npm 11 + 최신 V8) 중 새 프로젝트는 24 권장
- 26은 2026-10에 LTS 승격 예정이므로 현 시점 선택 X
- 2026-11-19 보안 수정으로 `frontend.engines.node`는 `>=24.22.3`으로 올렸다. 로컬 nvm 기본 버전과 FE·Admin Docker builder/FE runtime은 24.22.3을 사용하며 CI는 Node 24 채널을 유지한다.

### 관리자 라우터: TanStack Router

**이유**
- 타입 안전 라우팅 + search params 스키마 검증이 빌트인 → 관리자 페이지의 폼·필터·페이지네이션 처리에 강함
- loader 패턴으로 데이터 페칭과 라우팅 결합 명확
- React Router v7도 후보였으나 search params 타입 처리는 TanStack이 우위

### FE/Admin 공유 코드: pnpm workspace + `packages/shared`

**이유**
- `lib/api.ts` (fetch 래퍼, `credentials: 'include'`), `lib/validation.ts` (Zod 스키마), BE 응답 타입이 양쪽에서 동일하게 필요
- 복붙은 한쪽 수정 누락 사고가 잦음 (특히 Zod 스키마/API 응답 타입)
- 사설 npm 패키지는 1인 프로젝트에 publish 사이클 오버스펙
- pnpm: 디스크·속도 우위, monorepo 표준

**구조**
```
/
├── package.json          # workspace 루트
├── pnpm-workspace.yaml
├── packages/shared/      # api 래퍼, zod 스키마, 공통 타입
├── frontend/             # Astro
└── admin/                # Vite React
```

향후 FastAPI OpenAPI → TS 타입 자동 생성으로 발전 가능.

### 린트/포맷: ESLint로 통일 (biome 미채택, 2026-06-20)

**결정: frontend·admin 모두 ESLint를 쓴다. biome는 채택하지 않는다.**

- admin은 Vite `react-ts` 스캐폴드가 ESLint(flat config)를 기본 포함 - 이미 동작 중(`admin/eslint.config.js`).
- frontend(Astro)는 스캐폴드에 린트가 없어 `eslint-plugin-astro` 기반 ESLint 10 flat config를 별도 도입했다(2026-08-18). `.astro`는 CLI glob에 확장자를 명시하고 플러그인 권고대로 minor preset drift를 막기 위해 `eslint-plugin-astro`를 tilde 고정한다.
- **biome 탈락 이유**: (a) `.astro` 파일 린트/포맷 지원이 제한적, (b) admin이 이미 ESLint라 통일 시 추가 마이그레이션 불필요. Rust 속도 이점보다 일관성·생태계를 우선.
- 명령은 pnpm 워크스페이스로 통일: `pnpm --filter <pkg> lint`.
- frontend lint는 JS/TS/Astro recommended와 React Hooks recommended를 적용한다. type-aware lint, Prettier, JSX a11y, import/style 규칙은 별도 범위다. `astro check`는 프로젝트 단위 타입 검사를 위해 그대로 유지한다.

---

## 백엔드 스택 결정

### 결정: FastAPI + SQLModel + PostgreSQL

**이유**
- FastAPI: Python 기반, 비동기 처리, 자동 API 문서, AI 기능 확장 용이
- SQLModel: SQLAlchemy 기반의 타입 친화적 ORM. DB table 모델과 API 요청·응답 schema는 노출 경계를 위해 분리
- PostgreSQL: 안정적, FastAPI 궁합 좋음, VPS 안에서 직접 운영

### Python 버전: 3.12

2026-11-19 보안 수정으로 로컬 `.python-version`과 Backend Docker base를 3.12.16으로 갱신했다. Pillow는 13.0.0, uv는 0.13.9를 사용하며 PostgreSQL 개발·CI 이미지는 16.16으로 고정한다. 변경 범위와 검증은 [의존성 보안 수정 기록](MODULES/INFRA/Security/IMPLEMENTATION_DEPENDENCY_SECURITY_UPDATES.md#2026-11-19-pillowvite-업데이트)을 따른다.

**이유**
- 3.13도 안정화됐지만 일부 C 확장(asyncpg, pydantic-core 등) 휠 배포·호환성이 3.12가 더 안전
- FastAPI/SQLModel/Alembic 전부 3.12에서 가장 검증됨
- 3.13의 free-threaded/JIT 기능은 이 프로젝트에서 필요 없음

### 패키지 매니저: uv

**이유**
- 2026 기준 새 Python 프로젝트의 사실상 디폴트 (poetry 대비 10~100× 빠름)
- 가상환경 + 의존성 + Python 버전 + lockfile을 한 도구로 관리
- Docker 이미지 빌드 시간·이미지 크기 모두 작음
- 이 프로젝트 의존성(FastAPI, SQLModel, asyncpg, pydantic) 모두 휠 잘 배포되어 uv의 약점(C 확장)과 무관

**탈락한 후보**
- poetry: publish 워크플로우만 약간 우위, 그 외 모든 면에서 uv 우위
- pip + venv 수동: lockfile/재현성 약함

---

## 인프라 결정

### 로컬 개발 기본 실행과 배포 확인 분리 (2026-11-23)

- 일상 개발은 PostgreSQL만 Docker로 실행하고 Astro `4321`, Vite 관리자 `5173`, uvicorn reload API `8000`을 WSL에서 실행한다. 루트 `pnpm dev`가 세 앱을 함께 관리한다.
- 개발 서버는 loopback에만 바인딩하며 포트가 점유되면 다른 포트로 우회하거나 기존 프로세스를 종료하지 않고 실패한다. 종료 시 자신이 시작한 앱 프로세스 그룹만 정리하고 DB는 유지한다.
- 로컬 Compose의 앱·Caddy는 `preview` profile로 분리한다. 기본 Compose는 DB만, `pnpm preview:up`은 빌드 산출물·프록시 확인용이다. 스테이징 배포는 별도 `deploy/compose.yml`과 release 정책을 유지한다.
- 개발 명령은 localhost의 FE/Admin/API URL과 development 쿠키 설정을 적용한다. 신규 결제는 끄고 공개 HTTPS가 필요한 결제·OAuth 외부 연동 검증은 스테이징에서 수행한다. 서버의 결제 URL 검증을 완화하지 않는다.
- [로컬 개발 가이드](guides/GUIDE_LOCAL_DEVELOPMENT.md)를 기준으로 실행한다.

### VPS: OVHcloud 싱가포르 (2026-11-22 변경)

**결정**: 첫 공개 테스트 환경은 VPS 한 대에 독자 사이트·관리자·FastAPI·PostgreSQL·Caddy를 Docker로 배포한다. 사용자가 OVHcloud `VPS-1 2027` 싱가포르 구매 완료를 보고했다. 기존 Hetzner 싱가포르 계획과 당시 가격·지연 추정은 현재 선택의 근거로 사용하지 않는다.

**구매 직전 최종 견적 (사용자 제공)**

- 2 vCore, RAM 4GB, SSD NVMe 40GB, Ubuntu 26.04, Local Storage 포함.
- `No commitment`, 월 **USD 5.35 세전**. 신원 확인 후 세금이 계산되는 견적이므로 실제 청구액·세금·결제 완료 영수증은 별도 미확인이다.
- Automated Backup Standard는 월 USD 0.50에 같은 금액의 할인이 적용됐다. 할인 기간·갱신 가격·보관 및 복구 조건은 미확인이다.
- 12개월 USD 54.48 선결제안도 비교했으나, 우선 무약정으로 사용성을 확인하고 장기 계약 여부를 재판단한다. 나중에도 같은 연간 가격을 보장하는 결정은 아니다.

**이유와 적용 범위**

- 가격뿐 아니라 업체의 운영 이력과 지속성을 고려해 선택했다. 싱가포르 서버의 한국 접속 성능과 앱의 CPU·메모리 사용량은 배포 후 측정한다.
- 이미 구현한 FastAPI 내부 스케줄러(웹훅 처리 15초, 결제 상태 재확인 30초, 예약 공개 60초)와 Docker 구성을 유지한다. Vercel·Supabase 등으로 서비스를 분산하는 구조 변경은 이번 범위에 포함하지 않는다.
- Cloudflare에서 서비스 도메인 구매·Active 상태는 사용자 확인 완료(2026-11-21, 실제 값은 로컬 기록). 비root SSH 키 로그인·기본 방화벽 정책은 2026-11-23 사용자 보고, staging DNS는 2026-11-22 조회로 확인했다. 2026-12-01에는 최신 develop의 원격 배포 성공과 사용자 브라우저 확인을 반영했다. 외부 포트 차단·root SSH 거부 직접 테스트와 백업 복구 리허설은 별도다. 도메인 등록 기간과 서버 약정 기간은 별개다.
- 구매 완료는 서버 제공 완료·SSH 접속·방화벽·DNS·HTTPS·배포 완료를 의미하지 않는다. 현재 로컬용 `compose.yml`·`Caddyfile`을 그대로 공개하지 않고 배포 설정과 기본 보안을 준비한다.
- 이번 구매는 개발·테스트 환경용이다. 정식 운영의 계정 소유권과 실결제 전환은 M7에서 확인한다. DB·secret 환경 분리는 CD 코드로 준비됐고 staging은 실제 배포를 확인했으나 production 활성화는 남아 있으며, 다른 계정으로 서버를 이전할 수 있다고 가정하지 않는다.

**배포 전 확인할 조건**

- 주문에는 `500 Mbps unlimited`가 표시됐지만 공개 Asia 안내에는 VPS-1 월 500GB 이후 10Mbps 제한이 남아 있다. 이번 싱가포르 2027 상품의 실제 트래픽 조건은 주문 약관에서 확인한다.
- 미국 사이트의 증설 문서에는 미국 외 지역 제한이 있다. 이번 Asia 계약의 싱가포르 상품에도 적용되는지는 미검증이며, 사양 변경을 즉시 할 수 있다고 가정하지 않는다. 필요하면 새 서버로 이전하는 절차와 비용을 확인한다.
- 업체 디스크 백업과 별도로 PostgreSQL 덤프를 R2에 보관하고 복구를 검증한다. 유료·미공개 원고 버킷은 계속 비공개로 유지한다.
- 공개 테스트 완료 조건은 FE/Admin/API HTTPS, 쿠키 로그인, 결제 redirect·webhook·서버 검증의 실제 동작이다. 브라우저 확인은 사용자가 수행한다.

공식 근거: [OVHcloud VPS 싱가포르](https://www.ovhcloud.com/asia/vps/vps-singapore/), [계약 기간과 갱신](https://docs.us.ovhcloud.com/en/account/billing/manage-commitments), [미국 사이트 증설 제한 안내](https://docs.us.ovhcloud.com/en/bare-metal-cloud/vps/upgrading-configuration), [Ubuntu 26.04 Docker 지원](https://docs.docker.com/engine/install/ubuntu/).

### 이미지 스토리지: Cloudflare R2

**이유**
- S3보다 저렴한 egress 비용
- Cloudflare CDN과 세트라 이미지 서빙 속도 자동 최적화
- Signed URL 지원 → 유료 콘텐츠 보호 가능

### 표지 서빙: 표지 전용 공개 버킷 분리 (2026-07-15 확정, M2 구현 완료)

**결론**: 표지(`cover.webp`)는 **별도의 공개 버킷 + 커스텀 도메인**으로 서빙한다. 원고(에피소드 이미지)가 든 `dweb` 버킷에는 **커스텀 도메인을 붙이지 않는다**.

**이유**
- ⚠️ **R2의 공개 설정은 객체 단위가 아니라 버킷 단위다.** 결정 당시 표지와 원고가 같은 `dweb` 버킷에 key prefix로만 구분돼 있어(`works/{id}/cover.webp` vs `works/{id}/episodes/...`), `dweb`에 custom domain을 붙이면 **미공개·유료 원고까지 서명 없이 받아지는** 위험이 있었다. 키가 UUID라 추측이 어려운 것은 권한 검증이 아니다. → 루트 `AGENTS.md`의 콘텐츠 보호 불변조건.
- 표지는 로그인 없이도 보여줄 공개 자산이라 서명이 불필요하다. 공개 버킷이면 URL이 고정이라 브라우저·CDN 캐시가 완전히 동작하고(서명 URL은 매 요청 문자열이 달라져 캐시 미스 + `<img src>` 교체로 재로드), egress도 무료다.
- 원고는 계속 비공개 버킷 + presigned URL. 두 방식은 독립적 - presigned를 쓰는 데 버킷 공개는 전혀 필요 없다. (관리자 미리보기용 발급은 F3에서 앞당김 - 아래 "원고 presigned GET" 참조. 독자용 결제 검증 잠금은 M3)

**미채택**: `dweb`에 커스텀 도메인 연결(위 위험), 표지에 presigned URL(공개 자산에 만료 URL은 캐시를 깨고, 응답마다 URL이 바뀌어 이미지가 재로드된다 - 관리자 화면 한정 임시방편으로는 가능하나 결국 공개 버킷으로 옮겨야 함)

**M1.5 F2 시점**: 표지 서빙 경로가 없어 관리자 목록/폼은 placeholder를 렌더링한다(업로드·저장은 정상 동작). 실제 표시는 M2에서 공개 버킷과 함께.

**현재 상태 (M2 완료)**: 공개 축소본은 `dweb-cover` 버킷과 `PUBLIC_ASSET_BASE_URL` 경로로 서빙하고, 원고는 비공개 `dweb` 버킷에 유지한다. 위 M1.5 문단은 도입 전 이력이다.

### 원고 presigned GET: 관리자 미리보기용은 F3에서 앞당김 (2026-07-15)

**결론**: 원고(에피소드 페이지)의 presigned GET 발급을 M3(결제·잠금)에서 통째로 기다리지 않고, **관리자 업로드 화면용 발급 경로만 M1.5 F3에서 먼저 구현**한다. `GET /admin/works/{id}/episodes/{id}/image-urls`(`require_owner`) + `r2_service.presign_get_urls()`(만료 600초).

**이유**
- F3의 draft 재진입 화면에서 업로드된 페이지를 보여줄 방법이 없으면 재배열·썸네일 선택이 키 번호 목록으로 전락한다(웹툰 워크플로에서 반쪽).
- "미결제 유저에게 이미지 URL 금지" 원칙과 충돌하지 않는다 - 발급 엔드포인트가 `require_owner` 뒤에만 있고, 관리자에겐 이미 `AdminEpisodeRead`로 R2 키 자체가 노출된다.
- M3는 이 발급 함수를 재사용해 **독자용 결제 검증 경로**만 얹으면 된다(중복 구현 없음).

**규칙**: presigned URL은 만료되는 일회성 값 - 서버·클라 어디서도 캐시하지 않는다(매 요청 발급, 프론트 쿼리는 staleTime/gcTime 0).

### 뷰어 이미지 로딩: 즉시 전량 요청 + `fetchpriority` (2026-07-19 확정, 구현은 M2 F1)

**결론**: 뷰어 본문 이미지는 **lazy load하지 않고 페이지 진입 시 전부 요청**한다. 앞 2~3장에 `fetchpriority="high"`, 나머지에 `low`. presigned 만료 대응(`onerror` → content 재요청)은 **폴백**으로만 남긴다.

**이유**
- **만료 회피가 구조적으로 된다.** presigned는 이미지가 아니라 **URL**이 만료되고, 검사는 *새 요청*에만 걸린다 - 위험한 건 스크롤로 나중에 받는 하단 이미지다. lazy면 천천히 읽는 독자의 하단 이미지가 403이 나고, 한 번에 발급한 세트라 그 시점 이후 전부가 동시에 죽는다. 즉시 전량 요청하면 모든 GET이 발급 후 수 초 안에 끝나 **만료 구간에 진입하지 않는다**. TTL 600초와 캐시 금지 규칙(위 "원고 presigned GET")을 그대로 둔 채 문제만 사라진다.
- **독자는 진입 지연보다 읽는 중 끊김에 훨씬 민감하다.** lazy는 만료 주기마다 빈 칸 → 재요청 왕복(403 → content 재요청 → 재다운로드)이 반복된다.
- R2는 egress가 무료라 전량 요청의 **우리 쪽 대역폭 비용이 사실상 0**이다. 남는 비용은 독자의 모바일 데이터와 초기 로딩 시간뿐.

**규칙**: `fetchpriority`는 곁다리가 아니라 성립 조건이다. 요청이 동시에 나가도 대역폭은 하나라, 수십 장이 HTTP/2 다중화로 경쟁하면 첫 이미지도 지분만큼만 받아 **첫 화면이 lazy보다 느려진다**(순서 대기가 아닌 대역폭 경쟁이라 눈에 덜 띄지만 지연은 실재). **우선순위 없는 eager는 채택안이 아니다.**

**재검토 조건**: 회차당 총 전송 바이트는 **미실측**이다(장수는 작가 입력에 달렸고, 콘텐츠 모델이 글+이미지 혼합이라 순수 웹툰 50장 형태가 아닐 수 있다). M2 F1 DoD에 실측 기록을 넣는다. 모바일에서 5MB를 크게 넘겨 진입이 무거우면 답은 **lazy 복귀가 아니라 서명 쿠키**(아래)다.

**미채택**
- **lazy load**: 위 만료 문제의 원인 제공자. 이 프로젝트에선 presigned와 상극이다.
- **서명 쿠키(고정 URL + 경로 단위 권한)**: 파일 많고 세션 긴 뷰어의 정석이고 캐시·깜빡임 면에서 최선이지만, **Cloudflare엔 네이티브 기능이 없다**(공식 문서 확인 2026-07-19). 공개 버킷 보호 수단은 ① **Zero Trust Access**(문서상 "teammates만 접근할 버킷용" - IdP 전제라 불특정 독자 불가) ② **WAF Token Authentication**(`is_timed_hmac_valid_v0()` - 토큰이 **쿠키가 아니라 URL 쿼리 파라미터**라 결국 서명 URL이고 캐시 안정성 이득이 안 온다 + **Pro 플랜 이상** 필요) ③ **Worker 직접 구현**(시크릿 공유·배포 파이프라인·요청당 과금이 붙는 인프라 신설) 셋뿐이다. M2는 무료 구간만 서빙해 보안 경계가 URL이 아니라 **서버 절단**이라 불필요 → **M3에서 재검토**(회차 크기 실측 + 구매자 스코프가 생기는 시점).
- **무료 구간 이미지를 공개 버킷에 복사**: "무료니까 공개해도 되지 않나"의 답. **유료 경계는 작가가 언제든 옮길 수 있는 가변 값**이라, 복사본이 나중에 유료 구간이 되면 **만료 없이 영구히 새어 있다**(위 "표지 서빙"의 버킷 단위 공개 함정과 같은 계열 - 공개 버킷 사고는 되돌릴 수 없다).
- **TTL 장기화**: 캐시 금지·짧은 만료 규칙과 긴장(새면 오래 유효).

**사실 기록(공식 문서, 2026-07-19)**: presigned URL은 **커스텀 도메인에서 쓸 수 없다** - *"Presigned URLs work with the S3 API domain and cannot be used with custom domains."* 원고 이미지는 항상 `<account-id>.r2.cloudflarestorage.com`에서 온다(우리 도메인이 아니다). 표시용 `<img>`는 CORS 대상이 아니라 실사용엔 무관하지만, "원고에도 커스텀 도메인을 붙여 통일"은 애초에 성립하지 않는다(붙여도 presigned가 안 먹고, 붙이는 것 자체가 버킷 단위 공개라 금지).

### 에피소드 콘텐츠 모델: 문서형(TipTap JSON) + 회차 내 유료 경계 (2026-07-15, F3 재설계)

**결론**: 회차 본문을 "이미지 배열(image_keys)"에서 **스키마 제한 JSON 문서(`episodes.content`, TipTap/ProseMirror 포맷)**로 재설계한다. 글+이미지 혼합 본문이며, 문서 최상위의 `paywall` 노드(최대 1개)가 유료 경계 - 경계 앞 = 무료 미리보기, 뒤 = 유료(포스타입식 부분공개). `is_free`는 직접 입력을 폐지하고 경계 위치에서 서버가 파생한다. image_keys는 업로드 매니페스트(소유 키 전량)로 의미 축소.

**이유**
- 에피소드 화면은 네이버 블로그·포스타입식 게시글 에디터여야 하고, 유료 시작 지점은 작가가 본문 안에서 드래그로 정한다(2026-07-15 확정: 경계 = 회차 내 콘텐츠 경계, 글도 쓰는 에디터, 미니멀 툴바 - 굵게·기울임·밑줄·취소선·링크·구분선).
- **HTML을 저장하지 않는다** - 노드·마크 화이트리스트(`lib/content_doc`)가 곧 방어선이라 임의 태그·속성이 존재할 수 없고(XSS 원천 차단), 링크 href는 http(s)만.
- TipTap 채택 근거(실측): `@tiptap/react` 주간 다운로드 10,499,722 vs `lexical` 3,884,165 (api.npmjs.org, 2026-07-08~14 집계). MIT. `@tiptap/core`의 `generateHTML`이 React 없이 동작해 M2 Astro 뷰어의 서버 렌더에 그대로 쓸 수 있다. paywall은 custom node(draggable 내장).
- 뷰어(M2)가 미착수라 지금이 문서형으로 바꿀 마지막 싼 시점 - 기존 행 백필은 image_keys를 image 노드로 나열(+유료 회차면 paywall 선행 = "전체 유료" 의미 보존)로 끝난다.

**규칙**: 상한 노드 3,000·텍스트 100,000자·깊이 20(DoS 가드). content의 image 키 ⊆ image_keys(임의 키 주입 차단). 대표 이미지도 `thumbnail IS NULL OR thumbnail IN image_keys AND thumbnail IN content image keys`를 만족해야 한다(2026-08-21 보강). `image_keys`는 업로드 소유권 매니페스트일 뿐 표시 구성의 진실이 아니므로 대표 이미지 후보는 현재 편집 문서의 이미지 키만 문서 순서로 중복 제거해 보여준다. content·image_keys·thumbnail 쓰기는 검증에 사용한 content·thumbnail 스냅샷까지 조건부 UPDATE로 묶어 stale 요청을 409로 거부한다. 유의미 내용 없는 문서는 `EMPTY_DOC`으로 정규화(스케줄러 SQL 가드의 성립 조건). 공개 요건 = 본문에 유의미 콘텐츠(글/이미지 - 글만 있는 회차도 공개 가능). 미구매 독자 응답은 **서버가 경계 이전 노드만 잘라 반환**(클라 숨김 금지 원칙). ⚠️ 이 절단은 원래 M3 소관으로 적었으나 **M2로 앞당겨 2026-07-21 구현 완료**(부분 무료를 M2에서 보이게 하려면 절단이 M2 소관 - M2_foundation 결정 1). M3는 여기에 구매 검증 + 경계 뒤 포함 반환만 얹는다.

**미채택**: HTML 저장(새니타이저 의존 + XSS 면적), 회차 단위 유료 유지(경계 맨 앞 배치 = 전체 유료라 상위 호환인데 표현력만 잃음), Lexical(다운로드 열세 + 프레임워크 종속 심함), is_free 직접 입력 유지(경계 위치와 이중 진실 - 불일치 버그 온상).

**0원 유료 구간 발행 방지 (2026-12-23, #177)**: 가격 0원은 무료 전문의 근거가 아니다. 유료 경계 뒤 유효 콘텐츠가 있는 회차를 공개·예약하거나 해당 발행 설정을 수정할 때 `episodes.price ?? works.episode_base_price > 0`을 서버가 검증한다. 작품 기본가 변경도 공개·예약 회차의 상속 가격을 무효화할 수 없다. 비공개·미예약 작성본과 공개 회차의 별도 편집본 임시저장은 허용한다. 기존 잘못된 회차는 유료 절단을 유지하고 판매 준비 중으로 안내하며, 원고·가격·구분선을 자동 변경하지 않는다. 무료 전문은 유료 구간을 없애는 명시적 편집으로 만든다. 이는 기존 intent의 양수 조건을 발행 경계에 맞춘 것으로, 아직 미검증인 PG별 최소 결제 금액을 확정한 결정은 아니다. [구현·회귀 검증](MODULES/BE/Episodes/IMPLEMENTATION_ZERO_PRICE_PAYWALL.md).

**여파**: 글 작성이 본문 모델에 내장돼 "소설 뷰어" 보류의 전제 일부가 해소되지만, 전용 소설 뷰어(뷰어 설정·이어보기 UX 등)는 여전히 보류 항목으로 유지. `viewer_progress.page_no`는 M2에서 블록 index로 재해석했고, 블록 내부 위치는 `block_offset_bp`로 보강했다.

**발행본/편집본 분리 (2026-07-23, #86)**: "임시저장 = `is_published=false`"라는 등식을 폐지한다. 공개 회차에서 임시저장이 `content`를 덮으면 미완성 원고가 즉시 라이브 반영되는 사고 경로였다(발행된 회차에선 '임시'가 아니었음). `episodes.draft`(JSONB, nullable)에 **편집본 봉투** `{"title", "subtitle", "content"}`를 저장하고(본문만 담으면 공개 회차의 제목 수정이 여전히 즉시 반영되는 반쪽 분리라 메타 포함), 서버 불변식으로 고정한다: ① draft·content 동시 전송 422 ② **공개 회차의 content는 `is_published` 동반 요청(발행 액션)만 덮을 수 있다**(위반 409 + 조건부 UPDATE `WHERE is_published=false`로 스케줄러 공개 전환 race까지 원자 봉쇄) ③ content 쓰기는 draft를 항상 NULL로 소진(발행 = 승격, 별도 promote 엔드포인트 없음 - 에디터가 항상 최신 문서를 들고 있어 stale draft 승격 혼동이 없다) ④ draft 검증은 발행본과 동일(`validate_content` + image_keys 부분집합, 매니페스트 축소가 draft 참조 키를 지우면 422). draft는 owner 전용 `AdminEpisodeRead`에만 노출 - 독자 DTO 금지(미발행 원고 유출). 신규 회차는 기존대로 `content` 직접 편집(비공개라 그 자체가 draft - "아직 발행 안 함"과 "임시저장"은 문구만 분리). **미채택**: 스냅샷 테이블(버전 이력 - 1인 작가·단일 편집 세션에 과함), stateless promote 엔드포인트.

**⚠️ 저장 스키마 ≠ 독자 응답 스키마 (2026-07-21, M2 B2 구현에서 확정)**: 화이트리스트는 서버·에디터·뷰어 3곳이 동일해야 하지만 **image 노드의 attrs만 의도적 예외**다. 저장은 `attrs={"key": R2키}`, 독자 응답은 `attrs={"src": presigned URL}`로 **교체**해 내보낸다(key를 남긴 채 src를 더하면 원본 키가 응답에 실린다). 저장 스키마는 "무엇을 받아들일까"(입력 검증·XSS 방어선), 응답은 "무엇을 보여줄까"의 계약이라 원래 다른 것이고, R2 키는 내보낼 수 없는데 뷰어는 URL 없이 렌더할 수 없다. **M2 그룹 F 렌더러는 `src` 기준**으로 구현할 것. 노드·마크 화이트리스트 자체는 동일하다.

**예약 발행창 초기 표시와 취소 (2027-01-02, #178)**: 비공개 회차에 `published_at`이 있으면 발행창은 예약 공개와 기존 일시로 시작한다. 일시 표시·변경 입력은 브라우저 현지 시간대이며, 수정하지 않은 예약 시각은 원래 순간과 정밀도를 유지한다. 창 안의 지금/예약 전환은 입력값을 보존하고, 취소는 저장 요청 없이 닫아 재진입 시 저장값으로 돌아간다. 제출할 때만 예약은 `published_at` 단독, 지금 공개는 `is_published: true`를 보낸다. 공개 회차의 수정 반영에는 예약 선택을 노출하지 않는다. 미래 시각 검증과 #177 가격 검증은 유지한다. [상세 계약·검증](MODULES/ADMIN/Episodes/IMPLEMENTATION_EPISODE_EDITOR.md#예약-정보-초기-표시와-전환취소-178-2027-01-02).

### 웹서버: Caddy

**이유**
- HTTPS 자동 처리 (Let's Encrypt 연동 자동)
- 설정 파일이 Nginx보다 훨씬 단순
- 1인 개발 초기에 설정 실수 줄이기 위해 선택
- 나중에 Nginx 전환 가능 (Docker 컨테이너만 교체하면 됨)

### 결제: 포트원

**이유**
- 한국 개발자 자료 최다
- SDK 하나로 카드/카카오페이/토스페이 한 번에 연동
- FastAPI 연동 예제 존재

---

## 기능 범위 결정

### 확정 기능

**콘텐츠/뷰어**
- 작품 목록 → 에피소드 목록 → 뷰어 3단계 구조
- 세로 스크롤 웹툰 뷰어
- N화까지 무료, 이후 Signed URL 잠금
- 드래그/복사 차단, 이미지 우클릭 저장 차단
- 랜딩(`/`) 히어로 + 커미션 홍보 (M2 공개 SSR, 옛 "작가 소개 페이지" 재정의 - 아래 결정 참조)

**결제**
- 에피소드 개별 구매 / 전편 구매
- 카드, 카카오페이, 토스페이 (포트원)
- 구매 내역 확인

**계정**
- 회원가입/로그인 + 소셜 (카카오, 구글)
- 구매 목록
- 알림 설정 (새 에피소드 / 새 커뮤니티 게시글 / 댓글 답글)

**소통**
- 하트 + 댓글 + 답글
- 후원 기능
- 커뮤니티 게시판 (근황, Q&A, 투표)

**관리자**
- 에피소드 업로드/관리
- 수익 확인
- 독자 통계
- 업로드 리마인더 알림
- 커미션 접수(신청 폼 + 관리 화면, 정적 홍보는 M2로 분리 - 아래 결정 참조)

### 랜딩 페이지 구성 + 커미션 단계 분리 (2026-07-26 확정, 구현은 M2 그룹 G)

**결론**: 메인 랜딩(`/`, 현재 빈 플레이스홀더)을 **등록 최신순 작품 중앙 캐러셀 + 소형 작가 프로필 스트립 + 커미션 홍보**로 재설계한다. `works`에는 대표작 지정 필드가 없고 공개 목록은 등록 최신순이므로 첫 작품을 최초 중앙에 놓는다. 모바일은 중앙과 양옆 최대 3개, `sm` 이상은 최대 5개를 단계형으로 배치하고 버튼·카드·키보드 방향키·도트 인디케이터로 순환한다. 별도 작품 그리드는 두지 않는다. 프로필 스트립은 독립된 admin 작가 프로필 화면에서 편집하는 소개용 작가명·업로드 이미지·Twitter URL·Postype URL과 `landing_intro` 문구를 사용하며, 소개 문구가 비어 있으면 영역을 숨긴다. 소개용 작가명은 이 스트립 안에서만 사용하고 Navbar·Footer·문서 제목·SEO 문구의 전역 브랜드명 `도군`은 고정한다. 프로필 설정 행이 없을 때만 기존 화면과 같은 기본 소개명과 서비스 홈 URL을 제공한다. 랜딩 커미션은 작가 지정 순서의 앞 4개를 작은 썸네일 그리드로 보여준다. 커미션은 `/commission` 상세 페이지로 분리하되 **이번 단계는 가격·일정·예시·모집 상태와 신청 기능 준비 안내까지만** 제공하고, 실제 내부 신청 폼·이메일 접수는 M5에서 얹는다. 소개 분량이 많아지면 그때 별도 `/about`을 재검토한다.

**이유**
- 작가가 연재와 커미션을 함께 운영한다 - 랜딩 하나가 독자·의뢰인 두 관객에 매핑돼야 발견성이 산다. 빈 플레이스홀더로 두면 이 매핑이 안 생긴다.
- COMM-13(`/commission`, PRD)은 원래 "가격·일정·예시 + 신청 폼"이 한 덩어리라 M5 전체를 기다려야 했다. 정적 홍보와 접수 시스템(신청 폼 이메일 발송 + admin 관리 화면)을 층으로 나누면 정적 부분만 앞당길 수 있다 - M2 결정 1의 "절단(무료 구간)은 M2, 구매 검증은 M3"와 같은 층 분리 패턴.
- 별도 "작가 소개" 페이지보다 랜딩 히어로 + 커미션 페이지가 이미 bio·SEO 표면을 제공한다 - 페이지를 하나 더 만드는 것은 지금 시점에 과함(YAGNI). 소개 분량이 늘어나면 그때 분리 재검토.

**구현 전환(2026-08-13)**: 작가는 리포 파일을 직접 편집하지 않으므로 마크다운 content collection 방식을 폐기했다. M2 G 선행 PR에서 `commission_items`·`site_texts`와 owner 전용 admin 편집 화면, 공개 조회 API를 이미 구현했다. `/`와 `/commission`은 이 값을 재배포 없이 반영하도록 Astro SSR + 60초 공개 캐시로 렌더한다. 일부 조회가 실패하거나 아직 저장되지 않은 문구가 404이면 빈 상태가 첫 저장 뒤 남지 않도록 해당 페이지 응답은 `no-store`다.

**외부 CTA 폐기(2026-08-13)**: 외부 커미션 플랫폼·메일 링크를 임시 신청 경로로 두지 않는다. 우리 사이트의 카드·가격·샘플·모집 상태와 외부 플랫폼을 이중 관리하면 값이 어긋나고, 잠깐 쓰고 버릴 URL 설정 계약이 생긴다. M2는 신청 기능 준비 안내까지만 제공하고, M5에서 `CommissionItem.id`와 연결된 내부 신청 폼을 단일 신청 경로로 연다.

**미채택**: 랜딩을 그대로 빈 페이지로 두고 그룹 G를 원안(`/about`)대로 진행 - 커미션 발견 경로가 없어 위 이유 1과 충돌. 커미션 신청 폼까지 M2에 통째로 앞당기기 - 접수 시스템(이메일 발송·admin 관리 화면)은 결제·운영 도구와 붙어 있어 M5 스코프 확장이 더 크다(COMM-13은 P1이지 P0가 아님). 외부 CTA를 임시로 두기 - 위 이중 관리와 폐기 비용 때문에 채택하지 않는다.

**적용 범위**: `/`·`/commission` 공개 SSR 페이지 = M2 그룹 G(재정의, `M2_foundation.md` 참조). `/commission`에 내부 신청 폼 추가 + BE 이메일 발송 + admin 접수 관리 화면 = M5(README 커미션 항목).

### 보류/나중에 추가

| 기능 | 보류 이유 |
|------|----------|
| 멤버십/구독 | 초기 에피소드 개별 구매로 시작, 수요 확인 후 추가 |
| 묶음 할인 | 기본 구조 완성 후 추가 |
| 무통장 입금 | 가상계좌 운영 복잡도, 나중에 추가 |
| 소설 뷰어 | 웹툰 우선, 뷰어 타입 선택 구조만 열어둠 |
| 포렌식 워터마크 | VPS 성능 이슈 + 포스타입도 미적용, 나중에 연구 |
| Grafana | 초기엔 VPS 콘솔의 기본 지표 활용, OVHcloud 실제 제공 지표는 배포 때 확인. 트래픽 증가 뒤 재검토 |
| 관리자 IP 화이트리스트 | 안정화 후 추가 |

### 제외 결정

| 기능 | 제외 이유 |
|------|----------|
| 다크모드 | 불필요하다고 판단 |
| 다운로드 소장 | 불법 유포 위험 |

---

## 콘텐츠 보호 전략 결정

**채택: 드래그/복사 차단 + 이미지 저장 차단 + Signed URL**

**검토했으나 제외한 방식들**

| 방식 | 제외 이유 |
|------|----------|
| Visible 워터마크 | 작품 감상 방해, 포스타입도 미사용 |
| 포렌식 워터마크 | VPS 성능 이슈, JPEG 압축 시 픽셀 파괴 |
| EXIF 메타데이터 | 카카오톡 전송만 해도 자동 삭제됨 |
| 다운로드 파일 제공 | 불법 유포 위험 |

**참고: 포스타입의 현재 방식**
- 드래그/복사 차단, 이미지 저장 차단
- Invisible 워터마크는 연구 단계, 미적용

---

## 보안 결정

### 관리자 로그인: 2FA(TOTP) 적용

**이유**
- 관리자 계정은 결제 데이터, 독자 개인정보, 콘텐츠 업로드 권한을 모두 보유
- 관리자 IP 화이트리스트는 안정화 후로 보류 → 그동안 비번 단독 보호는 위험
- TOTP는 무료(Google Authenticator 등) + 구현 단순 (시크릿 + 6자리 코드 검증)

**구현 방향**
- 흐름: 이메일/비번 검증 → TOTP 코드 검증 → JWT 발급
- 시크릿은 DB에 저장, 클라이언트에 절대 노출 금지
- 백업 코드는 1차 구현에서는 제외 (시크릿 분실 시 DB 직접 조작으로 복구)
- ⚠️ 2026-07-06(M1.5 B2) 구현 확정: `/admin/2fa/confirm`(TOTP 등록 후 첫 코드 검증) 성공 시 **재로그인 없이 즉시 인증쿠키 발급**. 그 시점엔 비번(1단계 pending 쿠키로 증명)과 TOTP 코드가 모두 검증된 상태라 2단계 로그인과 동등하기 때문. 상세: `docs/milestones/M1.5_foundation.md` B2.
- ⚠️ 2026-07-08(M1.5 B3) 구현 확정: **owner 세션 발급 지점 봉쇄** - owner의 세션(인증 쿠키)은 TOTP 경로(`/admin/login`→`/admin/login/totp`, `/admin/2fa/confirm`)로만 열린다. 일반 `/auth/login`·구글 OAuth는 owner면 generic 거부 → "owner의 유효 세션 = 전부 TOTP 통과" 불변식. 판정은 `auth_service.requires_totp_login` **단일 헬퍼** - **새 로그인 경로(카카오 등)를 추가하면 세션 발급 전 반드시 이 헬퍼를 통과시킬 것**. 승격 스크립트는 기존 세션 전부 revoke + 비번 없는(소셜 전용) 계정 승격 거부(락아웃 방지). `require_role`은 owner인데 TOTP 미활성이면 403(승격 직후 잔존 access 차단). 승격 표식(JWT 클레임/refresh 컬럼) 대안은 마이그레이션·JWT 최소설계 위반·FE 표면 확대로 탈락.
- **신뢰 기기**("이 기기에서 30일간 2단계 인증 생략", 2026-07-08 사용자 요청): TOTP 검증 성공 시 `remember_device` 옵트인으로 발급. DB `trusted_devices`(opaque 토큰의 HMAC 해시, revoke 가능) + HttpOnly 쿠키(Path=/admin, SameSite=Strict), **절대 만료 30일**(슬라이딩 없음). 비밀번호는 여전히 필수 - 쿠키는 TOTP(2차 요소)만 대체. `created_at >= totp_confirmed_at`인 행만 유효 → TOTP 재등록(분실 복구) 시 옛 기기 신뢰 자동 실효. stateless 서명 쿠키는 30일 크리덴셜인데 revoke 불가라 탈락(장수명 크리덴셜 = DB+해시 패턴 일관). ⚠️ 비밀번호 변경 기능(P1) 도입 시 신뢰 기기 일괄 revoke 규칙을 함께 구현할 것.
- ⚠️ 2026-07-22(#56) **TOTP 코드 replay 방지**: `users.totp_last_step`에 성공 검증된 time-step을 기록하고 **엄격 증가(매칭 step > last_step)만 통과** - valid_window(±30s) 창 안의 같은/이전 코드 재제출을 거부한다(RFC 6238 verifier 요구). 전진은 **조건부 UPDATE**(refresh 회전 선점과 같은 rowcount 패턴)로 원자화 - 같은 코드 동시 제출(실시간 릴레이 race)도 한쪽만 승자. `lib/totp.verify_code`는 매칭 step 반환으로 재구현(pyotp `verify()`는 bool만), setup 재등록 시 last_step 리셋(수동 복구 잔재 자가치유 - step은 시크릿이 아니라 시각 기반이라 이월됨). 상세: `docs/MODULES/BE/Auth/IMPLEMENTATION_ADMIN_2FA_LOGIN.md` §3.

**탈락한 후보들**
- SMS 2FA: SIM 스와핑 위험 + 발송 비용
- 이메일 OTP: 메일 계정 탈취되면 무력화
- WebAuthn: 1인 운영 초기엔 과함, TOTP만으로 충분

### 이메일 인증 필수

**이유**
- 환불 처리 시 정상 이메일로 안내해야 함 → 가짜 이메일로 가입하면 환불 통지 불가
- 결제 영수증 발송, 비밀번호 재설정 등 핵심 플로우가 이메일 의존
- 소셜 가입(카카오/구글)은 이미 검증된 이메일이라 별도 인증 생략 가능

**구현 방향 (2026-11-23 사용자 요청으로 가입 순서 변경)**
- 일반 가입은 이메일 입력 → Resend로 받은 6자리 인증번호 입력 → “이메일이 인증되었습니다” 표시 → 닉네임·비밀번호·비밀번호 확인 → 최종 가입 순서다. 이메일 인증 전에는 `users` 행을 만들지 않는다.
- 인증번호는 암호학적 난수로 생성하며 10분 유효하다. challenge별 최대 5회 검증과 이메일별 재발송 간격 60초를 DB 잠금으로 적용한다. IP 요청 제한도 유지한다. 코드는 challenge ID와 결합한 HMAC 해시만 저장하고, 인증 성공 뒤에는 재사용할 수 없다. 가입 화면 안에서 서버가 확인한 완료 상태를 표시한다.
- 인증 요청 시 이미 사용 중인 이메일이면 인증번호 대신 기존 계정 안내 메일을 보낸다. 미인증·탈퇴 계정도 이메일 UNIQUE 점유 여부를 기준으로 동일하게 처리한다. 공개 응답과 재발송 제한은 신규 주소와 같고, 중복 주소에는 유효한 가입 인증번호나 증명을 발급하지 않는다. 최종 가입의 중복 확인은 요청 사이 계정 생성 경합을 막기 위해 유지한다.
- 신규 가입 인증 메일은 Resend에 게시된 `email-verification` alias 템플릿으로 발송한다. 변수 `verifycode`에는 앞자리 0을 보존한 6자리 문자열을 전달한다. 본문·발신자·제목은 Resend 템플릿에서 관리하며 요청의 `from`·`subject`는 생략한다. 중복 가입 안내는 사용자 승인 alias `already-registered`(2026-11-27 변경)와 `loginurl` 변수로 발송한다. 기존 미인증 계정의 인증 링크 재발송은 HTML 메일이므로 `EMAIL_FROM`을 유지한다.
- 인증 성공 시 API 호스트의 HttpOnly 가입 증명 쿠키를 15분 발급한다. 최종 가입은 서버가 증명의 이메일·만료·미사용 여부를 다시 확인하고, 인증된 계정 생성과 증명 소비를 한 트랜잭션에서 처리한다. 새 계정을 자동 로그인하지 않고 로그인으로 안내한다.
- 가입 증명은 새 `signup_email_verifications` 테이블에서 관리한다. 기존 미인증 계정의 `email_verifications` 링크와 `POST /auth/verify-email`, 재발송 경로는 호환성을 위해 유지한다. 기존 링크는 1시간 유효하며 GET으로 소비하지 않는다.
- 가입 인증 행은 기존 정리 작업(기동 직후·24시간마다)에 포함한다. 코드와 발급된 증명이 모두 만료되고 마지막 발송 후 60초가 지난 행만 삭제해 유효한 가입 증명이나 재발송 제한을 제거하지 않는다.
- 기존 계정을 새 가입 요청으로 덮어쓰지 않는다. 신규·중복 응답은 비열거 정책을 유지한다. 비밀번호 확인은 클라이언트 입력 검증이며 서버에는 실제 비밀번호만 전송한다.
- 결제의 `users.is_email_verified` 서버 검증은 유지한다. 무료 공개분은 비회원도 열람할 수 있다.
- 미인증 계정은 일반 로그인·refresh·인증된 계정 접근을 거부한다. 배포 전에 만들어진 미인증 계정의 기존 세션도 인증 상태 확인에서 거부하며, 기존 인증 링크·재발송으로 이메일을 인증한 뒤 다시 로그인해야 한다. 과거의 “미인증 로그인 허용, 결제만 차단” 정책은 폐기한다.

### 환경 베이스 URL: config.py에서 조립

**이유**
- OAuth 콜백 URI, CORS 허용 도메인, Signed URL 생성 등 동일한 베이스 URL이 여러 곳에서 필요
- env에 평면적으로 두면 환경(dev/prod) 이동 시 4~5군데 동시 수정 필요 → 누락 사고 잦음

**구현 방향**
- env: `APP_BASE_URL`(독자 사이트), `ADMIN_BASE_URL`(관리자), `API_BASE_URL`(백엔드) 세 개 정의
- `config.py`에서 `CORS_ORIGINS`는 app/admin 베이스로, `KAKAO_REDIRECT_URI`/`GOOGLE_REDIRECT_URI`는 **`API_BASE_URL`**(백엔드)로 조립
- env에 콜백 URI/CORS 직접 박지 않음
- ⚠️ 2026-06-14(D1) 정정: OAuth redirect_uri는 **백엔드 주소(`API_BASE_URL`)** 기준. 아래 "구글 OAuth: BFF" 참조. (초기엔 `APP_BASE_URL` 기준이었으나 콜백 수신 주체를 백엔드로 확정하며 변경)

### 구글 OAuth: 백엔드가 콜백 수신 (BFF 표준, M1 D1, 2026-06-14 확정)

**결정: authorization code flow를 백엔드가 받는다(BFF). 프론트는 "구글로 로그인" 버튼만.**

- 업계 표준(NextAuth/Django allauth/Spring Security/Passport)이 전부 백엔드 콜백 수신. IETF "OAuth 2.0 for Browser-Based Apps" BCP도 BFF 권장(토큰을 JS에 두지 말 것).
- "프론트가 콜백 받기"의 표준형은 브라우저(JS)가 토큰을 직접 교환·보관하는 것이라 우리 규칙(HttpOnly만, JWT localStorage 금지)과 충돌. 초기 문서(`callback.astro`)는 이 점을 놓친 설계라 폐기.
- `__Host-` host-only 인증 쿠키는 **API 호스트(백엔드)가 자기 응답에서 Set-Cookie** 해야 하므로 백엔드 콜백 수신과 자연 정합.
- 흐름: `GET /auth/login/google`(state·nonce 쿠키 set + 구글로 302) → 구글 → `GET /auth/callback/google`(백엔드: code 교환·id_token 검증·유저 처리·인증 쿠키 set) → `APP_BASE_URL` 홈으로 302.

**검증/방어 (공식 문서 기준: identity/protocols/oauth2/web-server + openid-connect)**
- id_token은 `google-auth`로 서명(JWKS)·`iss`·`aud`·`exp` 검증, `nonce`는 수동 대조. JWKS fetch는 sync라 `anyio.to_thread` 오프로드.
- `state`(CSRF) + `nonce`(replay)를 단명 서명 JWT 쿠키(`oauth_tx`, SameSite=Lax)로 stateless 운반.
- **PKCE 제외**: 공식 server-side 플로우는 state 기반이고, 컨피덴셜 클라이언트(client_secret 보유)라 코드 탈취돼도 secret 없이는 교환 불가 → PKCE 이득 미미. (원하면 방어심도로 추가 가능)
- `access_type=offline` 미설정(구글 API 지속 호출 불필요, 로그인엔 id_token만 필요).
- **자동 병합 금지(Q6)**: 같은 이메일의 비-소셜 계정이 있으면 병합 안 하고 안내. **open redirect 차단**: 복귀경로 파라미터 미지원(홈 고정).

### 비밀번호 해싱: bcrypt pre-hash + pepper (M1 B1, 2026-06-02 확정)

**라이브러리: `bcrypt` 직접 (5.x)**
- passlib 탈락: 마지막 릴리스 2020, 사실상 미유지보수 + bcrypt 5.0.0에서 passlib bcrypt 백엔드가 깨짐. 단일 알고리즘 확정이라 다중 해시 추상화 불필요.
- argon2id 아닌 bcrypt cost=12: 소형 VPS(Hetzner CX22) 메모리 제약 - argon2id는 메모리 하드라 동시 로그인 시 압박 + 파라미터 낮추면 오히려 약해질 위험. OWASP도 work factor ≥10 허용.

**해싱 구조: OWASP pre-hash**
```
bcrypt( base64( hmac_sha384(password, key=PASSWORD_PEPPER) ), gensalt(cost=12) )
```
- 한 구조로 (a) bcrypt 72바이트 한도 제거(긴 비번 허용, base64 출력 64자<72), (b) pepper 적용, (c) password shucking·null 바이트 방어를 동시 해결.
- HMAC은 raw `digest()`(48B)→base64. `hexdigest`(96자)는 72바이트 초과로 truncate되니 금지.
- bcrypt는 ~250~350ms CPU 블로킹이라 `anyio.to_thread.run_sync`로 오프로드(이벤트 루프 비블로킹).

**pepper 키 관리**
- `PASSWORD_PEPPER`(비번 pre-hash) / `TOKEN_PEPPER`(refresh·이메일 토큰 post-hash, B2)를 **분리**. JWT 서명용 `JWT_SECRET`과도 별개. (키 분리 원칙 + pre/post-hash 성질 차이)
- pepper는 DB 밖(env/`SecretStr`)에 보관, 로그 마스킹. default 없는 필수 설정(미설정 시 기동 실패).
- **제약: pre-hash pepper는 로테이션 불가** - 교체하려면 원문 비번이 필요해 전 유저 비번 재설정 강제. (토큰 pepper는 post-hash라 재-HMAC으로 로테이션 가능)
- 상세 원리: study `secret-hashing`, 계획: `docs/milestones/M1_foundation.md` B1.

### 네비 로그인 표시: 비-HttpOnly 힌트 쿠키 (2026-06-21 확정, 2026-11-14 표시 방식 보완)

**현재 결정 (2026-11-23): 일반 메뉴와 뷰어의 공통 React `AccountMenu`는 힌트 쿠키 유무와 무관하게 인증 API로 계정을 확인한다. API와 프런트가 다른 호스트이면 API의 host-only `login_hint`는 프런트에서 읽을 수 없으므로, 이 쿠키를 로그인 확인 요청이나 개인 진행도 조회의 조건으로 사용하지 않는다. 쿠키를 읽을 수 있는 환경에서만 초기 표시 최적화에 사용한다. 인증 쿠키의 host-only 범위와 공유 HTML의 비개인화는 유지한다.**

`@base-ui/react` Menu의 포털·키보드·포커스 처리를 사용한다. 닉네임 드롭다운에는 마이페이지·구매내역·설정·로그아웃을 둔다. 메뉴 링크는 회색 `bg-hover`와 둥근 버튼 스타일로 통일한다. 로그인 확정은 refresh 복구를 포함한 `/auth/me` 결과이며 일시 장애를 로그아웃으로 단정하지 않는다. 아래 2026-11-14 기록의 힌트 기반 동기 표시는 가능한 환경의 최적화로만 남긴다.

2026-11-13의 `client:load` 전환에서 pre-paint 보정을 제거해 로그인 라벨이 닉네임으로 바뀌는 깜빡임이 재발했다. 2026-11-14에는 일반 메뉴를 `AccountMenuEntry.astro`의 `client:only="react"` 경계로 감싸고, 마운트 전 Astro fallback 링크만 인라인 스크립트로 보정한다. React 메뉴는 `useLayoutEffect`에서 힌트를 읽어 페인트 전에 닉네임을 반영한다. React가 소유한 DOM을 외부 스크립트로 수정하지 않으며 서버 HTML에는 개인 닉네임을 넣지 않는다. 뷰어는 기존 client-only 경계 안에서 같은 메뉴를 사용한다. 포커스 복귀와 뷰어 표시 변경 때도 갱신한다. 2026-11-16 계정 편집 연결 후에는 저장 성공 이벤트에서도 서버가 갱신한 login_hint를 즉시 다시 읽는다.

힌트는 표시용이며 인증·인가와 공유 SSR 캐시에는 사용하지 않는다. 사이트 전체 React SPA 전환이나 회차 상태 초기화를 위한 전체 이동 제거는 하지 않는다. 구매 내역의 마이페이지 링크와 마이페이지의 구매·설정·로그아웃 중복 진입은 제거하고 `/my/settings`로 기존 알림 준비 안내를 옮긴다. 닉네임에 `title` 툴팁을 붙이지 않고 접근성 이름은 유지한다. 로그아웃·실제 삭제처럼 주의가 필요한 동작은 빨간 글씨로 표시한다.

아래는 2026-06-21 결정 당시 근거다. 쿠키 계약과 pre-paint 목적은 유지하고, 힌트를 로그인 판정·요청 게이트로 사용했던 판단과 구현 경계는 위 결정으로 대체한다.

- **문제**: 네비 라벨은 SSG라 빌드 HTML에 로그인 상태가 없다. `getMe()` 왕복으로 채우면 콜드 로드마다 "빈 칸 → 닉네임" 깜빡임이 보인다.
- **라벨 출처 = 리프레시 수명**: `getMe` 401은 access(15분) 만료일 수 있어 로그아웃과 구분되지 않는다 → 라벨 gate에 못 쓴다. 라벨은 리프레시 토큰 수명(7일)과 함께 가는 힌트 쿠키가 출처여야 한다.
- **왜 비-HttpOnly가 안전한가**: 표시용(비민감 닉네임)이라 노출/위조돼도 인가에 영향이 없다. 서버는 이 값을 인증/인가에 전혀 쓰지 않는다(진짜 인증은 HttpOnly JWT 그대로). FE가 `document.cookie`로 동기로 읽어야 하므로 HttpOnly면 목적 자체가 불가능.
- **속성**: `Path=/`, `SameSite=Lax`, `Secure`는 env 분기, `Max-Age`=리프레시 수명. `__Host-` 프리픽스는 미사용(JS가 dev/운영 무관하게 고정 이름으로 읽게).
- **인젝션 차단**: 닉네임은 `quote(nickname, safe="")`로 URL 인코딩 후 set, FE는 `decodeURIComponent`로 복원. 쿠키/헤더 인젝션(`;`·CRLF) 방어.
- **set/clear는 인증 쿠키와 한 함수**(`set_auth_cookies`/`clear_auth_cookies`)에서 → 둘이 항상 함께 발급/제거되어 desync(한쪽 누락) 구조적 차단.
- **표시 방식 = pre-paint 인라인 스크립트(React 섬 제거)**: 쿠키+useEffect(React 섬)는 네트워크 왕복은 없애도 첫 페인트가 빈 칸이고 하이드레이션 1틱 뒤에야 닉네임이 채워져 "빈 칸→이름" 레이아웃 시프트가 남는다. 그래서 라벨을 React 섬에서 빼 순수 `<a id="nav-user">`로 두고, 바로 뒤 `<script is:inline>`(동기·파서 차단)가 **첫 페인트 전에** 쿠키를 읽어 보정한다 → 0프레임. (study no-flash-inline-script: 인라인 스크립트는 순수 HTML 대상일 때 빛난다.) **네비 SSR화는 탈락** - SSG/CDN 캐시를 포기해야 해 과함.
- **제약(stale)**: 닉네임 변경 시 다음 refresh/login 전까지 옛 닉네임 표시(표시용이라 허용. 닉네임 변경 기능 자체 미구현).
- 구현: BE는 `set_auth_cookies`(로그인/갱신/OAuth)·`clear_auth_cookies`(로그아웃/refresh 재사용)에서 발급/제거. FE는 `Navbar.astro`의 정적 `<a id="nav-user">` + pre-paint `is:inline` 스크립트가 쿠키를 읽어 보정(React 섬 `NavUser.tsx`는 제거). study `astro-auth-ui-state`, `no-flash-inline-script`.

### 이메일 비밀번호 재설정 (2026-11-26)

- 사용자 요청으로 AUTH-05를 구현한다. 로그인 화면에서 이메일을 입력하고 메일의 일회용 링크로 새 비밀번호를 설정한다. 기존 PRD의 유효시간 1시간을 유지한다.
- 이메일 인증이 완료된 활성 비밀번호 계정만 대상이며 owner도 포함한다(2026-11-27 사용자 요청). 소셜 전용·미인증·탈퇴 계정은 변경하지 않으며 발송 요청 응답은 계정 존재·자격과 무관하게 동일하다. 기존 owner 제외 결정을 대체하고 이메일 소유권으로 비밀번호만 재설정한다.
- 요청과 재설정에 각각 IP당 분당 5회 제한을 적용하고, 계정별 발송 간격은 60초다. 재발송은 이전 링크를 무효화한다. 원문 토큰은 메일 링크의 fragment와 클라이언트 메모리에만 두고 DB에는 HMAC 해시를 저장한다.
- 발급 당시 비밀번호의 HMAC 태그를 함께 저장해 일반 비밀번호 변경 뒤 과거 링크가 사용되지 못하게 한다. 재설정은 User 우선 잠금 아래 최신 자격·토큰 만료·미사용을 확인하고 비밀번호 갱신, 기존 refresh 삭제, 신뢰 기기 폐기와 토큰 소비를 한 트랜잭션으로 처리한다.
- **현재 비밀번호 재사용 거부(2026-11-27)**: 유효한 재설정 링크라도 새 값이 잠근 최신 비밀번호 해시와 일치하면 422로 거부한다. 새 bcrypt 해시와 저장 해시의 문자열 비교가 아니라 기존 검증 함수를 사용한다. 거부 시 기존 비밀번호·세션·신뢰 기기·TOTP를 유지하고 토큰도 소비하지 않아 같은 링크에서 다른 비밀번호를 입력할 수 있다. 검증 대기 중 만료된 토큰은 기존 무효 링크 응답으로 처리한다.
- **프런트 요청 상태 보완(2026-11-27 리뷰 후 수정)**: 재설정 화면은 최초 진입과 같은 페이지의 fragment 변경을 모두 처리한다. 새 토큰을 받으면 주소에서 제거하고 이전 입력·완료 상태·요청 세대를 폐기해 최신 링크로만 제출한다. 이전 요청의 늦은 성공·실패는 새 링크 화면을 바꾸지 못한다. 메일 요청은 발송 중 이메일 입력을 잠그고 주소 변경 시 기존 성공·오류 안내를 초기화하며, 응답은 제출한 주소와 요청 세대에 결합한다. 이탈·BFCache에서도 과거 응답을 되살리지 않는다.
- 재설정은 자동 로그인하지 않고 인증 쿠키도 변경하지 않는다. 2026-11-27 사용자 수정 요청으로 독자 사이트에서 시작한 재설정은 owner도 독자 완료 화면에 남는다. 화면의 로그인 버튼은 `/auth/login`으로 고정하고, 완료 응답의 `login_url`과 완료 메일의 `loginurl`도 계정 유형과 관계없이 `{APP_BASE_URL}/auth/login`을 사용한다. 관리자 URL로 분기했던 안내를 대체한다. owner의 TOTP 시크릿·확인 시각·마지막 성공 step은 유지하고 갱신 세션·신뢰 기기는 폐기한다. 변경 전 비밀번호에 결합된 관리자 pending은 무효가 되며, 이후 관리자 로그인에서는 새 비밀번호와 기존 TOTP를 요구한다. 기존 stateless access는 잔여 수명 동안 유효할 수 있다는 기존 계약을 유지한다. 성공 후 변경 알림 메일을 보낸다.
- **2026-11-27 메일 템플릿 전환**: 사용자 지정 Resend alias `password-reset`(String 변수 `reseturl`)과 `password-reset-complete`(String 변수 `loginurl`)를 사용한다. 활성 Google 전용 계정에는 실제 Google OAuth 연결을 확인한 뒤 `gmail-registered`와 `loginurl`, 미등록 주소에는 사용자 승인 alias `non-registered`와 `registerurl`로 안내한다. 공개 응답은 모두 동일하고 미인증·탈퇴·기타 소셜 계정은 복구하지 않는다. 안내 메일에도 주소 HMAC별 60초 무응답형 재발송 제한을 적용하며 기존 MemoryStorage와 같은 프로세스별 한계를 갖는다. 발신자·제목·본문은 게시된 템플릿에서 관리하고 서버는 alias·변수만 전달한다. 문의는 템플릿의 mailto를 유지하고 Reply-To는 추가하지 않는다. 기존 이메일 인증 링크 재발송의 HTML 계약은 유지한다.
- [구현과 검증](MODULES/BE/Auth/IMPLEMENTATION_PASSWORD_RESET.md). 일회용 토큰·재설정 후 로그인·세션 폐기는 [OWASP 지침](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html)을 따른다.

### 계정 편집과 비밀번호 변경 세션 계약 (2026-11-16)

- **프로필 후속 UI**: 이미지 위치·확대·자르기는 작가 썸네일과 같은 react-easy-crop 6.2.2를 사용하되 프로필에서 파일을 선택하면 별도 자르기 모달에서 편집한다. 적용 전 취소는 기존 프로필을 유지하며, 계정·프로필 편집 페이지 자체는 별도 페이지 구성을 유지한다. 선택 영역 적용은 로컬 PNG 초안만 만들고 마지막 저장에서 닉네임과 함께 전송한다. 성공 안내는 제목/내용을 바꿔 재사용하는 공통 NoticeDialog로 제공하고 바깥 클릭·X·확인·Escape로 닫는다.

- **프로필 한 번 저장 보완**: 계정 요약과 프로필 편집 페이지를 분리하며, 닉네임과 이미지 유지/교체/제거는 PUT /auth/me/profile multipart 요청 한 번과 User 단일 commit으로 함께 반영한다. 업로드 실패는 닉네임을 바꾸지 않고 commit 실패는 두 DB 필드를 함께 rollback한다. commit 응답 유실은 재조회 대상으로 남긴다. 기존 개별 API는 현재 FE 연결을 유지하는 동안 공통 서비스 래퍼로 제공한다. FE는 `/my` 계정 요약, `/my/profile` 프로필 편집, `/my/password` 비밀번호 변경으로 분리하고 프로필 미저장 이탈은 폐기한다. 2026-11-17 BFCache 보존·복원에서도 pagehide/pageshow로 초안·이미지 URL·비밀번호를 정리하고, 이탈 전 비동기 응답이 복원 후 화면을 바꾸지 않도록 요청 세대를 검증한다.

- 본인 인증 계정만 닉네임·아바타·비밀번호를 변경한다. 닉네임 변경은 표시용 login_hint만 갱신하며, 기존 로그인/refresh/OAuth의 인증 쿠키 발급 계약은 유지한다.
- 현재 비밀번호를 검증하고 새 비밀번호에 가입 정책과 HIBP를 적용한다. 소셜 전용 계정의 비밀번호 설정/연결은 별도 기능으로 둔다. 2026-11-20 사용자 요청에 따라 성공 후 현재 기기는 새 세션으로 로그인을 유지한다. 비밀번호 갱신·이전 refresh 행 삭제·신뢰 기기 폐기·현재 기기의 새 refresh 발급을 한 트랜잭션으로 처리하고 commit 뒤 인증 쿠키를 설정한다. 관리자 pending·신뢰 기기 쿠키는 제거한다. 화면 안내는 “다른 기기에서는 로그아웃됩니다.”로 표시한다. owner는 일반 계정 화면과 이 API의 변경 대상에서 제외하고 잠근 최신 User 역할로 거부한다. 잔여 reader access가 승격 후 TOTP 없는 owner refresh 발급에 쓰이는 일을 막는다.
- 비밀번호 변경 전에 발급된 refresh는 이후 재사용돼도 새 세션을 폐기하지 않도록 삭제한다. 일반 회전에서 폐기한 refresh의 재사용 탐지는 유지하되, 이미 읽은 행이 User 잠금 대기 중 비밀번호 변경으로 삭제됐다면 정상 경합401로 처리하고 쿠키를 지우지 않는다. 최초 조회에서 이미 없는 토큰은 기존 무효 토큰 처리로 해당 요청의 쿠키를 정리한다. 기존 stateless access의 잔여 수명 계약은 아래와 같이 유지한다.
- User 우선 잠금과 최신 비밀번호 재검증으로 변경과 세션 발급을 직렬화한다. owner pending은 목적·계정·비밀번호 해시의 HMAC 태그로 결합해 변경 전 인증을 재사용하지 못하게 한다. 원문 해시는 JWT/응답/로그에 넣지 않는다.
- 기존 access는 기본 15분과 leeway 10초까지 유효할 수 있다. 즉시 모든 access를 폐기한다고 주장하지 않으며, 신규 DB auth_version/denylist를 도입하지 않는다.
- 아바타는 제한 형식·크기와 no-draft 경로에서 변환해 본인 전용 공개 namespace에 저장한다. COMMIT 결과가 불확실하면 현재 참조할 수 있는 객체를 보존한다. 기존 owner 이미지 변환의 알려진 Pillow 취약점이 해결됐다는 뜻은 아니다.
- `/my` 계정 요약에는 프로필·이메일·비밀번호 진입만 둔다. 별도 프로필·비밀번호 페이지는 no-store 인증 SSR의 초기 계정을 각각 React 편집 화면에 전달한다. 프로필은 통합 PUT 저장 한 번으로 확정하고 비밀번호 성공 후 입력을 지우고 현재 로그인과 편집을 유지한다. 기존 API refresh와 서버 최종 검증을 유지한다. [FE 구현·검증](MODULES/FE/Account/IMPLEMENTATION_ACCOUNT_SETTINGS.md).
- UserRead.has_password는 본인 계정용 파생 bool이며 공개 댓글 프로필 DTO로 재사용하지 않는다. [구현·검증](MODULES/BE/Auth/IMPLEMENTATION_ACCOUNT_SETTINGS.md).

### 관리자 권한 분리: 3-역할 RBAC (reader/owner/moderator) - M1.5 owner 단독 빌드 (2026-07-01 확정)

**결정: `users.role`(VARCHAR(16), default `reader`)로 권한을 나눈다. 값은 `reader`(일반)·`owner`(작가)·`moderator`(커뮤니티 운영) 셋. authz 진실 소스는 JWT claim이 아니라 DB `user.role`. 모델은 3-역할로 열어두되, M1.5에서 실제 빌드·프로비저닝하는 역할은 `owner` 하나뿐이다(moderator는 M4 커뮤니티에서 도입). 빈 껍데기 계정은 만들지 않는다.**

배경: 사이트를 운영(돈 받고 작품 판매)하는 작가와 게시글·문의를 관리하는 운영자가 다른 사람일 수 있다. 권한을 처음부터 역할로 설계하되 각 역할은 그 역할의 in-product 엔드포인트가 생길 때 프로비저닝한다.

**역할별 권한·도입 시점**

| 역할 | 권한 | 도입 | product 계정 |
|------|------|------|------|
| `reader` | 일반 열람·구매(기본값) | 지금(전 유저) | 모든 유저 |
| `owner` | 콘텐츠·매출·정산·환불 + 모더레이션 | **M1.5**(콘텐츠+2FA) | 부트스트랩 스크립트 |
| `moderator` | 게시글 삭제·문의 답변만(매출·콘텐츠 차단) | **M4**(커뮤니티) | owner가 런타임 부여 |

- **모델 = `role` VARCHAR(16)** (네이티브 PG enum 아님, `is_admin` boolean 폐기). VARCHAR이라 **후속 역할 추가(moderator M4 등)는 Python enum 값 + 가드만 추가, DB 마이그레이션 0**. M1.5 B1 마이그레이션은 기존 `is_admin=true`→`owner` 매핑 후 컬럼 제거(기존 `users` ALTER, 새 테이블 아님).
- **authz = DB `user.role` (JWT claim 아님)**: `get_current_user`가 이미 매 요청 `User` row를 DB 로드하므로(`lib/auth.py`) `user.role` 읽기는 추가 쿼리 0이고 항상 최신(강등/권한 회수 즉시 반영, 토큰 만료 대기 없음). JWT는 `sub`만 담는 최소 설계 유지(`create_access_token` "PII payload 포함 금지"와 일관). FE 가드용으로 `/auth/me`가 `role`을 노출(인가가 아니라 표시·라우팅용 - `login_hint` 철학과 동형).
- **가드 = `require_role(*roles)` 팩토리**. M1.5는 `require_owner`만 사용(콘텐츠·매출·정산·환불). 모더레이션 엔드포인트는 M4에서 `require_role(OWNER, MODERATOR)`(owner ⊇ moderator). 일반 열람·구매는 role이 아니라 "인증됨"으로 게이팅하므로 moderator도 정상 유저로 동작.
- **moderator는 owner가 런타임 부여**(owner 전용 엔드포인트, 예: `PATCH /admin/users/{id}/role`). 부트스트랩 스크립트로 박는 owner와 달리 관리자가 부여하는 첫 역할 = 진짜 RBAC. M4 소관.
- **개발자는 product 역할이 아니다 (developer 역할 미도입)**: 개발자 ≠ 운영자(작가)는 실재하는 분리지만, 개발자 일(에러·로그·헬스)은 전부 외부 도구(Sentry·UptimeRobot·VPS 콘솔, 모니터링 결정) + 인프라 계층이라 product 계정·엔드포인트가 없다. product 안에 자체 관측 대시보드를 두는 건 전문 도구 재발명이라 미채택 → `developer`를 역할로 만들지 않는다. 정말 in-product 개발자 엔드포인트가 필요해지면 그때 값을 추가(VARCHAR라 DB 변경 없음).
- **2FA**: owner는 TOTP 필수(M1.5). moderator 2FA 여부는 M4 결정(권한이 좁아 blast radius 작음). 부트스트랩 `scripts/promote_admin.py`로 owner 승격(공개 관리자 가입 경로 없음).
- **⚠️ "개발자 매출 차단"의 실체 = 인프라 계층, product 역할 아님 (정직성)**: 운영 인프라(VPS·DB 자격증명)를 **개발자가 통제하는 현 구조**에서 라우트 가드는 *앱 경로*만 막는다 - DB 직접 `SELECT`는 못 막는다. 그래서 "개발자가 매출을 못 본다"는 product 역할이 아니라 **자격증명/도구 소유권**으로 친다(owner가 결제도구·DB 로그인을 쥐고 개발자는 발급받지 않음). **진짜 정보 장벽**(개발자조차 매출 불가)은 작가가 DB 자격증명을 쥐고 개발자가 prod DB 접근이 없을 때 성립 → **M7 배포 인프라 결정으로 보류**.
- **다중 계정 / 단수 정산**: `role`은 N명이 같은 역할을 가질 수 있다(owner 여러 명 가능, singleton 제약 없음). 단 **정산/지급 대상은 owner 계정 수에서 파생되지 않는다** - 돈 받는 주체는 단수 "작가" 정체성(1인 작가 결정)에 묶고, owner 역할은 관리 권한으로만(M5 정산 시 적용).
- 적용 범위: 역할 모델·`require_owner`는 M1.5 그룹 B, moderator·부여 UI는 M4, 매출 엔드포인트 가드는 M5. 상세 `docs/milestones/M1.5_foundation.md` 그룹 B + 결정 4.

### 세션 유지: 401 자동 refresh + 관리자 자동 로그인 (2026-07-15 확정, #67·#69)

**결정: 공용 fetch 래퍼(`packages/shared`)가 401 시 `POST /auth/refresh`를 1회 자동 호출 후 원요청을 재시도한다. 이로써 독자·관리자 모두 refresh 수명(사용 시 +7일 슬라이딩, 절대 cap 30일) 동안 세션이 유지된다. 관리자도 독자와 동일 적용(별도 제한 없음).**

- **관리자 자동 로그인 허용 근거** (2026-07-14 판단): 지갑/포인트가 없어 정산은 작가 계좌 직행 - 관리자 세션 탈취의 실익은 "절도"가 아니라 "파괴·유출"이고, 그 방어는 세션 수명이 아니라 2FA·신뢰 기기·revoke가 담당한다. 신뢰 기기(30일, TOTP만 생략)와 겹쳐도 절대 cap 30일 + 로그인 시 비밀번호 필수는 유지된다. #69의 "관리자는 결정 전 구현 금지" 항목 해소.
- **owner의 `/auth/refresh` 사용은 의도다**: B3 봉쇄 불변식("owner의 유효 세션 = 전부 TOTP 통과")은 세션 **발급**에 대한 것. owner의 refresh 토큰은 TOTP 경로에서만 발급되므로 refresh 성공 = TOTP 통과 세션의 **연장**이고 불변식이 유지된다. `rotate_refresh`에 role 체크가 없는 것을 버그로 오인해 막지 말 것 - 막으면 관리자만 15분마다 재로그인하는 #67 원상태로 돌아간다.
- **멀티탭은 Web Locks로 직렬화**: 탭마다 JS 컨텍스트가 별개라 in-flight 공유가 탭 안에서만 유효한데, 두 탭이 같은 refresh 토큰을 동시 제출하면 회전 재사용 탐지가 탈취로 오분류해 전 세션 revoke될 수 있다 → `navigator.locks`로 오리진 내 직렬화(미지원 환경 폴백). 상세: `docs/MODULES/COMMON/Shared/IMPLEMENTATION_API_AUTO_REFRESH.md`.
- **2026-11-10 정상 회전 경쟁 보강**: SELECT 당시 유효했던 refresh의 회전 선점 실패는 무효·만료 및 이미 폐기된 토큰의 재사용과 구분한다. 서비스의 별도 예외를 라우터가 기존 401·동일 detail·no-store로 반환하되 Set-Cookie는 보내지 않는다. 성공한 요청 뒤에 실패 응답이 도착해도 새 access·refresh·login_hint를 지우지 않는다. 실제 무효·만료·재사용 401의 쿠키 정리와 재사용의 전체 revoke는 유지한다.
- **재시도 제외**: `/auth/refresh`·`/auth/login`·`/admin/login`·`/admin/2fa`의 401은 만료가 아니라 자격 거부/pending 만료 의미 → 자동 재시도 금지(틀린 비밀번호·TOTP 재전송 방지). **새 로그인 경로 추가 시 제외 목록에도 추가할 것.**
- **2026-11-19 계정 SSR 복구**: 계정 페이지는 서버 전용 조회로 access만 검증한다. `Path=/auth/refresh` 쿠키는 페이지 요청에 없으므로 SSR에서 갱신을 시도하거나 401만 보고 로그인으로 리다이렉트하지 않는다. 401이면 개인정보 없는 복구 셸을 렌더하고 브라우저의 기존 wrapper로 갱신한 뒤 계정 내용을 표시한다. 최종 401은 로그인 안내, 갱신 장애는 재시도로 구분한다. 메뉴의 닉네임 힌트는 최초 표시만 보조하며 진입·탭 포커스·BFCache 복원 때 본인 조회로 대조한다. 개인 응답의 no-store와 공유 HTML의 개인정보 미포함 원칙을 유지한다.
- **2026-11-19 갱신과 세션 변경 순서**: 공용 wrapper는 진행 중인 refresh가 끝난 뒤 기존 Web Lock에서 독자 로그인·로그아웃·비밀번호 변경을 순서대로 보낸다. 변경 이전 요청의 늦은 401은 추가 refresh나 재시도를 시작하지 못한다. 비밀번호 변경 자체의 access 만료는 같은 락 안에서 한 번 갱신하고 재시도한다. 메뉴 밖의 계정 복구·본문 조회에도 같은 규칙을 적용해 늦은 갱신 쿠키가 로그인 성공·로그아웃·비밀번호 변경 결과를 되돌리지 않게 한다.
- **미채택: "로그인 유지" 체크박스** (2026-07-15): ① 체크(수명 연장) 쪽 가치는 회전+cap으로 이미 대부분 존재(활성 사용자는 최대 30일) ② 미체크(세션 쿠키, 공용 PC 보호) 쪽은 브라우저 "세션 복원" 기능이 세션 쿠키를 살려내 약속이 안 지켜짐 - 확실한 수단은 로그아웃 ③ 구현은 회전 시 선택 승계가 필요해 `refresh_tokens` 컬럼 추가(마이그레이션)급. 독자 수요 신호가 생기면 재검토.

---

## 결제 구조 결정

### PG = PortOne V2 + M3 즉시 착수 (2026-07-03, 2026-08-30 갱신)

**결정 1: PG는 처음부터 포트원. "개발은 토스 샌드박스, 출시 시 포트원 교체"(구 PRD Q4)는 폐기.**
- 포트원은 사업자 등록 없이 가입 즉시 **테스트 채널**로 연동 개발 가능(실결제 전환 시에만 사업자 정보 + 가맹점 심사 필요) → 토스 경유의 존재 이유(사업자 없이 개발 시작)가 소멸하고, PG 교체 재작업 리스크도 제거.
- M3는 카드뿐 아니라 카카오페이 `TC0ONETIME`과 토스페이 `tosstest` 직연동 테스트 channel도 개발자 Store에 만들고 공개 HTTPS에서 브라우저 스모크한다. 이 범용 테스트 MID는 계약 전 개발용이며, 계약·심사를 거친 작가 실 MID 검증만 M7 출시 gate다.
- **2026-08-26 확정**: V2 `paymentId`만 사용한다. 프론트는 `@portone/browser-sdk/v2`, 백엔드 네트워크 I/O는 `httpx.AsyncClient` 기반 V2 REST adapter, server SDK는 raw webhook 서명 검증에만 사용한다.
- **2026-08-27 계정 경계 확정**: M3는 개발자 본인 소유의 임시 PortOne 고객사·테스트 Store에서 진행한다. 개발자 계정에는 작가의 사업자·대표자·정산 정보를 넣거나 실채널을 신청하지 않는다. M7에서 작가가 새 Owner 계정과 실판매 Store를 만들고 개발자를 Dev로 초대하며, 애플리케이션은 Store·channel·secret 설정만 교체한다. 개발자 고객사를 작가 고객사로 전환하거나 외부 테스트 거래를 이관하지 않는다.
- `test|live`는 계정 소유자가 아니라 서버 환경과 검증된 channel이 결정하는 immutable provenance다. staging·production은 DB와 secret set을 분리하되 같은 schema를 사용하고, 출시 후에도 회귀 테스트와 오배포 차단을 위해 환경 컬럼·제약을 제거하지 않는다. 개발자 테스트 계정 삭제는 작가 계정의 테스트·실결제 전환과 기존 webhook·결제 상태 재확인 중단 뒤에만 한다.
- 계정·전환 근거: [PortOne 전자결제 신청 전 개발 테스트](https://developers.portone.io/opi/ko/console/guide/reg?v=v2), [Owner·Dev 권한과 Owner 탈퇴 영향](https://developers.portone.io/opi/ko/console/guide/account), [카카오페이 테스트 channel](https://help.portone.io/content/kakaopay), [토스페이 테스트 channel](https://help.portone.io/content/tosspay).

**결정 2: M3를 M2 다음에 즉시 진행한다.**
- 사용자의 2026-08-26 최신 지시로 2026-07-03의 "M5·M6 뒤, M7 직전" 실행 순서 결정을 대체한다.
- 사업자 등록 지연 목적은 테스트 채널 개발과 분리한다. M3는 사업자 없이 테스트 채널로 진행하고 실키 심사·카카오 비즈앱·통신판매업 신고·Q1/Q7 법무 검토는 M7 출시 gate로 유지한다.
- 후원은 M3, 비결제 커뮤니티는 M4, 비결제 운영 도구·알림은 M5·M6이라는 범위 분리는 유지한다. 마일스톤 번호도 식별자로 유지한다.

**결정 3: 자금·동기화·열람 권한의 진실을 분리하고 모든 외부 승인을 종결한다.**
- **2026-11-07 통화 범위 확정**: 현재 결제는 KRW만 지원한다. intent의 통화는 서버가 고정하고 클라이언트의 USD 등 통화 선택 입력은 허용하지 않는다. 같은 payment ID·Store의 외부 `PAID`가 KRW 외 통화 또는 통화 누락으로 조회되면 구매·자동 취소를 만들지 않고 `review_required/unsupported_payment_currency`로 격리해 운영 확인과 자금 종결 대상으로 남긴다. 통화가 다른 총액을 KRW의 `provider_total_amount`에 기록하지 않는다. USD 등 다중 통화는 후속 별도 작업이며, 금액 단위·서버 가격·PG capability·구매 provenance·취소·매출의 통화별 분리와 스모크를 설계한 뒤 지원 범위를 연다. KRW의 주문 금액 불일치는 기존 전액 보상 계약을 유지한다.
- PortOne은 실제 자금 상태, `payment_orders`는 서버 주문과 마지막 검증 결과, `purchases`는 열람 권한의 기준이다.
- browser complete·서명 webhook·결제 상태 재확인·owner 재조회는 같은 `sync_payment()`를 호출한다. 외부 `PAID`는 구매/후원 결과 또는 전액 보상 취소 중 하나로 반드시 수렴한다.
- **2026-11-07 E2 리뷰 보강**: 요청 결제수단·간편결제 provider를 주문 snapshot에 저장하고 이후 channel 설정 교체와 무관하게 검증한다. legacy NULL은 추측 backfill하지 않고 신규 재사용을 막으며, 외부 PAID는 자동 환불 대신 운영 확인으로 격리한다. 결제 이상은 commit 이후 비민감 주문 ID·사유·이전/다음 상태 ERROR 로그로 Sentry에 전달한다. 같은 격리 사유의 재조회는 중복 알림을 억제한다.
- **2026-11-07 E2 내부 경계**: 공통 sync는 session factory로 조회 전 연결을 닫고 응답 뒤 Work→Episode→Order→Purchase 잠금과 주문 version 검사로 구매·감사 로그를 원자 반영한다. 시스템 보상은 E1 취소 준비를 같은 transaction에 합성하고 commit 뒤 발송한다. catalog 변경은 같은 Work 부모 잠금을 공유하며 보호 대상 구매가 남은 soft delete는 409다. complete/webhook 연결은 E3, scheduler·owner API는 E4, 후원 결과와 사용자 환불 복원은 각각 P1·G에 남긴다.
- **2026-11-07 E3 경계**: complete는 주문 소유자·현재 환경을 확인한 뒤 인증 session까지 닫고 공통 sync를 호출한다. webhook은 raw 서명 검증·allowlist receipt commit 뒤 204를 반환한다. receipt worker는 SKIP LOCKED 선점·attempts 세대·30초~1시간 backoff를 사용하고 주문/구매/감사 로그/receipt 완료를 같은 transaction에 반영한다. 성공 조회로 보상 준비를 commit한 뒤의 중단 복구는 주문 next_reconcile_at에 남으며 E4 결제 상태 재확인·통제된 token 복구를 따른다. [E3 구현 문서](MODULES/BE/Payment/IMPLEMENTATION_PAYMENT_ENTRYPOINTS.md)를 참조한다.
- **2026-11-07 E4 경계**: 결제 상태 재확인은 미종결 상태와 최근 192시간 paid를 선택하며 expired에는 독립 batch·시간 예산을 준다. SKIP LOCKED 선점·재시작 lease·attempt 세대와 최대 1시간 backoff로 추적하고 시간·횟수만으로 expired를 버리지 않는다. owner sync의 경로 ID는 로컬 주문 UUID이며 현재 환경으로 과거 test·Store 주문을 숨기지 않는다. owner·2FA·no-store를 적용하고 인증 연결을 반환한 뒤 공통 sync를 호출한다. 유실 발송 token은 TTL로 회수하지 않으며 동일 payment ID·Store·KRW·전체 금액의 최신 CANCELLED 또는 시스템 보상의 현재 취소 ID 단일 매칭·전액 SUCCEEDED가 확인될 때 재발송 없이 종결·해제하고 감사 로그를 남긴다. 단순 PAID·FAILED·불명확한 결과는 token과 격리를 유지한다. [E4 구현 문서](MODULES/BE/Payment/IMPLEMENTATION_PAYMENT_RECONCILIATION.md)를 참조한다.
- `ready`는 같은 사용자·회차·환경에서 30분만 재사용하고 만료 전 PortOne을 다시 조회한다. 같은 환경에서 같은 회차의 서로 다른 두 주문이 모두 승인되면 활성 구매 하나만 남기고 loser 승인을 전액 취소한다.
- 외부 조회 응답 뒤 로컬 상태를 transaction 안에서 다시 읽고 허용 from-status CAS만 수행한다. `paid|cancel_pending|cancelled`는 늦은 `READY|PAID` 응답으로 회귀하지 않으며 expired의 늦은 `PAID`만 정상 검증 또는 보상으로 전진한다.
- PortOne webhook은 30초 안에 응답해야 하지만 REST 조회는 read 60초 이상이 권고되므로, 서명 검증된 이벤트를 `payment_webhook_receipts`에 먼저 durable commit하고 2xx를 보낸다. scheduler가 같은 sync를 실행해 상태 전이와 receipt 완료를 함께 commit한다.
- 취소는 16~256자 ASCII 멱등 키와 exact request snapshot을 DB에 저장한다. 같은 미확정 시도는 동일 key·body로만 재생하고, 확정 실패 뒤 사용자 환불의 새 논리 시도는 번호에서 파생한 새 key와 발급 시각을 CAS로 기록한다. timeout·outstanding 409는 비terminal이며 매 재시도 전 외부 상태를 조회한다. PortOne의 3시간 멱등 보장 창 뒤에는 동일 key POST도 자동 재발송하지 않고 GET으로 결제 상태 재확인·격리한다.
- 취소 사유는 `system_verification|system_unavailable|system_duplicate|customer_refund` 내부 code만 허용하고 사용자 입력을 PortOne 취소 요청이나 DB snapshot에 넣지 않는다. 사유·멱등 키·snapshot과 key 발급 시각은 모두 NULL이거나 모두 존재하고 `cancel_pending`에서는 필수다. snapshot은 주문의 Store·사유·전액 금액·사유별 requester로 재구성한 정확한 5-key JSONB만 허용한다.
- `expired`는 checkout 재사용 종료일 뿐 자금 종결이 아니다. 결제 상태 재확인은 `preparing|ready|expired|cancel_pending|review_required`와 최근 192시간의 `paid`를 대상으로 하며, `expired`도 `next_reconcile_at`을 유지한다. age나 retry 횟수만으로 제외하지 않고 `NOT_FOUND|READY|FAILED`도 bounded batch에서 최대 1시간 backoff로 재예약한다. browser·webhook 없는 expired 늦은 `PAID`의 scheduler 선택부터 검증하며 외부 승인 종료 보장은 아직 미검증이다.
- **2026-09-19 환불·결제 상태 재확인 보강**: E에서 GET payment의 optional `cancellations`를 typed allowlist로 확장해 `id`·`status`·존재하는 `totalAmount`를 읽고 현재 취소 ID와 매칭한다. 누락·빈 목록·불일치·UNKNOWN은 실패 확정이 아니다. POST 동일 키의 보장 기간 3시간 내 재생 응답도 최신 조회를 대체하지 못한다.
- **2026-09-22 취소 발송 보강**: E에서 주문별 발송 token·시각을 추가한다. 짧은 transaction에서 현재 상태·key와 사용자 환불이면 시도 번호까지 확인해 token NULL→UUID CAS를 이긴 worker만 POST한다. HTTP 호출이 응답·예외·로컬 timeout으로 끝난 뒤 같은 token·key·해당 시도로만 결과 반영과 token 해제를 commit하며, timeout은 외부 실패 확정으로 보지 않는다. 최종 실패 응답은 증거 기록·token 해제 뒤 별도 CAS에서만 권한을 복원한다. 발송권이 남아 있으면 다른 worker의 실패 복원·새 시도·POST가 불가하다. task 취소·프로세스 중단·응답 반영 commit 실패 뒤에도 TTL만으로 token을 빼앗지 않고, 통제된 복구 전에는 권한 잠금을 유지한다. PortOne I/O 동안 DB transaction은 열지 않는다.
- **2026-11-06 E1 발송 소유권 구현 계약**: 발송 선점은 `cancel_pending`에서만 허용하지만 DB token 제약은 취소 묶음과 token·시각의 동시 존재만 강제한다. 자금 상태가 종결·격리돼도 미확정 발송 token을 보존할 수 있어야 하므로 token 존재를 특정 status에 결속하지 않는다. POST 응답은 취소 ID를 기록하고 발송권을 해제하는 증거이며, 재생된 `SUCCEEDED`만으로 자금 종결을 확정하지 않고 최신 GET에서 확인한다. 기존 취소 묶음의 key 발급 시각은 migration에서 `created_at`으로 보수적으로 채우고 재생 창을 연장하지 않는다.
- **2026-09-11 금액 불일치 보상 제약 수정**: 서버 주문·구매 provenance인 `expected_amount`와 인증된 PortOne 조회의 `amount.total`을 담는 nullable 양수 `provider_total_amount`를 분리한다. 취소 묶음은 provider 총액이 필수이며 snapshot의 `amount`·`currentCancellableAmount`와 `cancelled_amount` 상한은 이 총액을 기준으로 한다. 예상 500원·승인 700원도 주문 금액을 바꾸지 않고 700원 전액 취소를 기록한다. 클라이언트 금액이나 `amount.paid`로 대체하지 않고, 재시도는 최초 snapshot을 그대로 사용한다. 양수 총액을 확인할 수 없으면 취소 금액을 추측하지 않고 격리한다.
- 주문과 구매 권한은 각각 `environment=test|live`를 immutable snapshot으로 보존한다. 활성 구매와 열린 주문의 UNIQUE는 환경을 포함하고, 전문은 purchase·order 환경이 현재 배포 환경과 모두 일치할 때만 연다. 따라서 test 구매는 live 권한이나 재구매를 막지 않는다.
- Purchase는 주문 ID만 참조하지 않고 사용자·`episode_purchase` kind·회차·환경·금액·결제 시각까지 composite FK로 결속한다. donation이나 다른 사용자·회차·환경·금액·결제 시각의 주문으로 권한을 만들 수 없고, 구매 뒤 이 provenance도 바꿀 수 없다. 취소 과정에서 바뀌는 주문 status는 FK에서 제외하며 Purchase 생성 시 `paid` 확인은 공통 sync transaction이 강제한다.
- 일반 거절·사용자 취소는 사용자 안내와 감사 로그만 남긴다. 금액 불일치·장기 미수렴·상태 불변식 위반만 Sentry 대상이다.
- 세부 상태 머신, schema, API, 환불 race와 단계별 완료조건은 `docs/milestones/M3_foundation.md`가 정본이다.

**결정 4: 결제 전 즉시 제공에 동의받고, 실제 첫 전문 발급을 환불 가능성의 경계로 삼는다.**
- 결제 확인 UI는 회차·서버 기준 금액과 함께 "결제 완료 후 전체 내용이 즉시 제공됨", "전체 내용 제공이 시작되면 단순 변심 청약철회가 제한됨", "표시·광고와 다르거나 계약 내용대로 제공되지 않은 경우는 제외됨"을 결제 전에 알린다. 사용자는 비선택 상태의 동의 항목을 직접 선택하고 `결제하고 바로 보기`를 누른다. 결제 후 별도 `전문 이어보기` 단계는 두지 않는다.
- 구매 intent에는 서버가 선택한 고지 버전과 즉시 제공 동의 시각을 snapshot한다. **2026-09-19 재사용 계약 보강**: 클라이언트 확인 금액은 현재 서버 가격 및 실제 선택 주문의 `expected_amount`와 모두 대조하며 금액의 원천으로 믿지 않는다. 재사용은 금액·channel·현재 고지 버전이 호환될 때만 허용하고 UNIQUE loser도 같은 검사를 한다. 불일치 시 외부 비승인 조회와 CAS로 기존 주문을 expired/즉시 결제 상태 재확인하고 `409 checkout_changed`와 표시 정보만 반환한다. UI 재확인·동의 전에는 결제창을 열지 않으며 조회 실패·이미 승인·상태 경합에서는 강제 만료하지 않는다.
- 결제 redirect 복귀 뒤 검증된 구매가 active면 뷰어가 full content를 자동 요청한다. 결제 성공이나 purchase 생성만으로 `first_viewed_at`을 기록하지 않고, full 응답을 실제로 발급하는 CAS가 성공한 때에만 기록한다. 따라서 결제 뒤 복귀·콘텐츠 요청이 실패한 구매는 미발급 상태를 유지한다.
- 첫 전문 자동 발급과 owner 환불 승인은 같은 `purchases` 행의 조건부 UPDATE로 한쪽만 성공시킨다. 테스트 환불 창은 `paid_at + 168시간` 미만이며 실결제 기간·동의·문구는 M7 법무 gate에서 확정한다. 포스타입의 구매 후 이어보기와 네이버웹툰의 `결제 후 작품 바로 보기`는 후속 버튼이 필수가 아님을 보여주는 UX 참고 사례일 뿐, 각 플랫폼의 환불 정책을 그대로 복사하지 않는다.
- **2026-09-22 환불 보강**: processing 미확정 재생은 168시간 경과만으로 포기하지 않고 시도 번호·key·body와 권한 잠금을 유지한다. action_required 재시작만 이전 취소의 최종 실패·payment PAID·발송 token 해제와 168시간 미만·미발급·active를 재확인해 request·purchase·order CAS, `cancel_attempt_no` 증가와 새 key·발급 시각을 같은 transaction에 commit한다. body는 유지한다. 발송 token은 POST 자체를 선점하고 token·시도 번호·key는 응답 적용을 제한한다. 자격 상실(first_viewed_at 기록 또는 168시간 경과) 확정은 rejected와 사유·notification pending을 commit한 뒤 409를 반환하며 취소 호출은 하지 않는다. reject는 취소 시도 전 pending, 또는 이전 취소 최종 실패·paid/active·자격 상실이 모두 확정된 action_required에만 허용한다. 자격이 남으면 같은 요청을 retry한다.
- `episodes.sales_paused_at`은 신규 판매만 막고 기존 구매 열람은 유지한다. 일반 비공개도 카탈로그·신규 intent만 닫고 기존 구매의 direct viewer full은 유지한다. route를 없애는 soft delete는 미종결 구매가 있으면 409로 거부하고, 긴급 법적 차단은 환불·고객 고지 SOP와 함께 M7에서 확정한다.
- **2026-11-13 후속 정책 변경 합의, 구현 보류**: 구매자가 있어도 작가의 삭제를 허용하되 구매자용 원고·이미지는 보존하고, 구매자에게 삭제 안내와 소장본 열람 경로를 제공하는 방향으로 바꾼다. 목록 숨기기는 결제 기록·열람 권한과 분리한다. 사용자가 현재 FE 브랜치에서는 구매 카드와 열람 오류만 마무리하도록 범위를 한정했으므로, 해당 보존·권한·자금 경합·이미지 정리 검증이 끝날 때까지 위 기존 409와 삭제 콘텐츠 차단 구현을 유지한다. [후속 할 일](milestones/M3_foundation.md#구매-내역계정-후속-합의-2026-11-13-구현-보류)을 따른다.
- 구매 sync와 판매 중지·비공개·soft delete는 Work→Episode→Order→Purchase의 공통 lock 순서로 단일 승자를 정한다. 구매 commit이 먼저면 판매 중지·일반 비공개 뒤에도 full이고 soft delete는 409다. 판매 중지·비공개·삭제 commit이 먼저면 열린 주문을 만료시키고 늦은 외부 `PAID`는 purchase 없이 전액 보상한다. 결제 성공인데 비공개 때문에 열람만 실패하는 상태는 금지한다.

**결정 5: optional content 전에 refresh 수명의 세션 힌트로 access를 복구한다.**
- access는 15분이라 401만으로 로그아웃을 판정하지 않는다. 표시 원천은 refresh 수명과 함께 발급·갱신되는 비-HttpOnly `login_hint`이고, 이 값은 권한 근거가 아니다.
- Viewer·WorkExperience 같은 React island는 `login_hint`를 `useState` initializer나 SSR에서 읽지 않고 hydration 뒤 `useEffect`에서 읽어 hydration mismatch를 막는다. 네비 라벨의 기존 pre-paint inline script 결정은 그대로 유지한다.
- 뷰어는 힌트가 있으면 공용 API wrapper로 보호된 `/auth/me`를 먼저 호출한다. access 만료 401은 refresh 1회와 원요청 재시도로 복구한다. refresh까지 최종 실패한 401 응답만 `clear_auth_cookies`로 access·refresh·hint를 함께 만료시키고 content를 익명 preview로 요청한다. optional content가 만료 access를 익명 처리해도 유효 사용자로 검증되지 않은 요청에는 full을 주지 않는다.
- **2026-11-09 복구 오류 분류 보강**: 공용 wrapper는 refresh의 최종 401만 원요청 401로 반환한다. refresh 5xx·네트워크 오류 등은 그대로 전파해 세션 복구 장애를 익명 상태로 오분류하지 않는다. 뷰어는 오류 안내와 명시적 재시도를 제공하고 복구가 끝나기 전에 optional bootstrap·content를 요청하지 않는다.
- 공개 catalog가 숨긴 구매 회차도 열려야 하므로, 공개 SSR 조회가 404인 viewer route는 메타 없는 client shell을 렌더한다. hydration 뒤 no-store viewer-bootstrap이 공개 회차 또는 활성 구매자에게만 episode ID를 주고 비구매 비공개는 404로 존재를 숨긴다. 구매 내역 direct link는 이 경로를 사용한다.

공식 참고: [PortOne V2 REST API timeout·멱등 키](https://developers.portone.io/api/rest-v2), [PortOne V2 webhook timeout·재전송](https://developers.portone.io/opi/ko/integration/webhook/readme-v2?v=v2), [포스타입 포스트 구매](https://help.postype.com/hc/ko/articles/360021416653-%ED%8F%AC%EC%8A%A4%ED%8A%B8-%EA%B5%AC%EB%A7%A4-%ED%9B%84%EC%9B%90%ED%95%98%EA%B8%B0), [네이버웹툰 구매 작품 사용과 환불](https://help.naver.com/service/5635/contents/6510?lang=ko&osType=MOBILE), [전자상거래법 제17조](https://www.law.go.kr/LSW/lsInfoP.do?ancNo=21312&ancYd=20260120&efYd=20260721&lsiSeq=282793).

### 기본 구조

- 에피소드별 개별 구매 (500원 예정)
- 전편 구매·묶음 할인은 현재 범위 제외
- 충전식 코인 방식 채택 안 함 (개인 사이트 신뢰도 문제)
- 소액 결제 마찰 줄이기 위해 카카오페이/토스페이 우선 노출

### 결제 내역 보관 기간: 5년

**이유**
- 전자상거래법상 대금 결제 및 재화 공급 기록은 5년 보관 의무
- 회원 탈퇴 시에도 `payment_orders`, `purchases`, `payment_logs`, `refund_requests`, `donations`의 결제·계약 데이터는 유지
- 탈퇴 유저는 `users.deleted_at` 기록 + `nickname` 익명화로 처리, 결제 레코드는 user_id FK 유지

### M3 코드 품질 정리 시점 (2026-11-10)

**결정: 확인된 오류와 구매 상태 계약은 남은 구매 내역·환불 구현 전에 정리하고, 큰 파일의 책임 분리는 관련 기능을 수정할 때 점진적으로 진행한다.**

- 선행 작업은 구매한 비공개 회차의 진행도 저장, 작품·회차 가격의 DB 정수 상한 검증, 공개 `is_purchased` placeholder 제거, 재구매·삭제 보호 상태 집합 공통화다. 공개 필드 제거는 완독 구현과 분리해 앞당긴다.
- 외부 자금 상태는 PortOne, 서버 주문 상태는 `PaymentOrder`, 열람 권한은 `Purchase`와 중앙 access 정책이 소유한다. 화면은 서버의 개인화 응답을 사용하고 별도 구매 판단을 만들지 않는다. 열람 가능 상태와 재구매·삭제를 막는 상태 집합은 의미가 달라 별도 정책으로 유지한다.
- `Viewer`, `EpisodeEditor`, `episode_service`는 요청·복원·업로드·검증 등 실제 책임을 기준으로 분리한다. 줄 수만으로 파일을 쪼개거나 M3 전체 리팩토링을 선행조건으로 삼지 않는다. 동작 변경과 구조 분리는 별도 커밋으로 검증하고, DB 트랜잭션·잠금·CAS 경계를 보존한다.
- M3 종료 전에는 신규 작품 기본 가격의 문서·코드 불일치(기존 0원 결정과 여러 곳의 500원 기본값)와 운영 API 주소의 localhost 폴백을 정리한다. 기존 작품의 저장 가격은 일괄 변경하지 않으며, 새 설정 API 도입을 이번 결정의 전제로 두지 않는다.
- 상세 작업·완료조건은 [M3 코드 품질 후속 작업](milestones/M3_foundation.md#m3-quality-followups)에서 관리한다. 2026-11-10 기록은 계획 확정이며, 2026-11-11 Q1·Q4와 Q2·Q3의 BE 범위를 구현했다. Admin 가격 입력 검증과 FE 수기 타입·fixture 정리는 BE 머지 후 진행하며, 전체 완료 상태는 해당 체크리스트를 따른다.

### M3 G 구매 매출·환불 결과 메일 (2026-12-05)

- 기본 구매 매출은 검증된 구매 확정으로 생성된 Purchase의 승인·환불 사실을 각 발생 기간에 집계한다. 구매 없는 시스템 보상 취소는 운영 재확인 목록에서 추적하며 구매 매출에 합산하지 않는다. PG 전체 자금 이동·정산·수수료·세금은 별도 범위다.
- 환불 결과 메일은 해당 요청에 상태와 발송 snapshot을 보존한다. 같은 세대는 Resend의 24시간 보장 안에서 같은 키·본문으로 재시도하며, 자동 재시도 종료 후 owner의 명시적 재발송만 새 세대를 만든다. 결제 발송 token과 이메일 claim의 복구 규칙을 혼용하지 않는다.
- [구현·검증과 외부 확인 범위](MODULES/BE/Payment/IMPLEMENTATION_REFUNDS_REVENUE.md)를 따른다. 실결제 환불 정책·법무 승인은 기존 M7 gate를 유지한다.

---

## 커뮤니티 결정

### 댓글 작성 조건: 없음

> 2026-07-03 재확인: PRD Q13("가입 7일 제한 유지")과 충돌 발견 → 사용자 확인으로 **이 결정(조건 없음)을 유지**, PRD Q13은 폐기 처리.

**이유**
- 1인 운영 + 초기 사용자 규모 → 가입 직후 바로 댓글 가능
- "가입 N일 이후" 같은 제약은 사용자 경험만 해침, 스팸은 신고 기능으로 대응
- 스팸/어뷰징 문제 발생하면 그때 다시 검토

### 댓글에도 좋아요 가능

**이유**
- 게시글/에피소드 좋아요와 동일하게 댓글에도 반응 가능
- `likes.target_type`에 `'episode' | 'post' | 'comment'` 모두 포함

---

## 브랜치 전략 결정

### develop 통합 + release 배포, 영역 prefix 유지 (2026-11-22 변경)

사용자 요청으로 기존 main 중심 GitHub Flow를 대체한다. 모든 신규 작업 브랜치는 최신 `origin/develop`에서 만들고 develop으로 PR한다. production은 release에 승격된 코드만 배포하며 staging은 후속 CD 결정에 따라 develop에서 opt-in 배포한다. 기존 main은 최초 전환 기준점과 이력 보존용으로 남긴다.

**흐름**
```
develop (기본 브랜치·개발 통합, CI 성공 후 staging opt-in 배포)
  └── be/feat/auth-jwt
  └── be/fix/payment-webhook
  └── fe/feat/episode-viewer
  └── fe/fix/viewer-scroll
  └── admin/feat/upload-form
  └── common/docs/code-review
  └── common/chore/env-setup

작업 브랜치 -- PR / squash merge --> develop
develop -- CI + staging opt-in --> staging
develop -- 승격 PR / merge commit --> release -- CI + production opt-in --> production

main (과거 이력 보존, 최초 전환 PR 이후 신규 작업·배포 대상 아님)
```

**병합·보호 규칙**

- 일반 작업 PR은 develop 대상이며 squash merge한다. hotfix도 develop에서 분기하고 같은 승격 경로를 거친다.
- release 대상 PR은 같은 저장소의 develop만 허용한다. 장기 유지하는 develop → release는 squash/rebase하지 않고 일반 merge commit으로 이력을 보존한다.
- release 승격은 develop의 누적 변경 전체를 포함한다. 아직 배포하면 안 되는 기능은 작업 브랜치에 두거나 승인된 비활성 상태로 유지한다. 긴급 수정만 release에 cherry-pick하는 별도 경로는 이번 결정에 포함하지 않는다.
- develop·release·main 직접 push를 로컬 훅에서 차단한다. GitHub 보호 규칙은 별도로 설정하고 CI 성공을 required check로 지정한다. 클라이언트 훅과 CI 파일만으로 서버 보호가 자동 설정되지는 않는다.
- production 배포는 release push에서 해당 커밋의 CI와 production opt-in이 통과한 뒤에만 한다. staging은 develop push와 staging opt-in에서만 배포한다. PR·main·태그만으로 배포하지 않으며, 배포 시 커밋 SHA를 이미지와 기록에 남긴다. 세부 계약은 [CD 분리 결정](guides/GUIDE_CONTINUOUS_DEPLOYMENT.md)을 따른다.
- 현재 첫 VPS는 결제 `test` 환경이다. release라는 이름으로 실결제를 켜지 않으며, 정식 운영 DB·secret·작가 계정 분리는 M7에서 확인한다.

**전환 상태와 순서**

- 2026-11-22 GitHub 읽기 조회 결과 default branch는 main, 원격 브랜치는 main만 존재, 저장소는 public, main은 protected다. merge commit은 비활성이고 squash만 활성이다. 보호 세부 내용은 연결 도구의 관리 권한 부족(403)으로 읽지 못했으므로 required checks가 설정됐다고 단정하지 않는다.
- 로컬에서 CI·훅·문서를 먼저 준비한다. CI는 전환 PR을 검증하기 위해 main/develop/release 대상 PR·push를 받는다. 전환 후 main 트리거 제거는 후속 확인한다.
- 사용자 승인 뒤 전환 PR을 main에 반영하고 그 최신 확정 커밋에서 develop/release를 생성한다. 기본 브랜치를 develop으로 바꾸고 merge commit을 허용한다. 두 통합 브랜치의 PR·status check·force push·삭제 보호를 설정한다. main은 보존한다.
- 기존 미커밋 변경·이미 병합된 작업 브랜치를 임의로 reset/rebase/checkout하지 않는다. 실제 원격 생성·설정 변경·push·배포는 아직 수행하지 않았다. [전환과 배포 절차](guides/GUIDE_DEPLOYMENT.md)를 따른다.

**브랜치 패턴**

| 타입 | 패턴 | 예시 |
|------|------|------|
| 기능 | `{영역}/feat/{기능}` | `be/feat/auth-jwt` |
| 버그 | `{영역}/fix/{내용}` | `fe/fix/viewer-scroll` |
| 리팩토링 | `{영역}/refactor/{내용}` | `be/refactor/test-fixtures` |
| 공통/설정/문서 | `common/{type}/{내용}` | `common/docs/code-review` |
| 긴급 핫픽스 | `{영역}/hotfix/{내용}` | `be/hotfix/payment-duplicate` |

영역: `be` (백엔드), `fe` (프론트), `admin`, `common`

**영역 분리 명확화 (2026-11-08)**
- BE API와 FE 소비 화면이 함께 필요한 기능도 `be/`와 `fe/` 브랜치·PR로 나눈다. FE가 새 API에 의존하면 BE를 먼저 develop에 머지하고 최신 origin/develop에서 FE 브랜치를 만든다.
- 여러 앱 파일을 수정한다는 이유로 `common/`을 사용하지 않는다. `common/`은 공유 패키지·저장소 공통 설정·영역 공통 문서 작업에 사용하고, 특정 영역의 구현 문서는 해당 구현 브랜치에 포함한다.
- BE API 변경에 따라 재생성하는 Admin API 타입은 BE 계약의 생성물이므로 해당 `be/` 브랜치에 포함한다. Admin 화면 동작 변경은 별도 `admin/` 브랜치로 분리한다.

**이유**
- 개발 통합과 배포 시점을 분리하면서 장기 브랜치는 develop/release 두 개로 제한한다. 전체 GitFlow의 release/*·별도 hotfix 경로는 도입하지 않는다.
- 영역 prefix를 맨 앞에 두고 area-first로 구성
  - `git branch`에서 `be/`, `fe/`, `admin/`, `common/` 별로 자동 그룹화
  - 어느 영역 작업인지 한눈에 확인, 영역별 진행 상황 파악 용이

---

## 모니터링 결정

| 도구 | 역할 |
|------|------|
| UptimeRobot | 사이트 다운 감지 + 알림 (무료) |
| Sentry | 코드 에러 추적, 프론트/백엔드 (무료 플랜) |
| OVHcloud 콘솔 | 제공되는 VPS 기본 지표 확인. CPU/메모리/디스크 지표별 제공 범위와 추가 수집 필요성은 배포 때 검증 |
| Grafana | 나중에 추가 (Docker로 쉽게 붙일 수 있음) |

---

## 프론트엔드 도구 결정

### FE·Admin import 경로 별칭 (2026-11-20)

각 앱의 `@/`는 해당 앱의 `src/`를 가리킨다. 다른 폴더의 내부 모듈은 `@/`, 같은 폴더의 파일은 `./`를 사용한다. 정적·동적 import, 타입 import와 테스트 mock에도 같은 규칙을 적용한다. `@d-web/shared` 등 패키지 이름과 자동 생성 파일의 경로는 유지한다.

FE는 `tsconfig.json`, Admin은 `tsconfig.app.json`의 `compilerOptions.paths`를 원본으로 삼는다. Astro는 기본 경로 해석을 사용하고, FE Vitest 및 Admin Vite·Vitest는 기존 Vite 8의 `resolve.tsconfigPaths: true`로 설정을 읽는다. 별도 경로 플러그인이나 중복 alias 매핑은 추가하지 않는다. 향후 작업에도 적용하도록 각 앱 `AGENTS.md`에 규칙을 기록한다. [설정과 검증](MODULES/COMMON/Tooling/IMPLEMENTATION_IMPORT_ALIASES.md)을 따른다.

### admin API 타입: openapi-typescript codegen 도입 (M1.5 F2 선행, 2026-07-14 확정)

**결정: `admin/src/types/index.ts`(수기 미러링)를 폐기하고, 백엔드 `app.openapi()` → `openapi-typescript` → `admin/src/types/api.gen.ts`(생성물, 커밋됨) 파이프라인으로 교체. `index.ts`는 그 위 얇은 별칭 레이어(`UserRead` 등 짧은 이름 재수출)만 남긴다.**

- **왜 F1이 아니라 F2인가**: F1은 타입 표면이 작아(`UserRead`/`AdminLoginResponse`/`TotpSetupResponse` 4개) 수기로도 버틸 만해 의도적으로 미뤘다. F2(작품 CRUD)부터 Work/Tag/Episode 요청·응답 스키마가 한꺼번에 들어와 표면이 커지고, F3·F4도 이어 붙는 시점이라 지금이 도입 분기점.
- **문제**: 수기 미러링은 백엔드 스키마가 바뀌어도 `tsc`가 못 잡는다(둘 다 독립된 텍스트라 컴파일러 관점에서 드리프트가 안 보임) - 런타임에 `undefined`로만 드러난다. F1에서 `types/index.ts` 주석에 이미 "RoleEnum 값이 바뀌면 role 가드가 조용히 오작동" 경고를 남겨둔 상태였다.
- **채택**: `backend/scripts/export_openapi.py`(서버 기동 없이 `app.openapi()` 덤프) + `scripts/generate-api-types.sh`(루트, JSON 중간산출물 생성→`openapi-typescript`→삭제) + `admin package.json`의 `generate:types` 스크립트. 생성물(`api.gen.ts`)은 `routeTree.gen.ts`와 동일하게 **커밋**한다. 현재 admin CI는 lint/test/build를 실행하지만 타입 재생성 drift는 강제하지 않으므로, backend schema 변경자가 `pnpm --filter admin generate:types`를 실행하고 diff를 함께 검토한다.
- **탈락**: `@hey-api/openapi-ts`·`orval` 등 경쟁 도구도 검토했으나 openapi-typescript가 카테고리 다운로드 1위(주간 ~400만, 2026-07-14 npm 확인)이자 가장 얇음(타입만 생성, 런타임 클라이언트 강제 없음 - 기존 `packages/shared`의 `createApi` 래퍼를 그대로 유지).
- **규칙**: `api.gen.ts`는 손으로 고치지 않는다. 스키마 변경 후 `pnpm --filter admin generate:types` 재실행 → `index.ts` 별칭이 여전히 유효한지 확인.

---

## CI/CD 결정

### 첫 스테이징 배포 설정 준비 (2026-11-23, 당시 결정 이력)

로컬 Compose와 분리한 `deploy/compose.yml`을 사용한다. 외부 포트는 Caddy의 TCP 80/443뿐이며, backend는 비root로 실행하고 같은 이미지의 Alembic migration 성공을 API 기동 조건으로 둔다. 브라우저 API 주소는 frontend/admin 빌드에 주입하고 Astro 내부 API 주소는 런타임에 분리한다. secret 파일은 서버의 저장소 밖에 둔다.

GHCR/CD 구현에 앞서 첫 수동 배포는 CI 성공을 확인한 release의 동일 SHA로 서버에서 세 이미지를 빌드하는 초기 절차를 준비한다. 이는 develop/작업 브랜치 배포를 허용하거나 release CI 성공 조건을 없애는 결정이 아니다. Compose는 SHA의 진위와 GitHub CI 성공을 자동 검증하지 않으므로 작업자가 확인한다. 이후 자동화는 기존 release CI 성공 → 이미지 발행 → VPS 배포 계획을 유지한다. 실제 공개 배포·자동 HTTPS·백업 복구는 미완료다. [실행 절차](../deploy/README.md), [구현·검증](MODULES/INFRA/DockerCompose/IMPLEMENTATION_STAGING_DEPLOYMENT.md).

### 스테이징·운영 CD 분리 (2026-11-25 후속 결정)

후속 구현은 `develop → staging`, `release → production`으로 분리한다. 환경별 GitHub Environment, 별도 DB volume·secret·R2 설정·edge network를 사용하고 shared Caddy edge는 legacy staging Caddy volume을 보존한다. `STAGING_DEPLOY_ENABLED`와 `PRODUCTION_DEPLOY_ENABLED`는 Repository Variables이며 기본 off다. GHCR private image, Cloudflare Access service token과 forced-command SSH, backup·migration·healthcheck 코드는 준비했지만 실제 VPS·Tunnel·키·GitHub 환경 활성화는 미완료다. [CD 운영 가이드](guides/GUIDE_CONTINUOUS_DEPLOYMENT.md), [구현·검증](MODULES/INFRA/DockerCompose/IMPLEMENTATION_CONTINUOUS_DEPLOYMENT.md).

배포 job 이력의 성공은 현재 실행 상태의 증거로 사용하지 않는다. 실행 중인 같은 SHA 요청은 worker를 공유하지만, 완료 후 재요청은 현재 branch HEAD 검증과 실제 배포를 다시 수행한다. 최초 bootstrap은 두 환경 내부 기동 → shared edge 전환 → 브라우저 확인·초기 데이터 준비 → 정기 자동 배포 활성화 순서로 진행한다. 정기 승격의 staging 브라우저 검증 조건을 edge 전환 전 최초 기동에 적용해 순환 조건을 만들지 않는다.

공급망 보강으로 모든 외부 Action을 공식 저장소에서 확인한 전체 commit SHA에 고정하고 checkout 자격증명 저장을 끈다. 이미지 발행과 서버 접속은 별도 reusable workflow·runner로 분리한다. 빌드는 Environment 없이 Repository의 공개 `STAGING_API_HOST`/`PRODUCTION_API_HOST`만 입력받고 `packages: write`를 사용한다. 배포 credential은 Environment에만 저장하고 빌드 호출에 전달하지 않는다. 배포 runner는 `contents: read`와 신뢰한 commit의 배포 스크립트만 사용한다. 브랜치 보호·계정 MFA 등 외부 설정과 악성 앱 이미지 자체의 위험은 별도 관리한다.

### CI: GitHub Actions 도입 이력과 현재 상태 (2026-06-22, 2026-08-23 갱신)

**결정: M0 F1을 백엔드 CI부터 구현한다. PR(→main)·main 푸시 시 ruff + format + pytest를 GitHub Actions로 돌린다. CD/배포(F2~F3)와 FE/admin job은 후속.**

**당시 상태 (2026-11-22 로컬 변경 기록)**: `.github/workflows/ci.yml`은 main/develop/release 대상 PR·push에서 branch-policy와 backend/frontend/admin을 검사한다. release PR의 출처는 같은 저장소 develop으로 제한한다. frontend는 lint/astro check/build/test와 SSR 검사, admin은 lint/build/test를 실행한다. GitHub에서 변경된 CI가 실행된 결과는 당시 미검증이며 CD 구현 전 기록이다. 현재 CD 상태는 위의 2026-11-25 후속 결정을 따른다. 위 main 중심 문장은 단계적 도입 당시 이력이다.

- **범위 = 백엔드 우선**: 결제·인증·Signed URL 등 데이터 무결성 리스크가 BE에 집중 → 가장 비싼 회귀부터 막는다. FE/admin(eslint+tsc)은 frontend ESLint 셋업 선행 필요라 분리.
- **도구**: `astral-sh/setup-uv`(캐시) + `uv sync --locked`(lockfile 재현성) + `actions/checkout`. Python은 `uv python install`이 `requires-python`(3.12)으로 자동 설치.
- **검사 범위 = be.md PR 템플릿 게이트와 일치**: `ruff check src/`, `ruff format --check src/ tests/`. `migrations/`는 alembic 자동생성 + DB 적용 + forward-only라 의도적 제외(손대면 안 됨).
- **테스트 DB**: GitHub Actions `postgres:16` 서비스. conftest가 `SQLModel.metadata.create_all`로 스키마를 직접 만들어 CI에 alembic 스텝 불필요. 필수 env(`PASSWORD_PEPPER` 등)는 테스트 전용 더미값 주입(실제 비밀 아님).
- **`paths` 필터 미적용**: required check로 걸면 path-skip이 "pending"으로 남아 머지를 막는 트레이드오프 + 1인 저PR 볼륨이라 Actions 분 절약 한계효용 낮음.
- **CI 효력의 전제 = branch protection**: 2026-07-02 당시 private/free 환경에서는 보호 API가 플랜 제한으로 거부돼 로컬 main push 방지 훅을 보완책으로 도입했다. 2026-11-22 실제 저장소는 public이고 main은 protected로 조회된다. 현재는 그 과거 플랜 제한을 단정하지 않는다. develop/release의 required checks와 보호 규칙을 실제 설정해야 하며, 로컬 훅만으로 CI 성공·GitHub API 변경을 강제할 수 없다. 이번 보호 세부 조회의 403은 연결 도구의 관리 권한 부족이며 과거 플랜 오류와 구분한다.
- **후속**: `alembic upgrade head`+`alembic check` 게이트(모델↔마이그레이션 표류 차단), 액션 SHA 핀(공급망), CD(F2~F3).
- **완료된 후속**: HIBP 외부호출 테스트 격리(hermetic, 2026-06-24) - conftest autouse 전역 stub(`_stub_hibp`)으로 어떤 테스트도 `api.pwnedpasswords.com`에 실제 요청을 못 보내게 함(per-test mock 의존 제거). 실제 함수 본문 raise sabotage로 미도달 입증. FE/admin job(2026-07-23, #98) - pnpm 10 + Node 24 셋업, frontend job(astro check/build/vitest)·admin job(eslint/tsc·vite build/vitest) 전 job 그린. frontend ESLint(2026-08-18) - ESLint 10 flat config와 Astro/TS/React Hooks recommended를 추가하고 frontend job에서 astro check 전에 실행한다.

---

## 회차 식별/URL 결정

### 회차 번호 폐기: 랜덤 공개 ID URL + 작가 지정 정렬 (2026-07-28, 구현 완료 2026-08-03)

**결정: `episode_no`(순번) 개념을 없앤다. 독자 URL은 포스타입식 랜덤 8자리 숫자 ID(전역 유니크)로, 목록 정렬은 `created_at`(올린 순서)으로. 구현은 #85 머지 후 별도 PR.**

- 식별은 이미 UUID(PK)가 한다. 번호의 실제 역할은 ①독자 URL ②정렬 ③"N화" 표기 셋이었는데 - 표기는 불필요(제목만 노출, 사용자 결정), URL은 랜덤 ID로, 정렬은 created_at으로 각각 대체된다.
- **#85의 "번호 소진(재사용 불가)" 결정은 이 결정으로 대체된다.** 소진은 번호 기반 URL(`/works/{작품}/{번호}`)이 전제였다 - 전제가 사라지므로 함께 소멸. #85에 넣은 소진 UX(확인창 경고·409 안내 문구·max+1 삭제분 카운트)는 새 PR에서 제거한다.
- **시점 근거**: 출시 전이라 북마크를 가진 독자가 없다 - URL 스킴 변경 비용이 최소인 지금 확정. 출시 후엔 리다이렉트 없이 못 바꾼다.
- **created_at 정렬 근거**: 내렸다 재공개해도 원래 자리를 유지한다(published_at 정렬이면 재공개 시 맨 뒤로 밀림 - #85의 "내리기"와 조합 시 순서가 흔들림). admin에 번호 입력 UI가 원래 없어 실사용 순서 = 올린 순서였고, 그 동작이 그대로 보존된다.
- **랜덤 8자리**(1억 공간): 1인 작가 규모에서 생일 충돌 무시 가능. UNIQUE 제약이 백스톱, 충돌 시 재생성.
- 영향 범위: FE `[episodeNo].astro` 라우트, BE 읽기·카탈로그·스키마, admin "N화" 표기, 마이그레이션 1건(공개 ID 추가+백필, episode_no 제거).
- **구현에서 확정(2026-07-29)**: 컬럼명은 `public_id`(결정문의 "1억 공간·선행 0" 대신 선행 0 없는 `INTEGER 10_000_000~99_999_999`, 9천만 공간 - 정규화 문제 회피). URL 계층은 `/works/{workId}/{publicId}` 유지(단독 `/e/{publicId}`는 회차→작품 역조회 엔드포인트가 새로 필요해 기각). 생성은 앱단 `secrets.randbelow` + IntegrityError 재시도(최대 5회, 시도마다 새 ORM 인스턴스). soft delete는 유지하되 근거를 재정의 - "번호 재사용 방지"가 사라진 자리를 "M3 `purchases.episode_id`가 `ON DELETE` 없이(RESTRICT) 참조해 구매 기록이 걸린 회차는 하드 삭제 자체가 불가"로 대체(`docs/DB_SCHEMA.md` §purchases). 마이그레이션(`f3a43b32fcfb`)은 upgrade/downgrade 왕복 실측 완료(9행). 상세: `docs/MODULES/BE/Works/IMPLEMENTATION_EPISODE_PUBLIC_ID.md`.
- **정렬 정정(2026-07-30, 코드 리뷰 반영)**: 결정문의 "정렬은 created_at"은 **불충분했다**. 번호는 정렬 기준 역할도 겸했는데, `created_at`만 남기면 프롤로그를 나중에 끼워넣거나 잘못 올린 순서를 되돌릴 수단이 아예 없어진다(admin에 번호 입력 UI가 없었다는 근거는 "순서를 못 바꿔도 된다"가 아니라 "번호를 직접 칠 필요가 없다"였다). `episodes.sort_order`(작품 스코프, 작가 지정, 기본 `max+1`)를 추가하고 정렬을 `sort_order → created_at → id`로 확정한다. **UNIQUE는 걸지 않는다** - 유일 제약이 `episode_no`가 409를 뱉던 원인이고, 표시 순서는 동점이어도 tie-breaker가 깨준다. 재배열 API는 컬렉션 PUT(`PUT /admin/works/{workId}/episodes`)에 살아있는 회차 전량을 순서대로 전송(집합 불일치 = 409 = 낙관적 동시성 검사), admin UI는 ↑↓ 버튼(드래그앤드롭 의존성 도입 안 함). 마이그레이션 `a7c91d05e3b4`의 백필이 직전 정렬과 동일 순번이라 전환으로 순서가 바뀌지 않는다.
- **제목 필수화 동반(2026-07-30)**: `EpisodeCreate.title`의 서버 기본값 `'무제'`를 제거한다(빈 제목 = 422). 번호가 사라지면서 목록·액션 메뉴·뷰어 네비의 식별자가 **제목 하나로** 줄어, `'무제'` 행이 둘 이상이면 구분이 불가능해졌기 때문. admin의 "제목 필수"(`ensureTitle`) 결정은 원래 있었지만 **이미지 업로드가 만드는 지연 draft**만 예외로 서버 기본값을 타고 있었고(`IMPLEMENTATION_EPISODE_EDITOR.md`의 명시적 예외), 그 예외를 이번에 닫았다.
- **드래그 재배열 정정(2026-08-03, 사용자 결정)**: 위 "admin UI는 ↑↓ 버튼(드래그앤드롭 의존성 도입 안 함)"을 **뒤집는다**. `@dnd-kit`(`core` 6.3.1 + `sortable` 10.0.0)을 도입해 드래그로도 순서를 바꿀 수 있게 한다. 네이티브 HTML5 DnD는 **터치에서 이벤트 자체가 발생하지 않아** 태블릿에서 무반응이고 키보드로도 못 쓴다 - 의존성 0의 대가가 "특정 기기에서 기능이 아예 없음"이라 기각. 채택 근거는 실측: `@dnd-kit/core` 주간 다운로드 22,364,808건(2026-07-27~08-02), 같은 기간 `react-dom` 153,656,463건 대비 약 14.6%. **↑↓ 버튼은 존치**한다(드래그가 안 되는 상황의 대체 수단). 서버 API는 이미 "정렬된 id 목록 전량"을 받으므로 **백엔드 변경 없음** - 순수 admin 프론트 작업이고 별도 PR로 분리한다.

---

### 독자 회차 목록 UX: 날짜·정렬·진행률 (2026-08-03)

**결정: 작품 상세에 ①회차별 공개 날짜 ②최신순/등록순 정렬 토글(기본 최신순) ③첫 화 보기 ④이어 보기 + 작품 단위 진행률 바를 넣는다. 회차 내부 진행률(%)은 M2에 넣지 않고 M3로 미룬다.**

배경: 회차 번호 폐기(2026-07-28)로 독자가 "몇 화까지 봤다"를 기억할 수단이 사라졌다. 기본 정렬까지 최신순이면 돌아온 독자는 제목만 스무 개 늘어선 목록에서 진도를 알 수 없다. 번호가 하던 그 역할을 진행률이 대신한다.

- **날짜는 `first_published_at`**: 공개 시각이 독자에게 의미 있는 값이고 `created_at`은 작가가 draft를 만든 시각이라 무관하다. 구현 전 실측에서 #85의 "내렸다 재공개" 시 `published_at`이 새 공개 시각으로 갱신됨을 확인했으므로, 독자 표시 전용 최초 공개 시각 컬럼을 분리한다. 최초 즉시 공개와 예약 공개에서 한 번만 스탬프하고 재공개에서는 유지한다. 예약 공개는 목표 시각(`published_at`)이 아니라 DB가 실제 공개 상태로 전환한 시각을 기록한다 - 빈 본문 등으로 공개가 지연되면 두 시각이 달라질 수 있다. 기존 공개 회차는 마이그레이션에서 당시 `published_at`으로 백필한다.
- **정렬은 프론트에서 뒤집는다**: 회차 목록은 페이지네이션이 없어(M2 결정 5) 전량이 이미 응답에 있다. 서버 정렬은 `sort_order` 오름차순 그대로 두고 프론트가 역순으로 그린다(서버 왕복 0). 상태는 URL 쿼리(`?order=`)에 둔다 - 새로고침·공유에 남고 캐시 키도 자동으로 갈라진다.
- **첫 화 보기는 정렬 토글과 무관**: 항상 `sort_order` 기준 첫 회차. 최신순으로 보는 중에 "첫 화 보기"가 마지막 화로 가면 안 된다. 기본이 최신순이라 1화가 목록 맨 아래로 밀리므로 이 버튼의 역할이 더 커진다.
- **이어보기는 로그인 서버 저장 + 비로그인 기기 로컬 저장 + 클라이언트 섬** (2026-08-18 확장): 로그인 사용자는 기존 `viewer_progress`만 사용하고, 비로그인은 `localStorage`에 회차별 블록 인덱스·블록 내부 위치·갱신 시각을 저장한다. 로그인 상태에서는 로컬 값을 읽거나 쓰지 않으며 자동 병합도 하지 않는다. 로컬 값은 같은 브라우저의 UX 위치일 뿐 구매 권한·paywall·완독 판정의 근거가 아니다. **절대 SSR HTML에 넣지 않는다** - 작품 상세는 성공 시 `Cache-Control: public, max-age=60`(`lib/http.ts`)이라 HTML이 60초간 모든 독자에게 공유된다. 서버·로컬 개인 진행도를 HTML에 넣으면 남의 진도가 그대로 새어나가거나 공유 캐시 계약을 깨뜨린다.
- **작품 단위 바만 넣는 이유**: `읽은 회차 수 / 전체 회차 수`는 회차가 이산 단위라 왜곡이 없고, 이어보기가 어차피 조회할 데이터라 추가 비용이 0이다.

**회차 내부 진행률(%)을 M2에서 뺀 근거 (2026-08-03 코드 검증)**

지금 구조로는 정확한 회차 내 퍼센트를 만들 수 없다. 두 방식 다 **단독으로는 성립하지 않는다**.

- **서버 픽셀 누적은 원리적으로 불가능하다**: 본문 화이트리스트에 `paragraph`가 있어 글과 이미지가 섞인다(`lib/content_doc.py`, "글만 있는 회차도 공개 가능" - #76). 서버는 글 블록이 화면에서 차지할 높이를 알 수 없다(뷰포트 폭·폰트·줄바꿈 의존). 이미지 높이를 전부 저장해도 글 섞인 회차에선 계산이 반쪽이다.
- **클라이언트 스크롤 비율도 지금은 못 쓴다**: 뷰어가 이미지에 크기를 주지 않는다(`Viewer.tsx`의 `w-full h-auto` - `width`/`height` 속성도 `aspect-ratio`도 없음). 로드 전 높이가 0이라 `scrollHeight`가 계속 변하고, M2 결정 6("즉시 전량 요청")이라 수십 장이 동시에 들어와 변동이 더 크다. 이 상태로 비율을 저장하면 **믿을 수 없는 값이 쌓이고, 나중에 고쳐도 그 값들은 재활용할 수 없다**.
- **둘은 경쟁이 아니라 의존 관계다**: 이미지 높이 저장 → 뷰어 공간 예약 → `scrollHeight` 확정 → 그 위에서 스크롤 비율이 신뢰 가능해진다. 순서를 건너뛸 수 없다.

**복원 앵커 보강 (2026-08-14 사용자 결정, 2026-08-15 리뷰 보완)**: 위 판단은 회차 전체 진행률과 완독 판정에는 그대로 유효하지만, 복원까지 블록 인덱스만 쓰는 것은 실제 원고에서 충분하지 않았다. `398x5400`처럼 한 이미지 파일 안에 여러 패널이 들어가면 독자가 이미지 중간까지 읽어도 같은 블록 1개로만 기록돼 재진입 때 이미지 시작으로 돌아간다. M2는 `viewer_progress.page_no`와 함께 `block_offset_bp`(현재 블록 내부 0..10000)를 저장하고, 현재 렌더 높이에 같은 비율을 적용해 복원한다. 이 값은 회차 전체 분모를 쓰지 않으므로 이미지 공간 미예약 상태에서도 다른 블록의 로드 순서에 영향을 받지 않는다. 전체 진행률 표시, 완독 판정, 구매 후 CTA는 여전히 M3다. 복원 GET이 끝나기 전에는 초기 observer 값을 저장하지 않으며, 구버전 요청이 같은 블록을 다시 저장하면 기존 오프셋을 보존하고 블록이 바뀔 때만 0으로 초기화한다.

**M3 P1 순서(회차 진행률을 만들 때, 2026-08-26 보강)**: P0 판매 경로 뒤 ① 이미지 높이·byte size 저장 ② 뷰어 공간 예약 ③ 회차 전체 스크롤 비율과 완독 상태를 추가한다. M2의 하이브리드 앵커는 복원용으로 유지하고 M3 값은 표시·완독에 쓴다. 공개 `EpisodeSummary.is_purchased`는 항상 false인 placeholder라 제거하고, 기존 no-store `GET /works/{id}/progress`를 확장해 작품당 개인화 요청 1회로 구매 배지·완독·CTA를 갱신한다. 구매 회차와 paywall 없는 무료 회차는 `access_scope=full`, 미구매 부분 유료 회차는 `preview`라 분모가 섞이지 않는다.

2026-11-10 사용자 확인에서 구매 회차도 잠금으로 보이는 문제를 발견해 구매 배지만 선행 보완했다. 기존 progress에 구매 ID를 추가하고 단일 WorkExperience island에서 `구매완료`로 갱신한다. 완독·CTA 의미 변경은 후속으로 유지하고, 공개 placeholder 제거는 [코드 품질 후속 작업 Q3](milestones/M3_foundation.md#m3-quality-followups)으로 분리해 남은 구매 내역·환불 구현 전에 진행한다.

**M3 CTA 완료 판정 추가 결정 (2026-08-12)**: 작품 상세의 플로팅 CTA는 "최근에 연 회차"만으로 다음 회차를 고르지 않는다. 회차별 진행도를 조회해 현재 회차가 100% 완료됐을 때만 `다음 화 보기`로 전환하고, 100% 미만이면 `보던 회차 이어 보기`와 현재 회차 제목을 표시한다. 최초 진입은 기존처럼 `첫 화 보기`, 마지막 회차 완독 뒤에는 `마지막 화 다시 보기`다.

- **100%는 실제 끝 도달 이벤트로 확정한다**: 표시용 비율을 반올림해 100으로 보이게 하거나 `99% 이상` 같은 임계값을 쓰지 않는다. 공간 예약으로 `scrollHeight`가 안정된 뒤, 뷰어가 제공받은 전문의 마지막 최상위 블록 끝에 실제로 도달했을 때만 저장값을 정확히 100%로 고정한다. 중간 진행률은 표시용이며 복원 기준은 `viewer_progress.page_no + block_offset_bp`다.
- **부분 유료 미구매 회차는 무료 경계가 끝이 아니다**: 서버가 절단한 미리보기의 마지막 블록에 닿아도 회차 전문을 완독한 것이 아니므로 100%로 저장하지 않고 다음 화 CTA를 노출하지 않는다. 구매 검증 뒤 전문을 받은 상태에서 실제 끝에 도달해야 완료된다. 클라이언트가 보낸 완료값만 믿지 않고, 서버는 해당 사용자의 회차 열람 권한과 응답 범위를 기준으로 완료 저장 가능 여부를 검증한다.
- **작품 단위 진행률 의미도 맞춘다**: M2의 `읽은 회차 수 / 전체 회차 수`는 열어 본 회차 수도 읽은 것으로 세는 임시 계약이다. M3부터 분자를 `100% 완료 회차 수`로 바꿔, CTA의 완료 판정과 진행률 바가 같은 의미를 사용하게 한다.
- **게스트도 같은 완료 의미를 쓴다**: paywall 없는 무료 전문은 guest localStorage에 `progressBp`·`completed`를 저장할 수 있다. 유료 preview 끝은 완료가 아니며, 로컬 값은 로그인 상태와 자동 병합하지 않고 권한 근거로도 쓰지 않는다.
- **검증 가능한 상태 전이**: 진행도 없음 → 첫 화, 현재 회차 0~100% 미만 → 현재 회차 이어 보기, 현재 회차 100% + 다음 회차 있음 → 다음 화, 현재 회차 100% + 다음 회차 없음 → 마지막 화 다시 보기. 이미지 로드 전후에도 비율이 역행하지 않고, 잠금 경계 도달만으로 완료되지 않는 테스트를 포함한다.

이미지 높이 저장의 진짜 가치는 진행률이 아니라 **레이아웃 안정성**이다. 공간 예약이 없어 이미지가 로드될 때마다 콘텐츠가 튀고, 진행도 복원이 흔들린 이력도 있다(`50767af` 뷰어 진행도 복원 안정화). 진행률 정확도는 그 기반 작업의 부산물로 따라온다. ⚠️ **미검증**: 실제 CLS 수치는 측정하지 않았다 - 코드 구조에 근거한 추론이다.

### 뷰어 집중 모드: 스크롤 방향 반응형 상하단 컨트롤 (2026-08-20, #121)

**2026-11-20 화면 보완**: 에피소드 본문 위에 작품명·회차 제목·선택 부제·공개일을 게시글 머리말로 표시한다. 날짜는 사용자 선택에 따라 최초 공개일(`first_published_at`)을 KST로 계산해 날짜 값만 표시한다. 수정 시각으로 대체하지 않고 값이 없으면 날짜 줄을 생략한다. 공개 회차는 SSR, 비공개 구매 회차는 bootstrap 인가 뒤 브라우저에서 머리말을 표시한다. 고정 컨트롤과 본문 블록 단위 진행도 계약은 유지한다. `/works`와 `/commission`의 큰 영문 라벨·소개 제목·설명 영역은 제거하고 작은 `작품 목록`·`작업 안내` h1부터 목록을 시작한다. 작품 상세의 실제 작품명은 유지한다.

**2026-11-20 공통 레이아웃 보강**: 계정·구매 내역·설정·수정 화면의 바깥 여백과 제목 간격을 통일한다. 기존 `BaseLayout` 위에 Astro 슬롯으로 조합하는 `PageContainer`·`PageHeader`·`PageLayout`·`AuthLayout`을 두고, 폭·반응형 여백·섹션 간격은 `globals.css`의 의미 기반 Tailwind 토큰을 진실의 원본으로 삼는다. 공개 목록·인증·뷰어도 같은 컨테이너를 사용하되 폭과 뷰어 고정 바 공간을 명시적인 변형으로 유지한다. 페이지의 데이터 조회·인증·공유 캐시 계약은 레이아웃으로 이동하지 않는다. [상세 구현](MODULES/FE/Layout/IMPLEMENTATION_PAGE_LAYOUT.md)을 따른다.

**결정: 정상 회차 뷰어에서는 전역 Navbar·Footer를 숨기고, 기존 Viewer React 아일랜드가 고정 상단 헤더와 하단 플로팅 이전·다음 화 컨트롤을 함께 소유한다. 본문 끝의 제목형 이전·다음 화 nav도 별도 이동 수단으로 유지한다.** 플로팅 컨트롤은 최초·최상단·회차 끝에서 표시하고, 하향 48px 누적 시 숨기며 상향 24px 누적 시 다시 표시한다. 방향이 바뀌면 누적 거리를 초기화한다.

- **같은 아일랜드가 소유하는 이유**: Viewer는 진행도 복원 때문에 `window.scrollTo`를 실행한다. 별도 아일랜드가 scroll 이벤트만 보면 자동 복원을 독자의 하향 읽기로 오인해 첫 화면에서 컨트롤을 숨길 수 있다. 복원 목표 Y를 컨트롤 상태의 기준점으로 먼저 동기화한 뒤 스크롤해 이 경로를 분리한다.
- **레이아웃 비개입**: 두 컨트롤은 fixed이고 transform·opacity만 전환하므로 본문 높이와 스크롤 좌표를 바꾸지 않는다. 모바일 safe area를 padding·bottom 계산에 포함하고 `prefers-reduced-motion`에서는 transition을 제거한다. 숨은 동안 `inert`·`aria-hidden`·pointer 차단으로 화면 밖 포커스를 남기지 않는다.
- **실제 기능만 노출**: 상단은 작품 상세, 작품·회차 제목과 부제, 공유, 작품 상세의 `#episodes` 목록으로 연결한다. 제목 옆에는 잠금 표시를 중복 노출하지 않는다. 플로팅 하단과 본문 끝 nav는 서버가 공개 정렬로 준 인접 회차를 사용하며 회차 번호 산술을 하지 않는다. 플로팅 컨트롤의 없는 방향은 disabled·`aria-disabled`로 남겨 첫·마지막 경계를 알린다. 인접 회차 링크의 `data-astro-reload`는 client-only Viewer 상태 누출 방지 계약이라 유지한다.
- **공유**: Web Share API를 우선하고 미지원·실패 시 현재 URL을 Clipboard API로 복사한다. 사용자 취소는 실패로 알리지 않고, 실제 성공·실패 결과는 polite live region으로 알린다.
- **보안 경계 불변**: 컨트롤 prop은 공개 작품·회차 메타뿐이다. 본문과 presigned URL은 기존 no-store 콘텐츠 API에서만 받고, 진행도 저장소 선택과 paywall 절단·구매 권한에는 관여하지 않는다.
