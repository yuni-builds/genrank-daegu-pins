# GenRank 심사 기준 5회 교차 검수 기록 — 「대구 89, 핀 꽂기」

기준: `https://www.genrank.com/ko-kr/contest` 심사 기준(개발 트랙 8개 항목 80점 + 예선 기준)과
`research/genrank-상위권-생활형-분석-20261230.md` 체크리스트. 2026-12-30 진행.

---

## 1차 — 예선 통과·배포 안정성·HTTP·정확성

점검: 전 라우트(150개 동 페이지·150개 동 JSON·별칭 5개·정적·오류 경로) HTTP 상태, HTTPS 프록시 뒤 공개 주소,
오류 응답 코드, 예선 문구(`출처: GenRank.com`) 노출, 첫 화면·README 문구와 실측 숫자 일치 여부.

| # | 발견 | 수정 |
|---|---|---|
| 1-1 | Render 같은 HTTPS 프록시 뒤에서 `request.url_root`가 `http://…`를 돌려줘 canonical·`og:image`·sitemap·robots의 Sitemap 주소가 http로 나감 | `ProxyFix(x_for=1,x_proto=1,x_host=1,x_port=1)` 적용 + `_base_url()` 우선순위 `SITE_URL` config → 환경변수 `SITE_URL` → `RENDER_EXTERNAL_URL` → `url_root`. 테스트 `test_proxy_https_base_url_and_405` |
| 1-2 | `POST /` 같은 지원하지 않는 메서드가 405 처리 함수를 거치며 **404 상태**로 응답 | `_not_found(message, status=405)`로 405 반환. 테스트에 포함 |
| 1-3 | 첫 화면 사실 문구 "대구 9개 구·군 중 나머지 7곳을 다 합쳐도 33.3%" — 위치 확인 72곳에는 대구 밖 경산시 1곳이 포함돼 있어 구분이 부정확 | `hero_facts`에 `rest_daegu_t1`(23)·`outside_t1`(1)·`outside_names`(경산시) 추가 → "나머지 대구 7개 구·군(23곳)과 대구 밖 경산시 1곳을 다 합쳐도 33.3%" |
| 1-4 | 지도 절 문구 "핀 89개 중 위치를 확인한 72곳을 꽂았습니다" — 지도 안에 실제로 꽂힌 핀은 70곳(군위·경산 2곳은 지도 밖 목록) | "1위 70곳(위치 확인 72곳 중 지도 안 70곳, 지도 밖 군위·경산 2곳은 아래 목록)"으로 수정, SVG `aria-label`도 70곳으로 |
| 1-5 | 예선 기준 "화면에 출처: GenRank.com" — 헤더가 "출처 GenRank.com 지역 지수"(콜론 없음), 푸터는 별도 문구 | 헤더 `출처: GenRank.com 지역 지수`, 푸터 `출처: GenRank.com (지역 지수 API·공개 페이지, 측정 주 …)`로 정확 문구 노출. 테스트 `test_source_attribution_visible_everywhere` |

결과: `pytest` 20 passed.

---

## 2차 — 검색 노출·OG·고유 URL·딥링크

점검: 150개 동 페이지·별칭·업종 페이지의 title/description/canonical/og:image, og:image 파일 실존, sitemap 전 URL 200,
업종(카테고리) 고유 주소 유무, 내부 링크, 제목 계층.

| # | 발견 | 수정 |
|---|---|---|
| 2-1 | 동 페이지 150개 중 117개(1위 0곳 동)가 기본 OG 이미지를 씀 — “페이지마다 그 내용에 맞는 og:image” 기준 약함 | `generate_og.py` 확장: **모든 동 150 + 별칭 5 + 업종 89 + 기본 1 = 245장** 생성. 0곳 동은 도장 `0`과 “가까운 1위” 표기, 제목은 세리프체(Noto Serif CJK KR). 첫 생성에서 (a) 제목이 sans로 떨어지던 버그, (b) 0곳 도장 라벨 넘침, (c) 보조문구가 도장과 겹치는 폭 계산을 고쳐 다시 생성. `test_every_page_has_own_existing_og_image` 추가 |
| 2-2 | **업종(카테고리) 페이지가 없었음** — “브랜드, 카테고리, 질문마다 따로 열리는 주소”(3점) 중 카테고리 부분 공백 | `/c`(그룹별 89개 업종 목록) · `/c/<key>`(89장) 추가: 대구 1~3위(점수·주소·동·위치 미확인 표시) + **수성구에서 따로 물은 같은 업종 1~3위** + 1위가 있는 동 칩 + 같은 분야 다른 업종. 동 페이지·패널의 업종 이름에서 `/c/<key>` 내부 링크. `test_category_pages` 추가 |
| 2-3 | sitemap이 153 URL로 별칭 5개·업종 89개 누락(README의 “158 URL”과도 불일치) | sitemap을 **248 URL**(홈·동별·업종별·데이터 4 + 동 150 + 별칭 5 + 업종 89)로 확장, 전 URL 200 확인. `test_sitemap_covers_dongs_aliases_and_categories` 추가 |
| 2-4 | 상단 메뉴에 업종별 경로 없음 | 헤더 `지도 · 동별로 · 업종별 · 데이터·출처`, 푸터 `업종별 1~3위` 링크 추가(320px에서 2px 넘침 → 3차에서 해결) |
| 2-5 | 동 페이지 제목 계층 h2 → h4 건너뜀 | dp-h를 h3로 수정 |

