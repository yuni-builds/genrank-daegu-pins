# 대구 89, 핀 꽂기 — AI가 아는 대구는 수성구뿐

> **한 줄**: 대구에서 “동네 미용실·치과·동물병원 어디 가지?” 하고 AI에게 묻기 직전, GenRank 지역 지수(2026-53 주)에서 **대구 89개 업종 1위 89곳**을 지도에 핀으로 꽂아 보여 주고, 동을 누르면 **“이 동에서 AI가 부른 1위: N곳” 도장**이 찍히는 웹앱.

- **배포 주소**: https://genrank-daegu-pins.onrender.com （로컬: `python3 run.py` → http://127.0.0.1:5000）
- **무엇을 하는가**: ① 첫 화면에서 대구 지도에 1위 핀 70곳이 차례로 꽂히고(지도 밖 군위·경산 2곳은 목록), ② 칩이나 150개 행정동 목록에서 동을 누르면 그 동의 핀만 남으면서 도장이 찍히고, ③ 그 동의 1위 목록 · 가장 가까운 AI 1위 5곳 · 자주 묻는 다섯 업종(미용실·치과·동물병원·카페·필라테스) · 가까운 도시철도 역을 보여 줍니다. ④ 업종별 페이지(`/c/<업종>`, 89장)와 동별 페이지(`/dong/<동>`, 150장+별칭 5장)가 각각 고유 주소로 열립니다.
- **왜 지도 대시보드가 아니라 ‘동네 도장’인가**: 순위를 다시 그리는 표·지도가 아니라, **내가 이사 갈 동(두산동)이나 우리 동에 AI가 부른 1위가 몇 곳인지 도장으로 찍는** 도구입니다. 남구 봉덕1동은 **0곳**, 두산동은 **2곳**, 범어3동은 **5곳** — 같은 대구 안에서도 AI가 부르는 곳은 극단적으로 갈립니다. 위치는 공공데이터(상가업소정보 등)로 맞춘 곳만 세어 “위치 확인 72곳 중 48곳(66.7%)이 중구·수성구”처럼 분모를 공개합니다.
- **사용자·순간**: 대구에 살거나 2월에 수성구 두산동으로 이사 가는 사람이 “이사 가면 미용실·치과·동물병원 AI에게 물어보자” 하며 동네를 고르기 전, 그리고 이사 첫 주에 우리 동네를 다시 확인할 때.
- 스택: Flask(서버 렌더링 HTML) + 바닐라 JS + 인라인 SVG 지도. **런타임 외부 호출 0회** (모든 데이터는 `data/snapshot.json` 스냅샷).
- 측정 주: **2026-53 주** · 출처: [GenRank.com 대구 지역 지수](https://www.genrank.com/ko-kr/r/daegu) · [수성구 지역 지수](https://www.genrank.com/ko-kr/r/daegu-suseong)
- 이 저장소의 코드·문서·데이터에는 사용자 실명·소속을 넣지 않았습니다(테스트 `test_no_personal_identifiers_in_project`가 확인).

---

## 1. 1분 실행법

```bash
cd genrank-daegu-pins
python3 -m pip install -r requirements.txt
python3 run.py                 # http://127.0.0.1:5000
python3 -m pytest -q           # 26 tests
```

- 데이터 다시 만들기(원시 수집 파일 → 스냅샷): `python3 scripts/build_snapshot.py` (가장 최근 `data/raw/genrank_daegu_<YYYY-WW>.tsv` 자동 감지, `--week 2026-53`로 지정 가능)
- OG 이미지 다시 만들기(Pillow, 빌드 시점만): `python3 scripts/generate_og.py` → 245장(기본 1 + 동 155 + 업종 89)
- 정적 SSR 폴백 내보내기(서버 없이 호스팅): `python3 scripts/export_static.py` → `dist/` (HTML 248장 + `/api/dong/*.json` + static)
- **주간 갱신(API 한도 회복 후)**: `GENRANK_API_KEY=... bash scripts/weekly_refresh.sh` — GenRank API v2로 새 측정 주 수집 → 스냅샷 → OG → 테스트 → 정적 폴백
- UI 자동 점검(Playwright, 390·320px): 서버를 켠 뒤 `python3 scripts/ui_check.py` (결과 `docs/ui_check.json`, 스크린샷 `docs/screenshots/`)

프로덕션 실행:

```bash
gunicorn --preload --workers 1 --threads 4 --timeout 30 --bind 0.0.0.0:$PORT run:app
```

---

## 2. 이 서비스 아니면 모를 실측 숫자 (2026-53 주)

주소·좌표를 공개 데이터로 **매칭해 확인한 곳만** 분모에 넣었습니다(추측 좌표 없음).

| 구분 | 전체 | 위치 확인 | 중구 | 수성구 | 중구+수성구 | 남구 | 서구 |
|---|---|---|---|---|---|---|---|
| 대구 89개 업종 **1위** | 89곳 | **72곳** | 25곳 (34.7%) | 23곳 (31.9%) | **48곳 (66.7%)** | 2곳 (2.8%) | 3곳 (4.2%) |
| 대구 89개 업종 **1~3위** | 267곳 | **186곳** | 63곳 (33.9%) | 63곳 (33.9%) | **126곳 (67.7%)** | 4곳 (2.2%) | 4곳 (2.2%) |
| 수성구 35개 업종 **1위** | 35곳 | **34곳** | — | 34곳 (100%) | — | — | — |

1. **AI가 대구에서 1위로 부른 72곳 중 48곳(66.7%)이 중구·수성구 두 곳에 몰려 있습니다.** 나머지 대구 7개 구·군(23곳)과 대구 밖 경산시 1곳을 다 합쳐도 33.3%입니다. 1~3위(186곳)로 넓혀도 중구 63 + 수성구 63 = 67.7%입니다.
   - 대구 1위 구별: 중구 25 · 수성구 23 · 달서구 7 · 동구 5 · 북구 5 · 서구 3 · 남구 2 · 군위군 1 · 경산시 1(대구 밖)
   - 동별 상위: **삼덕동 10 · 성내1동 10 · 범어3동 5 · 범어2동 4 · 성내2동 4 · 신천4동 3 · 만촌1동 3** — 1위 72곳 중 20곳이 중구 두 동(삼덕동·성내1동)에 있습니다.
2. **대구 89개 업종 중 수성구에서 따로 묻는 업종은 35개(39.3%)뿐인데, 수성구 1위 34곳은 100% 수성구 안에 있습니다.** 가장 많은 동은 범어3동(7곳)입니다.
3. **남구(대명·봉덕)에는 대구 89개 업종 1위가 2곳뿐이고, 둘 다 대명3동(한영한마음아동병원·대구예스병원)입니다.** 봉덕1~3동·이천동 등 나머지 남구 동에는 위치를 확인한 1위가 0곳입니다(예: 봉덕1동 0곳).
4. **이사 갈 동네 두산동에는 대구 89개 업종 1위가 2곳** — 테라스 수성(돌잔치 및 연회장, 30.5) · 골프존파크 뉴욕뉴욕(골프연습장 및 스크린골프, 52.4). 여기서 가장 가까운 1위는 노무법인 L&B(지산1동, 도보 3분)이고, 가까운 역은 수성못역(3호선) 약 245m입니다.
5. 위치를 확인하지 못한 1위는 **17곳**이며 지도에 꽂지 않았습니다(첫 화면 아래 목록·`/about`에 공개).

모든 수치 옆에는 해당 GenRank 원문 링크(`/ko-kr/r/daegu`, `/ko-kr/r/daegu-suseong`, `/ko-kr/c/.../r/...`, `/ko-kr/e/...`)와 측정 주(`2026-53 주`)가 붙습니다. 화면 본문에 `출처: GenRank.com`을 상단·하단에 표시합니다.

---

## 3. GenRank.com API v2 엔드포인트 목록

이번 스냅샷(2026-53 주)은 **API 일일 한도 소진**(2026-12-30, `GET /api/v2/runs` → HTTP 429 `QUOTA_EXCEEDED`, `x-quota-remaining: 0`, 00:00 KST 초기화) 상태여서, 공개 HTML 지역 페이지 두 장(`/ko-kr/r/daegu`, `/ko-kr/r/daegu-suseong`)에서 2026-53 주의 업종 1~3위(업체명·점수·링크)를 옮겨 만들었습니다. **주간 자동 갱신 스크립트 `scripts/fetch_genrank_api.py`는 아래 v2 경로만으로 같은 TSV를 다시 만들도록 작성**했고(문서 v2.13.1 기준, `tests/test_fetch_script.py`가 응답 모양을 검증), 한도 회복 후 `scripts/weekly_refresh.sh`로 실행합니다.

| # | 메서드 · 경로 | 쓰임 |
|---|---|---|
| 1 | `GET /api/v2/runs?language=ko&scope=regional&weeks=4` | 완료된 최신 측정 주(`week_start`, 일요일 KST) 확인 |
| 2 | `GET /api/v2/regions?language=ko` | `daegu`·`daegu-suseong` region slug, 발행된 지역 업종 leaf 목록 |
| 3 | `GET /api/v2/categories?language=ko&limit=1000` | 업종 key → 한글 이름·그룹(최상위 parent) |
| 4 | `GET /api/v2/questions/results?language=ko&slugs={leaf--region,…}` | 지역 질문 묶음 결과(최대 50개씩): `responses`·`cells_4w`(모델별 mentions/trials/mean_rank)·`models[].weight` |
| 5 | `GET /api/v2/categories/{key}/questions?language=ko&region_id={slug}` | 발행된 지역 질문 slug 보완 확인 |
| 6 | `GET /api/v2/questions/{slug}/results?language=ko&region_id={slug}&week={week_start}` | 질문 하나 결과(보완용) |
| 7 | `GET /api/v2/entities/search?q={name}&language=ko&region_id={slug}` | 업체 확인(공공데이터 매칭 보조) |
| 8 | `GET /api/v2/entities/{id}/overview?language=ko` | 업체 상세·지역 순위 확인 |
| 9 | `GET /api/v2/models?language=ko&scope=regional` | 지역 패널 가중치 |

> 호출 예산: 새 측정 주 1회 갱신에 runs·regions·categories 3회 + 질문 묶음 3회(89+35=124 질문) ≈ **6~10회의 HTTP 요청**(질문 수 기준 124회 과금) — 일일 1,000회·월 10,000회 한도 안입니다.
> API 키는 환경변수 `GENRANK_API_KEY`로만 받습니다(저장소·화면·로그에 0, 테스트 `test_snapshot_contains_no_api_key`가 확인).
> 점수 계산: `cells_4w.cells`의 `(mentions/trials) × (7 − mean_rank)`에 `models[].weight`를 곱해 합산하고 합계 대비 비율(%)로 표시합니다. GenRank.com 화면의 점수는 비공개 가중 합이라 이 값은 근사치입니다.

**주간 갱신 절차** (매주 월요일 아침, 일요일 00:00 KST에 새 측정 주 시작):

```bash
GENRANK_API_KEY=... bash scripts/weekly_refresh.sh
# = fetch_genrank_api.py → build_snapshot.py → generate_og.py → pytest → export_static.py
```

`last_fetch.json`(수집 시각·엔드포인트)이 생기면 스냅샷 `meta.collection`·`/about`의 수집 경위도 API 수집으로 바뀝니다.

---

## 4. 주소·좌표 데이터 출처 (모두 무료 공개, 약관·robots 확인)

| 데이터 | 기준일 | data.go.kr ID | 용도 |
|---|---|---|---|
| 소상공인시장진흥공단_상가(상권)정보 (대구 116,628건) | 2026-09-30 | 15083033 | 상호·도로명주소·행정동·좌표 (상업 업종 전반) |
| 건강보험심사평가원_전국 병의원 및 약국 현황 | 2026-09 | 15051059 | 병의원·치과·한의원 명칭·주소·좌표 |
| 대구광역시교육청_학원 및 교습소 현황 | 2025-12-31 | 15016662 | 학원 주소 |
| 대구광역시_동물병원 현황 / 어린이집 현황 / 부동산 중개업소 현황 | 2026-05 / 2025-09 / 2026-09 | 15010715 / 15069119 / 15069124 | 주소 |
| 기관·업체 공개 홈페이지(수성구청·대구시 북구·대한변호사협회·대한법률구조공단·법무법인 대륜·시엘산후조리원·리틀포즈·골프장 3곳·캠핑장 등) | 2026-12-30 조회 | — | 도로명주소 |
| OpenStreetMap Overpass (대구 도시철도 역 좌표) | 2026-12-30 조회 | — | 1·2·3호선 역 위치 |

- **매칭 규칙**: 상호 정규화(띄어쓰기·기호 제거, `(주)`·법인명 접두사, 지점명 처리) → 정확 일치 → 부분 일치(비율 제한) → 핵심 토큰 일치. 업종 일치·수성구 지수 우선·괄호 안 지명 힌트로 후보 순위를 정하고, 애매한 건은 개별 확인했습니다.
- **행정동**: 상가정보의 `법정동→행정동` 다수 대응표로 통일. 좌표가 없는 공식 주소는 그 동의 중심 좌표로만 찍고 `precision: "dong"`으로 표시합니다.
- **매칭 결과**: 고유 장소명 342개 중 251개(73.4%) 확인. 대구 1위 72/89(80.9%), 대구 1~3위 186/267(69.7%), 수성구 1위 34/35(97.1%), 수성구 1~3위 92/105(87.6%).
- **수집 예의**: GenRank 공개 HTML은 지역 페이지 2장만 사람이 읽는 방식(브라우저)으로 열어 1~3위만 옮겼고, 전체 지수를 다시 배포하지 않습니다. 모든 수치에 GenRank.com 원문 링크를 답니다. `robots.txt`상 `Allow: /`(검색·인용·AI 입력 허용) 확인.

---

## 5. 화면·기능

- **첫 화면**: 제목·한 줄 설명 바로 아래에 대구 지도(SVG, 도시철도 1·2·3호선 포함)와 `66.7%` 한 줄 통계 — 1위 핀 70곳이 차례로 툭툭 꽂힘(지도 밖 군위·경산 2곳은 목록으로 안내). 390×844 첫 화면에서 지도 전체가 보입니다. 핀을 누르면 업종·점수·주소·GenRank 원문이 열림.
- **동 선택**: 칩(1위가 있는 동 10곳) 또는 “대구 150개 행정동 전체 보기”에서 동을 탭 → `/api/dong/<동>.json`을 불러와 로딩 표시 → 그 동 핀만 남기고 나머지는 흐려짐 + **도장 “이 동에서 AI가 부른 1위: N곳”** + 동 중심 표시 + 아래 패널(그 동 1위 목록 · 가장 가까운 1위 5곳 · 자주 묻는 5업종 · 가까운 역) 갱신. 주소는 `/dong/<동>`으로 바뀌고 문서 제목도 갱신(뒤로가기 지원).
- **JS 없이도 동작**: 모든 칩·목록은 `/dong/<동>` 고정 페이지 링크(앵커)이고, 그 페이지는 서버가 완전히 렌더링합니다.
- **업종별 페이지**: `/c`(그룹별 89개 업종 목록) · `/c/<key>`(그 업종 대구 1~3위 + 수성구에서 따로 물은 1~3위 + 1위가 있는 동 + 같은 분야 업종). 각 1~3위에 점수·주소·동·GenRank 원문 링크.
- **법정동 별칭**: `/dong/대명동`(대명1~11동) · `/dong/범어동` · `/dong/봉덕동` · `/dong/만촌동` · `/dong/수성동`은 행정동 묶음으로 보여 줍니다.
- **상태 3종**: 로딩(`#status-loading` “…의 핀을 옮기는 중…”), 오류(`#status-error` + 다시 시도 + 고정 페이지 링크), 빈 결과(“이 동에는 위치를 확인한 AI 1위가 없습니다” + 도장 0곳 + 가까운 1위 5곳).
- **1~3위 펼치기**: `1~3위까지 펼치기` 버튼으로 2~3위 111핀(작은 빈 원)을 추가 표시.
- **바로 할 일·다시 올 이유**: ① `이 동 결과 복사`(동 이름·1위 목록·가까운 1위·출처를 클립보드로) ② `매주 월요일 아침 알림(.ics)` — 새 측정 주를 월요일 08:00 KST에 확인하는 캘린더 일정 8회 반복(`/dong/<동>/remind.ics`) ③ `지난번 본 동` 칩 — 마지막으로 본 동을 기억해 다음 방문 때 칩 맨 앞에 보여 줌(localStorage) ④ 모든 장소·업종에 GenRank 원문 딥링크.
- **디자인**: 종이(`#f7f2e8`)·먹(`#1c1a17`)·인주 1색(`#a8342a`), 본문 대비 5.4:1 이상(작은 글씨 포함). 그라데이션·색 띠·이모지·카드 격자 없음. 320px·390px에서 가로 넘침 0, 터치 44px. `prefers-reduced-motion` 존중.
- **SSR·SEO**: 첫 HTML에 지도·핀·수치·목록 포함. 페이지별 `<title>`·`meta description`·`canonical`·`og:image`(페이지마다 고유 PNG 245장 — 동 155·업종 89·기본 1)·`robots.txt`·`sitemap.xml`(**248 URL**: 홈·동별·업종별·데이터 4 + 동 150 + 별칭 5 + 업종 89)·동별 `/dong/<동>`·업종별 `/c/<key>` 고유 URL.

---

## 6. 배포 안정성 (v3 500 탈락 대응)

- **런타임 외부 호출 없음**: 스냅샷 JSON(1.4MB)을 패키지에 넣고 부팅 시 1회 로드(`--preload`). GenRank API·지오코더가 죽어도 화면은 그대로 뜹니다.
- **500을 내지 않음**: 모든 view와 `errorhandler(Exception)`이 스냅샷 폴백 화면(HTTP 200)으로 응답하고, 스냅샷 파일 자체가 없거나 깨져도 최소 HTML을 200으로 돌려줍니다(테스트 `test_missing_snapshot_never_500`, `test_corrupt_snapshot_never_500`). 없는 동·업종은 404 안내 페이지, 지원하지 않는 메서드는 405(500 아님).
- **HTTPS 프록시 인식**: `ProxyFix` + `SITE_URL`/`RENDER_EXTERNAL_URL`로 Render 뒤에서도 canonical·`og:image`·sitemap이 `https://…` 공개 주소를 씁니다(테스트 `test_proxy_https_base_url_and_405`).
- **콜드 스타트 대비**: ① `render.yaml` + `Procfile`(gunicorn `--preload`, workers 1, threads 4) + `/healthz`. ② Render 무료 서버가 잠들거나 불안정하면 **정적 SSR 폴백** `dist/`(HTML 248장 + `/api/dong/*.json` 정적 파일 + static)를 Cloudflare Pages·GitHub Pages 등 콜드 스타트 없는 정적 호스트에 그대로 올려 쓸 수 있습니다(`python3 scripts/export_static.py`). 정적 호스팅에서도 동 전환(JSON fetch)·오류 상태·고정 페이지가 동작합니다.
- **헬스체크**: `GET /healthz` → `{"ok": true, "week": "2026-53 주", "pins": 89}` (실패해도 200).
- 권장: 배포 직후와 제출 직전 `/`·`/dong/두산동`·`/c/places-cafes`·`/healthz`를 한 번씩 열어 워밍업.

---

## 7. 프로젝트 구조

```
genrank-daegu-pins/
├─ run.py · Procfile · render.yaml · requirements.txt
├─ genrank_daegu/
│  ├─ app.py          # 라우트(/, /dong, /dong/<동>, /dong/<동>/remind.ics, /c, /c/<key>, /about, /api/dong/<동>.json, /api/dongs.json, /healthz, robots, sitemap)
│  ├─ data.py         # 스냅샷 로드·투영·동 뷰·업종 뷰·핵심 수치
│  ├─ templates/      # base, index, dong, dongs, categories, category, about, error
│  └─ static/         # style.css, app.js, og/ (PNG 245장: 기본+dong 155+cat 89)
├─ data/
│  ├─ snapshot.json   # 앱이 읽는 유일한 데이터 (생성물)
│  └─ raw/            # 증거 원본: GenRank 2026-53 TSV 2장, places_resolved.json, dongs/districts, osm_stations
├─ scripts/
│  ├─ build_snapshot.py     # raw → snapshot.json (최신 주차 자동 감지)
│  ├─ fetch_genrank_api.py  # 주간 갱신(API v2, §3 경로) + last_fetch.json
│  ├─ weekly_refresh.sh     # 수집 → 스냅샷 → OG → 테스트 → 정적 폴백
│  ├─ generate_og.py        # OG PNG 245장 생성(Pillow)
│  ├─ export_static.py      # dist/ 정적 SSR 내보내기 (248 HTML)
│  └─ ui_check.py           # Playwright 320/390px·상태·상호작용 자동 점검
├─ tests/             # test_app.py (24) + test_fetch_script.py (2) = 26 tests
└─ docs/              # screenshots/, ui_check.json, review-log.md (5회 검수 기록)
```

---

## 8. 검증 결과 (2026-12-30)

- `python3 -m pytest -q` → **26 passed**
- `scripts/ui_check.py` (Playwright, 390×844 · 320×700, `reduced_motion`):
  - 가로 넘침 `0px` (390·320, 홈·업종 목록·업종·동 페이지), SSR 핀 70개, 콘솔 오류 0(의도적으로 차단한 오류 테스트 1건 제외)
  - 첫 화면(390×844) 지도 가시 영역 265px — 스크롤 전에 지도 대부분이 보임
  - 범어3동 탭 → 도장 `5`, 흐려진 핀 65, URL `/dong/범어3동`, 제목 갱신, 패널 문구 “선택한 동네 · 범어3동 기준입니다”
  - 로딩 문구 표시 · API 차단 시 오류 상태 표시 · 봉덕1동(0곳) 빈 결과 표시 · 1~3위 펼치기 111핀 · 핀 상세 열림
  - 결과 복사 → “복사했습니다” · `.ics` 200(`text/calendar`) · 재방문 시 “지난번 본 동 · 봉덕1동” 칩 · 업종 목록 89링크
  - 결과: `docs/ui_check.json`, 스크린샷 `docs/screenshots/`
- JS 끔 상태에서 `두산동` 칩 클릭 → `/dong/두산동` 고정 페이지로 이동 확인.
- 수집·매칭: GenRank 89업종 267항목(대구) + 35업종 105항목(수성구) = 372항목 / 고유 장소명 342개, 251개 주소·동·좌표 확인(73.4%).
- 5회 교차 검수(2026-12-30): 회차별 발견·수정은 `docs/review-log.md`. 5차 검수에서 결함 0건.
- **라이브 검증 (Render, https://genrank-daegu-pins.onrender.com)**: `/`·`/healthz`·`/robots.txt`·`/sitemap.xml`·`/about`·`/dong`·`/c`·`/c/places-cafes`·`/dong/범어3동`·`/dong/봉덕1동`·`/dong/두산동`·`/dong/대명동`·`/api/dong/두산동.json`·`/dong/두산동/remind.ics`·`og:image` PNG 3종 모두 HTTP 200, 없는 주소 404. canonical·`og:image`·sitemap 248 URL 전부 `https://` 공개 주소. 라이브 Playwright(390×844): 핀 70·가로 넘침 0·범어3동 탭 → 도장 5·콘솔 오류 0.

## 9. 한계

- 위치 미확인 17곳(1위 기준): 온라인 플랫폼(김과외), 다지점 브랜드의 대표 지점, 공개 데이터에 없는 소규모 업체(에어컨·배관·줄눈·방역·타투 등) — 추측으로 좌표를 만들지 않았습니다.
- 지점이 여러 개인 동명 업체(크린토피아)는 어느 지점을 AI가 불렀는지 알 수 없어 제외했습니다.
- 도보 시간은 직선거리 × 1.3 ÷ 분당 80m 어림값. 좌표가 없는 공식 주소는 동 중심 좌표(`precision: dong`)입니다.
- ‘대구 89개 업종’과 ‘수성구 35개 업종’은 질문이 달라 합쳐 세지 않았습니다.
- 이번 스냅샷은 API 한도 소진으로 공개 HTML에서 옮겼고, 주간 갱신 스크립트(API v2)는 한도 회복 후 첫 실행으로 실측 검증할 예정입니다(응답 모양은 테스트로 검증).
- AI가 추천한 순위는 품질·판매 순위가 아니며 측정 주마다 달라집니다.

## 10. AI 도구 사용 범위

- 코드·문서 작성과 데이터 가공(수집 TSV 파싱, 공공데이터 매칭 스크립트, 테스트, OG 이미지 생성)에 AI 도구를 사용했습니다. 장소 설명·리뷰 등 생성 콘텐츠는 없으며, 모든 수치는 GenRank.com 2026-53 주 원문과 공개 데이터에서 그대로 가져왔습니다.
