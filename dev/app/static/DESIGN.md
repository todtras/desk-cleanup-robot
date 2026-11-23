# DESIGN.md — 화면 생김새의 기준

`style.css`는 이 문서의 토큰(색·글꼴·모서리·간격·크기)을 따른다. 기준은 Meta가 공개한 디자인 시스템
**Astryx**(<https://github.com/meta/astryx>)의 **neutral 테마**다. Astryx는 React 컴포넌트 묶음이고 우리 화면은
빌드 없이 서버가 그대로 내보내는 HTML·CSS·JS라, 컴포넌트를 가져다 쓰지는 못한다. 대신 테마가 정의하는
CSS 변수 값과 디자인 기록(`docs/design/`)의 규칙, 각 컴포넌트의 생김새(크기·모서리·색 역할)를 CSS로 옮겼다.
이 문서의 값을 바꾸면 `style.css` 맨 위 `:root` 토큰도 같이 바꾼다.

출처: 저장소 `meta/astryx` 2026-11-13 기준 `main`, npm `@astryxdesign/theme-neutral` 0.7.15의 `dist/theme.css`(해석된 값),
`packages/core/src/theme/tokens.stylex.ts`(기본 토큰), `docs/design/*.md`(디자인 기록),
`packages/cli/assets/docs/*.doc.mjs`(원칙·색·간격·모서리 안내), `packages/core/src/<컴포넌트>/*.tsx`(컴포넌트 치수).

## 우리 화면에 맞춘 것 (Astryx neutral과 다른 점)

- **글꼴:** neutral은 Figtree를 쓰지만 외부 폰트를 받지 않는다(로봇 노트북이 오프라인일 수 있다). neutral README가
  "시스템 글꼴로 떨어지는 것도 지원하는 선택"이라고 밝힌 그 fallback 묶음(`-apple-system, …, Arial, sans-serif`)에
  한글 글꼴만 덧붙였다. 제목과 본문은 같은 글꼴, 코드만 고정폭.
- **크기:** 노트북(마우스)은 Astryx 기본값에 가깝게 sm 28 · md 32 · lg 40px, 누르는 줄 40px. 손가락으로 누르는
  기기(`pointer: coarse`)에서만 md를 **44px**로 올린다(`defineTheme` 문서가 테마 재정의 예로 든
  `'--size-element-md': '44px'` 그대로): sm 36, lg 48, 줄 44. 비상정지는 어디서나 56px.
- **비상정지:** Button `destructive`의 **기본값**(진한 `error` 면 + 흰 글, 대비 5.9:1)을 쓴다. neutral 테마는
  destructive를 연한 면(`error-muted` + `on-error-muted`)으로 눌러 두지만, 안전 조작은 화면에서 가장 크게 보여야 하므로
  이 버튼만 "진한 면(status, solid)"으로 두고, 확인 창의 실행 버튼은 neutral 값(연한 면)을 따른다.
  두 치수가 다른 것은 `design:system-states` DR3·DR4가 허용하는 "같은 뜻, 다른 세기"다.
- **상태 칸의 면:** 로봇이 멈췄으면(비상정지·오류) 상태 칸이 `error-muted` 면(연한 빨강 + 진한 빨강 글)으로,
  연결이 끊겨 상태를 모르면 `background-muted` 회색 면으로 바뀐다. 이전 디자인의 "어두운 반전면"은 Astryx에
  해당 토큰이 없어(반전면은 잠깐 뜨는 토스트에만) 쓰지 않는다.
- **아이콘:** neutral의 아이콘 세트는 Lucide다. 파일을 받지 않고 일곱 개(정보·주의·연결 끊김·화살표·닫기·설정·꺼진 카메라)와
  이 프로그램의 마크(집게) 하나만 CSS `mask` 데이터 URI로 그린다. 상태 띠(Banner)는 색 + 아이콘 + 글을 항상 함께 둔다(색만으로 뜻을 전하지 않는다).
- **상태 점(StatusDot)**은 8px이고 항상 옆에 상태 이름 글이 붙는다. 점 색은 Astryx 상태 색만 쓴다:
  대기 `icon-secondary` 회색, 정리 중 `text-success`, 일시정지 `text-warning`, 비상정지·오류·연결 끊김 `text-error`,
  정리 끝 `accent`. 깜빡임(pulse 2초)은 비상정지·오류에만.
- **작업 기록 줄:** 터미널 창 흉내(점 3개·고정폭 글씨)는 뺐다. Astryx에서 고정폭은 코드에만 쓰고, 목록은 칸막이 없이
  줄과 실선(Item rows)으로 그린다. 주의·오류만 보는 필터는 기록 제목 옆의 작은 SegmentedControl이고, 개수는 Badge다.
- **배치:** Astryx는 배치를 정하지 않는다. 시연이 노트북이라 1024px 이상을 기준으로 잡았다 — 화면 전체가 스크롤 없이
  한 번에 들어오는 대시보드(왼쪽 큰 패널: 카메라 두 장 + 작업 기록, 오른쪽 열: 상태·조작·비상정지), 설정은 오른쪽에서
  열리는 드로어(Dialog를 창 오른쪽에 붙인 것). 그보다 좁으면 한 열로 쌓이고 비상정지는 아래에 고정된다.
- **다크 모드:** Astryx 토큰은 `light-dark()`로 어두운 값도 갖지만 아직 넣지 않았다(`color-scheme: light`).
  필요하면 아래 색 표의 어두운 값을 `@media (prefers-color-scheme: dark)`로 추가하면 된다.

## 이 화면의 설계 메모 (frontend-design 스킬로 점검한 것)

- **대상과 할 일:** 작업대 위 작은 로봇 팔이 사무용품(펜·테이프·물병·지우개·종이)과 공장 부품(짧은·중간·긴 계단 모양)을
  집어 수거함에 넣는다(화면 제목 "자율 픽 앤 플레이스 시스템", 프로젝트 이름 "ACT 기반 웨어하우스 관리 시스템",
  유스케이스 둘). 쓰는 사람은 로봇을 모르는 사람이고, **시연은 노트북**에서 한다(휴대폰은 돌아가기만 하면 된다).
  화면의 일은 둘뿐이다. 안전하게 시작하고 멈추기, 로봇이 지금 뭘 하는지와 뭘 남겼는지 보기.
- **눈에 띄는 요소는 둘:** 작업대 카메라(인식 박스가 그 위에 뜬다)와, 로봇이 지금 하는 일을 말하는 한 문장
  (`#message`, 노트북 Heading 1 = 24px, 휴대폰 Display 3 = 30px, **보통 굵기**). Astryx의 display 역할은 굵지 않다.
  큰 글을 가볍게 두고 나머지를 조용히 둔 것이 이 화면의 인상이다. 빨간 비상정지는 장식이 아니라 안전 장치라 예외다.
- **면의 겹:** 연회색 바탕(`background-body`) 위에 흰 면(Section)이 구역을 나눈다. 노트북에서는 면이 셋이다 —
  카메라·작업 기록 패널, 상태·조작 패널, 비상정지. 영상 두 장은 1px 선이 있는 카드(Card)다. 면 안에서는 테두리를
  더 두지 않고 간격과 실선으로만 나눈다 (`design:spatial-hierarchy` DR3 "공간이 먼저, 담는 것은 나중").
- **설정은 드로어:** 다른 페이지로 가지 않고 오른쪽에서 460px 창이 열린다(`<dialog>`를 오른쪽에 붙인 것,
  `shadow-high`, 뒤는 `overlay`). 머리(제목·닫기), 스크롤되는 몸통(항목들), 고정된 발(저장 줄·비상정지)로 나뉜다.
  저장하지 않고 닫으면 확인 창을 띄우고 저장된 값으로 되돌린다. 휴대폰에서는 전체 폭이다.
- **흔한 생성 화면과 다른 점을 일부러 고른 것:** 상태를 글자색이 아니라 점으로, 숫자 셋을 상자에 담지 않고 실선으로,
  버튼 위 꼬리표는 화면에서 숨김, 문구를 가운뎃점(·)으로 이어 붙이지 않고 문장으로, 확인 창의 버튼 이름은
  흐름 내내 같게("정리 시작", "물건 놓기").
- **움직임:** 버튼 눌림 125ms, 상태 칸의 면 색이 바뀌는 300ms, 멈추기를 기다리는 버튼의 고리(aria-busy), 비상정지
  점의 깜빡임. 모두 사용자의 조작이나 바로 봐야 하는 상태에 답하는 움직임이다. 움직임 줄이기 설정이면 모두 끈다.
- **글:** 사용자 말로, 능동태로, 한 요소가 한 가지만 말한다. 빈 상태와 오류는 다음에 할 일을 알려 준다.
  로봇 용어(정책·에피소드·체크포인트)는 쓰지 않는다.

---

## Astryx에서 가져온 규칙

Astryx `principles` 문서의 여덟 규칙과 `docs/design/`의 디자인 기록 가운데 우리 화면에 해당하는 것.

- **컴포넌트가 있는 것은 그 모양을 따른다.** 버튼·배지·상태 점·진행 막대·띠·창·입력칸은 아래 "컴포넌트 대응표"의
  Astryx 컴포넌트 치수와 색 역할을 그대로 쓴다. 새 요소를 만들 때도 먼저 Astryx에 같은 역할의 컴포넌트가 있는지 본다.
- **값이 아니라 역할로 색을 부른다.** `#000` 같은 값 대신 `--color-text-primary` 같은 역할 토큰만 쓴다.
  상태 색(success·warning·error·info)은 그 뜻일 때만 쓰고, 꾸밈에는 쓰지 않는다.
- **면은 겹으로 읽힌다:** body → surface → card → popover. 각 겹은 아래 겹 위에 놓인 것으로 보여야 한다.
- **틀을 먼저 정한다(frame-first).** 머리말(TopNav) + 구역(Section)으로 화면을 나누고 그 안에 내용을 넣는다.
  빽빽한 자료(알림, 수거함 표)는 칸막이 카드 없이 **줄과 실선**으로 그린다. 카드는 낱개(영상 한 장)에만.
- **Badge는 셀 수 있는 상태에만**(단계, 몇 번째 시도). 로봇 상태처럼 "지금 어떤가"는 StatusDot + 글이다.
- **공간의 세 단계**(`design:spatial-hierarchy`): 이름과 값처럼 붙어 있는 것 4–8px, 같은 묶음 안 12–16px,
  구역 사이 16–24px. 한 간격을 어디나 똑같이 쓰지 않는다.
- **조작의 가락**(`design:control-rhythm`): 한 줄에 놓인 조작은 높이와 기준선을 맞춘다. 보기에는 작아도
  누르는 영역은 44px을 지킨다.
- **모서리는 역할을 따르고 안팎이 동심**(`design:shape-relationships`): 안쪽 6 · 조작 10 · 담는 것 12 · 창 28px.
  둥근 그릇 안의 둥근 것은 `바깥 모서리 − 여백`으로 계산한다(속도 선택: 홈 10px, 여백 4px → 칸 6px).
- **강조는 아껴 쓴다**(`design:color-emphasis`): 한 묶음의 조작에는 primary(검정) 하나만. 눌림은 바탕을 바꾸지
  않고 얇은 덧칠(overlay-hover 5%, overlay-pressed 10%)로 보여 준다.
- **시스템 상태의 세 세기**(`design:system-states`): 오래 보이는 알림은 **조용한 면**(muted 면 + 진한 글 + 아이콘),
  급한 것은 **진한 면**(solid), 잠깐 뜨는 것은 반전면. 세기를 바꿔도 뜻(오류·주의·정보)은 같은 색 가족 안에서.
  바쁜 상태(기다림)는 크기를 바꾸지 않고 그 자리에서 표시한다. 상태 뜻은 색 없이도 글이나 아이콘으로 읽혀야 한다.
- **글의 역할이 보여야 한다**(`design:typography-hierarchy`): 제목·본문·이름표·보조 글·코드가 크기·굵기로
  분명히 다르다. 보조 글(secondary)과 쓸 수 없는 글(disabled)이 비슷해 보이면 안 된다. 한 줄은 80자 안.
- **휴대폰 글자 크기**(`design:mobile-typography`, Astryx의 유일한 승인 기록): 굵은 포인터이고 폭이 1024px 미만이면
  본문 16px(`max(14, 16)`), 비율은 Display 1이 42px로 유지되도록 다시 계산한 1.1736. 문서 루트 글자 크기는 바꾸지 않는다.
- **움직임은 뜻이 있을 때만**(`design:motion`, `design:reduced-motion`): 빠른 응답 125ms, 면이 바뀌는 300ms.
  움직임 줄이기에서는 즉시 바뀐다.
- **깊이는 조용히**(`design:elevation-hierarchy`): 그림자는 떠 있는 것(확인 창)에만. 붙어 있는 면은 선이나 색 차이로.

## 토큰

### 색 (neutral 테마, 라이트 값)

| 토큰 | 값 | 우리 화면에서 쓰는 곳 |
| --- | --- | --- |
| `--color-background-body` | `#f1f1f1` | 페이지 바탕 |
| `--color-background-surface` | `#ffffff` | 머리말, Section(상태·조작·알림·설정), 비상정지 바, 확인 창 |
| `--color-background-card` | `#ffffff` | 영상 카드, 펼친 알림 내용면 |
| `--color-background-muted` | `#f1f1f1` | 연결이 끊겼을 때의 상태 칸 |
| `--color-text-primary` | `#000000` | 제목, 본문, 버튼 글 |
| `--color-text-secondary` | `#474747` | 보조 글, 상태 이름, 영상 제목, 표 머리 (흰 바탕 대비 9.7:1) |
| `--color-text-disabled` | `#919191` | 쓸 수 없는 글(버튼은 opacity .5로 대신함) |
| `--color-icon-secondary` | `#6a6a6a` | 대기·연결 중 상태 점 |
| `--color-accent` | `#1b1b1b` | primary 버튼, 진행 막대, 초점 테두리, 체크 상자, 인식 박스 이름표 |
| `--color-on-accent` | `#ffffff` | 검정 면 위 글 |
| `--color-neutral` | `rgba(0,0,0,.06)` | secondary 버튼, 입력칸, 속도 선택 홈 |
| `--color-overlay-hover` / `-pressed` | `rgba(0,0,0,.05)` / `.10` | 버튼·줄 위에 올리는 덧칠 |
| `--color-overlay` | `rgba(0,0,0,.5)` | 확인 창 뒤 가림 |
| `--color-border` | `rgba(0,0,0,.08)` | 실선(머리말 밑, 줄 사이, 카드 테두리) |
| `--color-border-emphasized` | `#d4d4d4` | 진행 막대 홈, 단계 트랙의 남은 칸 선 |
| `--color-success` / `--color-text-success` | `#198100` / `#2f7d33` | 끝난 진행 막대, 인식 박스 / 정리 중 점, 연결됨 점, 저장됨 글 |
| `--color-warning` / `--color-text-warning` | `#ffce2f` / `#836700` | (안 씀) / 일시정지 점, 주의 알림 점 |
| `--color-warning-muted` / `--color-on-warning-muted` | `#fae19e` / `#4b3900` | 주의·오류 모음 띠 |
| `--color-error` / `--color-on-error` | `#c9303a` / `#ffffff` | 비상정지 버튼 |
| `--color-text-error` | `#c0262c` | 비상정지·오류·연결 끊김 점, 오류 알림 점, 저장 실패 글 |
| `--color-error-muted` / `--color-on-error-muted` | `#ffc4be` / `#76000c` | 멈춘 상태 칸, 연결 끊김 띠, 거부된 명령 안내, 확인 창의 실행 버튼 |
| `--color-info-muted` / `--color-on-info-muted` | `#b9d7ff` / `#003978` | 명령을 받았다는 안내, 설정 잠김 안내 |
| `--color-background-gray` / `--color-text-gray` | `#e2e2e2` / `#1b1b1b` | Badge(시도 횟수, 기록 개수) |
| `--shadow-high` | `0 4px 6px rgba(0,0,0,.10), 0 12px 24px rgba(0,0,0,.15)` | 확인 창 |

어두운 값(참고, 미적용): body `#1b1b1b`, surface `#262626`, card `#1b1b1b`, text-primary `#ffffff`, text-secondary `#9e9e9e`,
accent `#f1f1f1`, on-accent `#111111`, border `rgba(255,255,255,.10)`, success `#64af4c`, error `#ff705d`, warning `#ffce2f`.

### 간격 · 모서리 · 크기 · 초점 · 움직임

| 묶음 | 토큰 → 값 |
| --- | --- |
| 간격(4px 단위) | `--spacing-1` 4 · `-2` 8 · `-3` 12 · `-4` 16 · `-5` 20 · `-6` 24 · `-8` 32 · `-10` 40 |
| 모서리 | `--radius-inner` 6 · `--radius-element` 10 · `--radius-container` 12 · `--radius-page` 28 · `--radius-full` 9999 |
| 조작 높이 | 노트북 `--size-element-sm` 28 · `-md` 32 · `-lg` 40 (조작 4개, 확인 창, 저장) · `--size-row` 40 (누르는 줄); 손가락 기기(`pointer: coarse`) 36 / 44 / 48 / 44; `--size-estop` 56 — Astryx 기본은 28/32/36 |
| 선 | `--border-width` 1px |
| 초점 | 2px 실선 `--color-accent`, 바깥으로 3px 띄움. 비상정지와 destructive 버튼은 `--color-error` 색 |
| 움직임 | `--duration-fast` 125ms(버튼·펼치기) · `--duration-medium` 300ms(면 색·진행 막대) · `--ease-standard` cubic-bezier(.24,1,.4,1) |

### 글자

글꼴은 시스템 글꼴 하나(`--font-family-body`), 코드만 `--font-family-code`(ui-monospace). 굵기 400/500/600/700.
크기는 두 벌이다. **노트북(가는 포인터)**은 base 14px·비율 1.2, **휴대폰(굵은 포인터, 1024px 미만)**은 base 16px·비율 1.1736.

| 역할 (Astryx Text/Heading) | 노트북 | 휴대폰 | 굵기 | 우리 화면에서 |
| --- | --- | --- | --- | --- |
| display-3 | — | 30 / 44 | 400 | 휴대폰에서 로봇이 하는 일 한 문장 `#message` |
| heading-1 | 24 / 32 | 26 / 36 | 400 / 600 | 노트북의 `#message`(400), 숫자 셋(정리 완료·직접 정리 필요·정리할 물건, 600) |
| heading-2 | 20 / 28 | 22 / 32 | 600 | 확인 창 제목, 설정 창 제목 |
| heading-3 | 17 / 24 | 19 / 28 | 700 | 머리말 제목 |
| heading-4 | 14 / 20 | 16 / 24 | 700 | 구역 제목(작업 기록, 수거함 안내) |
| label | 14 / 20 | 16 / 24 | 500 | 버튼, 상태 이름, 설정 항목 이름 |
| body | 14 / 20 | 16 / 24 | 400 | 다음에 할 일, 확인 창 설명 |
| supporting | 12 / 20 | 14 / 20 | 400 / 500 | 보조 글(`.hint`), 기록 줄, 숫자 이름, 표 머리, Badge, 영상 제목(500), 기록 필터(500) |

(크기 / 줄 높이, px) 휴대폰 값은 `@media (pointer: coarse) and (max-width: 1023.98px)` 안에서 토큰만 바꿔 적용한다.

### 아이콘

Lucide(neutral 테마의 아이콘 세트) 20px, 선 두께 2, `currentColor`. 파일 대신 `style.css`의 `--icon-*` 데이터 URI를
`mask`로 그린다. 쓰는 것: `info`(정보 띠), `triangle-alert`(주의·오류), `wifi-off`(연결 끊김), `chevron-down`(순서 버튼, 선택 상자),
`x`(설정 창 닫기), `sliders-horizontal`(설정 버튼), `video-off`(영상이 없을 때 그 자리, 28px).
직접 그린 것 하나: `--icon-mark`(집게가 물건을 잡는 모양) — 머리말의 28px 검정 마크(`.mark`)와 탭 아이콘(`index.html`의
`<link rel="icon">`)이 같은 그림이다. 화면에서 장식은 이 마크 하나뿐이다.

## 컴포넌트 대응표

| 화면 요소 | Astryx 컴포넌트 | 치수·색 (CSS 클래스) |
| --- | --- | --- |
| 머리말 | TopNav | 높이 56, surface 면, 아래 1px `border`; 제목 heading-3 (`.top`) |
| 프로그램 마크 | (없음, 직접) | 28px `accent` 상자(모서리 8) 안의 흰 집게. 제목 앞에 하나 (`.mark`) |
| 설정 버튼 | Button secondary + Icon | md 높이, `neutral` 면, 모서리 10, sliders 아이콘 (`.settings-btn`) |
| 설정 창 | Drawer (Dialog를 오른쪽에 붙임) | 폭 460(휴대폰 100%), surface 면, `shadow-high`, 뒤 `overlay`; 열릴 때 오른쪽에서 300ms (`dialog.drawer`) |
| 카메라 + 작업 기록 | Section 하나, 안을 실선으로 | 위 카메라 두 장(4:3 Card), 아래 기록 제목·필터·목록. 목록만 스크롤 (`.workspace`, `.log`) |
| 작업 기록 필터 | SegmentedControl + Badge | 전체 / 주의와 오류 + 개수 Badge (`.log-filter`) |
| 연결 표시 | StatusDot + Text supporting | 8px 점 + 글 "연결됨/연결 중/연결 끊김" (`.conn`) |
| 상태 이름 | StatusDot + Text label | 점 색은 `--state`, 글은 secondary (`.state-label`) |
| 시도 횟수 · 기록 개수 | Badge neutral | 높이 20, 알약, `background-gray` + `text-gray`, supporting 500 (`.badge`) |
| 단계 트랙 | Stepper (가로 4칸) | 칸마다 위 3px 선 + supporting 글. 지나온·지금 칸은 `accent` 선, 지금 칸 글은 600; 정리 중에만 보임 (`.steps`) |
| 경과·걸린 시간 | Text supporting | 상태 줄 오른쪽 끝, tabular-nums. 정리 중 "N초 경과", 끝나면 "N초 걸림" (`.elapsed`) |
| 새로 쌓인 기록 줄 | (움직임) | `info-muted` 면에서 투명으로 1.6초 가라앉음, 한 번만. 움직임 줄이기면 없음 (`.notis li.new`) |
| 하는 일 한 문장 | Text heading-1(노트북) / display-3(휴대폰) | 400 굵기, `text-wrap: balance` (`.message`) |
| 진행 막대 | ProgressBar | 8px, 홈 `border-emphasized`, 채움 `accent`, 끝나면 `success` (`.bar`) |
| 상태·조작 · 비상정지 · 카메라·기록 | Section | surface 면, 모서리 12, 안쪽 16(노트북 20) (`.section`) |
| 영상 한 장 | Card + AspectRatio 4:3 | card 면 + 1px `border`, 모서리 12, 위에 supporting 500 제목; 제목 오른쪽 끝에 영상이 올 때만 StatusDot(success) + "실시간" (`.cam-frame`, `.live`) |
| 영상이 없을 때 | EmptyState | 카드 가운데 `video-off` 28px(icon-secondary) + 한 문장 (`.cam-note`) |
| 조작 버튼 | Button primary / secondary / ghost | lg(40/48), 모서리 10, 덧칠 hover/pressed, disabled opacity .5 (`button`, `.primary`, `.ghost`) |
| 멈추기를 기다리는 버튼 | Button isLoading | `aria-busy="true"` → 14px 고리 + "멈추는 중…" |
| 비상정지 | Button destructive(기본값) | 56px, `error` 면 + 흰 글; 정리 화면과 설정 창에 하나씩 (`.estop`) |
| 연결 끊김 · 명령 안내 · 설정 잠김 | Banner (card) | muted 면 + 아이콘 20 + 글, 모서리 12 (`.offline-banner`, `.command-msg`, `.locked`) |
| 기록 줄 · 수거함 표 | List/Item rows, Table | 줄 사이 1px `border`, 좌우 끝까지, 세로 여백 6~8 (`.notis li`, `table.bins`) |
| 확인 창 | AlertDialog | surface 면, 모서리 12, `shadow-high`, 뒤 `overlay`; 좁으면 버튼 세로, 실행이 위 (`dialog.ask`) |
| 설정 항목 | Field (label + supporting + 조작) | 항목 사이 1px `border`, 항목 안 간격 4·8 (`.field`) |
| 정리할 물건 | CheckboxList, 묶음 제목은 Heading 5 | 줄 `--size-row`, 상자 18px `accent`, hover 덧칠; 묶음은 유스케이스별 (`.check-group`, `.check`) |
| 집는 순서 | List/Item rows + IconButton | 줄 `--size-row`, 번호·이름·수거함, 위아래 chevron 버튼 md 크기, 꺼 둔 물건은 `text-disabled` (`.order`, `.icon-btn`) |
| 속도 | SegmentedControl | 홈 `neutral` 10px, 여백 4, 고른 칸 surface 6px (`.radios`, `.radio`) |
| 다시 시도 횟수 | Selector | md 높이 `neutral` 면, 오른쪽 chevron (`select`) |

## Do / Don't

**Do**
- 새 요소는 Astryx에 같은 역할의 컴포넌트가 있는지 먼저 보고 그 치수·색 역할을 따른다.
- 색은 역할 토큰으로만. 상태 색은 상태에만, 한 묶음에 primary 하나.
- 상태는 색 + 글(+ 아이콘). 색만으로 뜻을 전하지 않는다.
- 간격은 4px 단위 토큰만. 세 단계(붙은 것 / 묶음 / 구역)를 다르게.
- 누르는 것은 노트북 32px 이상, 손가락 기기 44px 이상(토큰이 알아서 바뀐다). 초점 테두리는 항상 보이게, 움직임 줄이기를 존중.
- 노트북 배치는 한 화면에 다 들어와야 한다. 새 요소를 오른쪽 열에 더하면 687px 높이(1366×768 노트북의 브라우저)에서 넘치지 않는지 본다.

**Don't**
- 값 하드코딩(`#fff`, `16px`)으로 토큰을 우회하지 않는다.
- 모든 구역을 카드로 감싸지 않는다. 줄 목록에 칸막이를 두지 않는다.
- Badge를 꾸밈이나 "정상"처럼 늘 같은 상태에 쓰지 않는다.
- 그림자를 붙어 있는 면에 쓰지 않는다. 그라데이션·장식 띠·전부 대문자 꼬리표·가운뎃점 메타 문자열을 쓰지 않는다.
- 외부 폰트·CDN·아이콘 파일을 받지 않는다.