결과: `pytest` 23 passed.

---

## 3차 — 모바일 UX·첫 화면·상태 3종·접근성

점검: 390×844·320×700 실측(넘침·터치·첫 화면), JS 끔 상태, 로딩·오류·빈 결과, 동 선택 후 문구·제목·뒤로가기, 재방문 장치.

| # | 발견 | 수정 |
|---|---|---|
| 3-1 | 첫 화면(390×844)에서 지도가 접힘선 아래(맵 상단 약 800px) — 핀 꽂히는 장면이 스크롤해야 보임. “설명을 읽지 않고도 첫 화면에서 바로 쓰고”(사용자와 문제 5점)에 불리 | 히어로(제목+한 줄 설명) **바로 아래에 지도** 배치, `66.7%가 중구·수성구` 한 줄 통계를 지도 제목 아래에, 사실 3개는 지도 아래 “이 서비스가 아니면 모를 숫자 셋”으로 이동. 390×844 실측: 지도 상단 548px, 첫 화면 가시 영역 265px(지도 대부분 보임) |
| 3-2 | `두산동` 칩만 `<button>`이라 JS가 꺼지면 아무 일도 하지 않음 | 모든 칩을 `<a href="/dong/<동>">`로 (JS는 preventDefault로 동 전환). JS 끔 상태에서 클릭 → `/dong/두산동` 이동 확인 |
| 3-3 | 동 선택 후 패널 머리말이 “내 동네 미리보기 · 동을 누르면…” 그대로, `document.title`도 안 바뀜 | “선택한 동네 · 범어3동 기준입니다”로 갱신, 제목 `범어3동에서 AI가 부른 1위: 5곳 | 대구 89, 핀 꽂기`로 갱신 |
| 3-4 | “다시 찾아올 이유”(사용자와 문제 5점)와 “결과를 보고 바로 할 일”(핵심 기능 5점) 장치가 약함 | ① `이 동 결과 복사`(클립보드 요약+출처) ② `매주 월요일 아침 알림(.ics)` — `/dong/<동>/remind.ics` 주간 반복 일정(다음 월요일 08:00 KST, 8회) ③ `지난번 본 동` 칩(localStorage로 마지막 선택 동 기억해 재방문 시 맨 앞에) ④ 패널·동 페이지에 동일 버튼 |
| 3-5 | .ics 응답이 한글 동 이름을 `Content-Disposition: filename="…"`에 넣어 **실서버에서 latin-1 인코딩 오류(요청 30초 타임아웃)**, `Content-Type` charset 중복 | ASCII `filename` + RFC 5987 `filename*=UTF-8''…`로 수정, `mimetype="text/calendar"`. 실서버 curl 200·794바이트 확인, `test_dong_remind_ics` 추가 |
| 3-6 | 320px에서 `/about`이 **256px 가로 넘침**(실측 표 min-width 560px) | 표를 `.table-scroll`(overflow-x:auto, tabindex=0)로 감쌈 → 320px 넘침 0 |
| 3-7 | 작은 글씨 `--muted #7a7264` 대비 4.26:1로 WCAG AA(4.5) 미달 | `#6a6254`(5.4:1)로 조정 |
| 3-8 | 150개 동 목록 링크 터치 높이 36px | 44px로 |
| 3-9 | 메뉴가 4개가 되며 390px에서 “지 도 / 동별 로” 글자 줄바꿈, 320px에서 2px 넘침 | `.nav a{white-space:nowrap}`, 폰트·패딩 조정(360px 미만 별도) → 390·320 한 줄, 넘침 0 |

결과: `pytest` 24 passed, `ui_check.py` 넘침 0·첫 화면 지도 265px·칩 앵커 true·복사 “복사했습니다”·.ics 200·최근 동 칩 표시.

---

## 4차 — 심사 기준 8항목 정밀·문서·데이터 새 쓰임

점검: 독창성/데이터 새 쓰임/사용자와 문제/핵심 기능/디자인/검색/GenRank 연결/안정성 문구와 근거, README·about의 수치·API 경로·갱신 절차, 상투어·개인정보·키 흔적.

