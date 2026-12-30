#!/usr/bin/env python3
"""GenRank API v2 주간 수집기 — 지역 지수(대구·수성구) 1~3위를 API 응답으로 다시 만든다.

배경: 이 저장소의 첫 스냅샷(2026-53 주)은 2026-12-30에 API 일일 한도(1,000회/일)가
이미 소진된 상태(HTTP 429 QUOTA_EXCEEDED, 남은 호출 0)여서 공개 HTML 지역 페이지
두 장(/ko-kr/r/daegu, /ko-kr/r/daegu-suseong)에서 같은 2026-53 주 값을 옮겼다.
이 스크립트는 한도가 회복된 뒤(매주 일요일 00:00 KST 새 측정 주 시작, 00:00 KST 초기화)
같은 TSV를 **API v2 응답만으로** 다시 만들기 위한 것이며, 문서 v2.13.1 기준으로 작성했다.

사용한 GenRank API v2 엔드포인트(모두 GET, Authorization: Bearer $GENRANK_API_KEY):
  1. /api/v2/runs?language=ko&scope=regional&weeks=4      → 완료된 최신 측정 주(week_start, 일요일 KST)
  2. /api/v2/regions?language=ko                           → daegu·daegu-suseong slug, 발행된 업종 leaf 목록
  3. /api/v2/categories?language=ko&limit=1000             → 업종 key → name_ko, parent_key(그룹 이름 계산)
  4. /api/v2/questions/results?language=ko&slugs=…         → 지역 질문 결과 묶음(최대 50개씩): responses·cells_4w·models
     (질문 slug는 `{leaf}--{region}` — 문서 'Regional index' 절. 빠진 slug는 아래 5·6번으로 보완)
  5. /api/v2/categories/{key}/questions?language=ko&region_id={slug} → 발행된 질문 slug 확인(보완용)
  6. /api/v2/questions/{slug}/results?language=ko&region_id={slug}&week={week_start} → 질문 하나 결과(보완용)

점수 계산: cells_4w.cells(모델별 4주 셀)의 mentions/trials(포함률)와 mean_rank(평균 순위),
models[].weight(패널 가중치)를 써서 엔티티별 기여 = weight × (mentions/trials) × (7 − mean_rank)를
합산하고, 합계 대비 비율을 소수 1자리 점수(0~100)로 표시한다. (GenRank.com 화면의 점수는
비공개 가중 합이라 이 값은 근사치이며, TSV에는 계산식을 함께 남긴다.)

출력:
  data/raw/genrank_daegu_{YYYY-WW}.tsv · genrank_daegu-suseong_{YYYY-WW}.tsv
  data/raw/last_fetch.json  (주, API 경로, 수집 시각 — build_snapshot.py가 collection 문구에 씀)

사용:
  GENRANK_API_KEY=... python3 scripts/fetch_genrank_api.py            # 최신 완료 주 수집
  GENRANK_API_KEY=... python3 scripts/weekly_refresh.sh               # 수집 → 스냅샷 → OG → 테스트
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("GENRANK_API_BASE", "https://www.genrank.com/api/v2")
KEY = os.environ.get("GENRANK_API_KEY", "")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
REGIONS = {"daegu": "대구", "daegu-suseong": "수성구"}
KST = datetime.timezone(datetime.timedelta(hours=9))
MIN_INTERVAL = 2.2  # 분당 30회 제한(문서 x-ratelimit-limit: 30)을 넉넉히 지킨다
_last = [0.0]

ENDPOINTS = [
    "GET /api/v2/runs?language=ko&scope=regional&weeks=4",
    "GET /api/v2/regions?language=ko",
    "GET /api/v2/categories?language=ko&limit=1000",
    "GET /api/v2/questions/results?language=ko&slugs={leaf--region,…}",
    "GET /api/v2/categories/{key}/questions?language=ko&region_id={slug}",
    "GET /api/v2/questions/{slug}/results?language=ko&region_id={slug}&week={week_start}",
]


def get(path, **params):
    params.setdefault("language", "ko")
    url = API + path + "?" + urllib.parse.urlencode(params)
    wait = MIN_INTERVAL - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    _last[0] = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")[:400]
        raise SystemExit(f"GenRank API {e.code} on {path}: {body}")


def week_label(week_start: str) -> tuple[str, str]:
    """week_start(일요일 KST, YYYY-MM-DD) → ('2026-53', '2026-53 주').

    GenRank 주는 일요일에 시작해 토요일에 끝난다. 그 주의 월요일(week_start+1일)의
    ISO 주차를 이름으로 쓴다(2026-12-27 → 월요일 12-28 → ISO 2026-W53 = 화면의 '2026-53 주')."""
    d = datetime.date.fromisoformat(week_start) + datetime.timedelta(days=1)
    iso = d.isocalendar()
    tok = f"{iso.year}-{iso.week:02d}"
    return tok, f"{tok} 주"


def latest_completed_week():
    runs = get("/runs", scope="regional", weeks=4).get("runs", [])
    done = [r for r in runs if r.get("status") == "completed" and r.get("week_start")]
    if not done:
        raise SystemExit("완료된 지역 측정 주(scope=regional, status=completed)가 없습니다.")
    done.sort(key=lambda r: r["week_start"], reverse=True)
    return done[0]["week_start"]


def group_index(categories):
    """업종 key → (한글 이름, 최상위 그룹 이름, level). parent_key를 거슬러 최상위를 찾는다."""
    by_key = {c["key"]: c for c in categories}
    names, groups = {}, {}

    def top(c, depth=0):
        p = c.get("parent_key")
        if p and p in by_key and depth < 8 and by_key[p].get("level", 0) < c.get("level", 0):
            return top(by_key[p], depth + 1)
        return c

    for c in categories:
        names[c["key"]] = c.get("name_ko") or c.get("name_en") or c["key"]
        groups[c["key"]] = top(c).get("name_ko") or top(c).get("name_en") or "기타"
    return names, groups


def score_entities(res: dict) -> list[tuple[str, str, float]]:
    """질문 결과 응답 → [(entity_id, name, score 0~100)] 상위 3개.

    cells_4w.cells의 (mentions/trials)·(7−mean_rank)에 모델 가중치를 곱해 합산한다."""
    weights = {m.get("model_id"): (m.get("weight") or 1.0) for m in res.get("models", [])}
    cells = ((res.get("cells_4w") or {}).get("cells") or [])
    ents = {e["id"]: e for e in ((res.get("cells_4w") or {}).get("entities") or [])}
    raw: dict[str, float] = {}
    for cell in cells:
        eid = cell.get("entity_id")
        if not eid:
            continue
        trials = cell.get("trials") or 0
        mentions = cell.get("mentions") or 0
        mean_rank = cell.get("mean_rank")
        if not trials or not mentions or mean_rank is None:
            continue
        w = weights.get(cell.get("model_id"), 1.0)
        raw[eid] = raw.get(eid, 0.0) + w * (mentions / trials) * max(0.0, 7.0 - float(mean_rank))
    if not raw:
        # cells_4w가 비어 있으면 응답 원문의 entities(role=answer, rank)로 대신 센다
        for rsp in res.get("responses", []):
            for e in rsp.get("entities", []):
                if e.get("role") != "answer":
                    continue
                raw[e["id"]] = raw.get(e["id"], 0.0) + max(0.0, 7.0 - float(e.get("rank") or 6))
                ents.setdefault(e["id"], e)
    total = sum(raw.values()) or 1.0
    ranked = sorted(raw.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    out = []
    for eid, val in ranked:
        e = ents.get(eid, {})
        out.append((eid, e.get("name") or eid, round(val / total * 100, 1)))
    return out


def collect_region(slug: str, label: str, week_start: str, token: str, regions, names, groups, slug_to_result) -> str:
    region = next((r for r in regions if r.get("slug") == slug), None)
    if not region:
        raise SystemExit(f"region not found in /regions: {slug}")
    leaves = [lf for lf in region.get("leaves", []) if lf.get("published")]
    lines = ["URL\thttps://www.genrank.com/ko-kr/r/" + slug,
             "TITLE\t" + label + " 업종별 GenRank.com 순위",
             "H1\t" + label,
             "STATS\t[]"]
    cur_group = None
    for lf in leaves:
        key = lf["key"]
        res = slug_to_result.get(f"{key}--{slug}")
        if res is None:
            # slug 규칙으로 못 찾은 업종은 질문 목록에서 slug를 확인해 하나씩 읽는다
            qs = get(f"/categories/{key}/questions", region_id=slug).get("questions", [])
            qs = [q for q in qs if q.get("status", "active") == "active"] or qs
            if not qs:
                continue
            res = get(f"/questions/{qs[0]['slug']}/results", region_id=slug, week=week_start)
        ranked = score_entities(res)
        if not ranked:
            continue
        g = groups.get(key, "기타")
        if g != cur_group:
            lines.append(f"G\t{g}")
            cur_group = g
        lines.append(f"C\t{names.get(key, key)}\t/ko-kr/c/{key}/r/{slug}")
        for i, (eid, name, score) in enumerate(ranked, 1):
            slug_url = None
            for e in ((res.get("cells_4w") or {}).get("entities") or []):
                if e.get("id") == eid and e.get("slug"):
                    slug_url = e["slug"]
                    break
            lines.append(f"I\t{i}\t{name}\t{score}\t/ko-kr/e/{slug_url or eid}")
    out = os.path.join(RAW, f"genrank_{slug}_{token}.tsv")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out


def collect(week_start: str | None = None) -> dict:
    week_start = week_start or latest_completed_week()
    token, wlabel = week_label(week_start)
    regions = get("/regions").get("regions", [])
    categories = get("/categories", limit=1000).get("categories", [])
    names, groups = group_index(categories)

    # 질문 slug 규칙 `{leaf}--{region}`으로 묶음 결과를 최대 50개씩 읽는다
    slugs = []
    for slug in REGIONS:
        region = next((r for r in regions if r.get("slug") == slug), None) or {}
        slugs += [f"{lf['key']}--{slug}" for lf in region.get("leaves", []) if lf.get("published")]
    slug_to_result = {}
    for i in range(0, len(slugs), 50):
        chunk = slugs[i:i + 50]
        data = get("/questions/results", slugs=",".join(chunk))
        for r in data.get("results", []):
            q = r.get("question") or {}
            if q.get("slug"):
                slug_to_result[q["slug"]] = r

    files = []
    for slug, label in REGIONS.items():
        files.append(collect_region(slug, label, week_start, token, regions, names, groups, slug_to_result))

    meta = {
        "week_start": week_start, "week": wlabel, "source": "api",
        "fetched_at": datetime.datetime.now(KST).isoformat(timespec="seconds"),
        "endpoints": ENDPOINTS, "questions_returned": len(slug_to_result),
        "files": [os.path.basename(f) for f in files],
    }
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(RAW, "last_fetch.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not KEY:
        raise SystemExit("GENRANK_API_KEY 가 없습니다. (환경변수로만 넘겨 주세요 — 저장소에 쓰지 않습니다)")
    week_start = None
    if "--week-start" in argv:
        week_start = argv[argv.index("--week-start") + 1]
    collect(week_start)


if __name__ == "__main__":
    main()