| # | 발견 | 수정 |
|---|---|---|
| 4-1 | 주간 갱신 스크립트가 `build_snapshot.py`와 **이어지지 않음**: 출력 파일명 `_api.tsv` ≠ 입력 `_2026-53.tsv`, `WEEK` 하드코딩, 문서의 `/questions/results` 묶음·`cells_4w` 미사용 → “새 주 측정이 나오면 다시 읽어 갱신”(GenRank 연결 2점) 근거가 약함 | `fetch_genrank_api.py`를 문서 v2.13.1 기준으로 재작성: `/runs`(완료된 최신 주)→`week_start`→주차 라벨 계산, `/regions`·`/categories`, `{leaf}--{region}` slug로 `/questions/results` 50개씩 묶음, 누락 slug는 `/categories/{key}/questions`→`/questions/{slug}/results` 보완, `cells_4w`×`models.weight` 점수, `genrank_{slug}_{YYYY-WW}.tsv` 출력 + `last_fetch.json`. `build_snapshot.py`는 최신 주차 자동 감지(`--week`), `meta.collected_via`·`api_endpoints` 추가. `scripts/weekly_refresh.sh` 추가. 가짜 API 응답 테스트 `tests/test_fetch_script.py` 2개 |
| 4-2 | 스냅샷이 원시 TSV에서 재현되는지 미확인 | `build_snapshot.py` 재실행 → stats·pins·dongs·regions·stations 완전 동일(meta만 수집 문구 추가). 파이프라인 재현성 확인 |
| 4-3 | README 수치·구조가 2~3차 변경(업종 페이지, OG 245장, sitemap 248, 테스트 수)과 불일치, 주간 갱신 절차 없음 | README 전면 갱신: 배포 주소, 1분 실행, 실측 표, API 9개 경로·호출 예산(6~10 요청)·점수 계산식, 주간 갱신 절차, 화면·기능(재방문 장치 포함), 배포 안정성(ProxyFix), 구조, 검증 결과, 한계, AI 도구 범위 |
| 4-4 | `/about` 수집 경위가 정적 문구, API 경로가 새 스크립트와 불일치 | 수집 경위를 `meta.collection`으로 일원화(API 수집 시 자동 변경), API 경로 9개·갱신 명령·업종 페이지 링크 추가 |
| 4-5 | 푸터에 스냅샷 시각이 ISO 원문(`2026-12-30T13:06:49+09:00`) | `2026-12-30 13:06`으로 정리 |
| 4-6 | 상투어·개인정보·API 키 흔적 점검 | `한눈에·AI 기반·인사이트·스마트한` 0건, 실명·소속·계정·API 키 접두사 0건(`tests` 자동 검사 포함) |

결과: `pytest` 26 passed.

---

## 5차 — 최종 회귀·라이브 검증 (재검수)

점검: 전체 `pytest`, Playwright 390·320px 전 페이지 유형, 정적 폴백 export, 렌더링 녹화 프레임 눈 검토, GitHub push·Render 배포 후 라이브 전 경로.

| # | 발견 | 수정 |
|---|---|---|
| 5-1 | `test_snapshot_contains_no_api_key` 실패 — 4차에서 `docs/review-log.md`에 API 키 접두사 문자열을 그대로 적어 자체 검사에 걸림 | 문구를 “API 키 접두사”로 바꿔 재통과(테스트는 그대로) |
| 5-2 | 영상 녹화 프레임 검토 중, 동을 바꿔도 이전 동 핀의 상세 카드가 패널에 남아 있음(예: 두산동 핀 상세 → 범어3동 선택 뒤에도 테라스 수성 카드) | `applyView()`에서 동 변경 시 `#pin-detail` 닫기 → 재녹화로 확인 |
| 5-3 | 320px `/about` 가로 넘침(3차 수정분)이 실제 브라우저에서 0인지 미확인 | `ui_check.py`에 320px `/about`·`/c`·`/c/<key>`·`/dong/<동>` 넘침 항목 추가 → 모두 0px |
| 5-4 | 배포 후 라이브 주소 검증 | Render Web Service `genrank-daegu-pins`(srv-dcq8c75g1s2s73fgngog) 생성·Live. `/`, `/healthz`, `/robots.txt`, `/sitemap.xml`, `/about`, `/dong`, `/c`, `/c/places-cafes`, `/dong/범어3동`, `/dong/봉덕1동`, `/dong/두산동`, `/dong/대명동`, `/api/dong/두산동.json`, `/dong/두산동/remind.ics`, `og:image` 3종 = 전부 200, `/no-such-page` = 404, canonical·og:image·sitemap 모두 https, healthz `{"ok":true,"pins":89,"week":"2026-53 주"}`, 라이브 Playwright 핀 70·범어3동 도장 5·넘침 0·콘솔 오류 0 |
| 5-5 | 최종 회귀 | `pytest` **26 passed**, `ui_check.py` 전 항목 통과(넘침 0·지도 첫 화면 265px·로딩/오류/빈 결과·복사·.ics 200·최근 동 칩·업종 89링크·320px 4개 페이지 0px), `export_static.py` 248페이지 |

**5차 결함: 0건.**
