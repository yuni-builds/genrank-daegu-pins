#!/usr/bin/env python3
"""GenRank 지역 지수 스냅샷 빌더.

입력 (data/raw/)
  - genrank_daegu_2026-53.tsv          : /ko-kr/r/daegu 에서 수집한 89개 업종 × 1~3위
  - genrank_daegu-suseong_2026-53.tsv   : /ko-kr/r/daegu-suseong 에서 수집한 35개 업종 × 1~3위
  - places_resolved.json                : 공공데이터로 매칭한 장소(구·행정동·좌표·출처)
  - dongs_daegu.json / districts_daegu.json : 상가업소정보 좌표에서 계산한 동·구 중심점
  - osm_stations.json                   : OSM에서 받은 대구 도시철도 역 좌표

출력
  - data/snapshot.json  (앱이 읽는 유일한 데이터. 런타임에는 외부 호출 없음)
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "snapshot.json")

GENRANK_BASE = "https://www.genrank.com"
KST = timezone(timedelta(hours=9))


def detect_week_token():
    """data/raw/genrank_daegu_<YYYY-WW>.tsv 중 가장 최근 주차 토큰을 찾는다.

    (예: 2026-53). --week 인수·환경변수 GENRANK_WEEK로 직접 지정할 수도 있다."""
    forced = os.environ.get("GENRANK_WEEK")
    if forced:
        return forced.replace(" 주", "").strip()
    toks = []
    for fn in os.listdir(RAW):
        m = re.match(r"^genrank_daegu_(\d{4}-\d{2})\.tsv$", fn)
        if m:
            y, w = m.group(1).split("-")
            toks.append((int(y), int(w), m.group(1)))
    if not toks:
        raise SystemExit("data/raw/genrank_daegu_<YYYY-WW>.tsv 파일이 없습니다.")
    return sorted(toks)[-1][2]

# 도시철도 노선별 역 이름 (공식 역명 기준, OSM 노드 이름과 매칭)
LINE1 = ["설화명곡", "화원", "대곡", "진천", "월배", "상인", "월촌", "송현", "성당못", "대명",
         "안지랑", "현충로", "영대병원", "교대", "명덕", "반월당", "중앙로", "대구역",
         "칠성시장", "신천", "동대구역", "동구청", "아양교", "동촌", "해안", "방촌",
         "금강", "신기", "반야월", "각산", "안심", "대구한의대병원", "하양"]
LINE2 = ["문양", "다사", "대실", "구고", "강창", "계명대", "성서산업단지", "이곡", "용산",
         "죽전", "감삼", "두류", "내당", "반고개", "신남", "반월당", "경대병원", "대구은행",
         "범어", "수성구청", "만촌", "담티", "연호", "수성알파시티", "고산", "신매", "사월",
         "정평", "임당", "영남대"]
LINE3 = ["칠곡경대병원", "학정", "팔거", "동천", "칠곡운암", "구암", "태전", "매천", "매천시장",
         "팔달", "공단", "만평", "팔달시장", "원대", "북구청", "달성공원", "서문시장",
         "청라언덕", "신남", "남산", "명덕", "건들바위", "대봉교", "수성시장", "수성구민운동장",
         "어린이세상", "황금", "수성못", "지산", "범물", "용지"]
OSP_ALIAS = {"서부정류장": "성당못", "동대구": "동대구역", "대구": "대구역", "어린이회관": "어린이세상"}


def parse_tsv(path):
    """수집 TSV를 {meta, categories:[{group,name,href,items:[{rank,name,score,href}]}]} 로."""
    meta, cats, cur_group, cur_cat = {}, [], None, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            p = line.split("\t")
            if p[0] in ("URL", "TITLE", "H1", "STATS"):
                meta[p[0]] = p[1] if len(p) > 1 else ""
            elif p[0] == "G":
                cur_group = p[1].strip()
            elif p[0] == "C":
                cur_cat = {"group": cur_group, "name": p[1].strip(), "href": p[2] if len(p) > 2 else "", "items": []}
                cats.append(cur_cat)
            elif p[0] == "I" and cur_cat is not None:
                cur_cat["items"].append({
                    "rank": int(p[1]), "name": p[2].strip(),
                    "score": float(p[3]), "href": p[4] if len(p) > 4 else "",
                })
    return meta, cats


def group_clean(g):
    """'의료 서비스 15' -> ('의료 서비스', 15)"""
    m = re.match(r"^(.*?)\s+(\d+)$", g or "")
    return (m.group(1).strip(), int(m.group(2))) if m else ((g or "").strip(), None)


def url_of(path):
    if not path:
        return ""
    return GENRANK_BASE + quote(path, safe="/-_.~%")


def haversine_m(lat1, lng1, lat2, lng2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def walk_minutes(m):
    # 직선거리 × 1.3 (도로 우회) ÷ 분당 80m
    return max(1, int(round(m * 1.3 / 80.0)))


def load_stations():
    osm = json.load(open(os.path.join(RAW, "osm_stations.json"), encoding="utf-8"))
    lines = {1: LINE1, 2: LINE2, 3: LINE3}
    pos = {ln: {nm: i for i, nm in enumerate(names)} for ln, names in lines.items()}
    out, seen = [], set()
    for el in osm.get("elements", []):
        t = el.get("tags", {})
        name = (t.get("name") or "").strip()
        if not name:
            continue
        name = OSP_ALIAS.get(name, name)
        for ln, names in lines.items():
            if name in pos[ln] and (name, ln) not in seen:
                seen.add((name, ln))
                out.append({"name": name, "line": ln, "order": pos[ln][name],
                            "lat": round(el["lat"], 6), "lng": round(el["lon"], 6)})
    return sorted(out, key=lambda s: (s["line"], s["order"]))


def main():
    argv = sys.argv[1:]
    if "--week" in argv:
        os.environ["GENRANK_WEEK"] = argv[argv.index("--week") + 1]
    week_token = detect_week_token()
    WEEK = f"{week_token} 주"
    meta_d, cats_d = parse_tsv(os.path.join(RAW, f"genrank_daegu_{week_token}.tsv"))
    meta_s, cats_s = parse_tsv(os.path.join(RAW, f"genrank_daegu-suseong_{week_token}.tsv"))
    places = json.load(open(os.path.join(RAW, "places_resolved.json"), encoding="utf-8"))  # key: 장소명
    dongs = json.load(open(os.path.join(RAW, "dongs_daegu.json"), encoding="utf-8"))
    districts = json.load(open(os.path.join(RAW, "districts_daegu.json"), encoding="utf-8"))
    stations = load_stations()

    # ---- 지역별 카테고리/항목에 장소 정보 붙이기 ----
    regions = {}
    for slug, meta, cats, label, page in [
        ("daegu", meta_d, cats_d, "대구", "/ko-kr/r/daegu"),
        ("daegu-suseong", meta_s, cats_s, "수성구", "/ko-kr/r/daegu-suseong"),
    ]:
        seen_names = set()
        out_cats, groups = [], []
        for c in cats:
            gname, gcnt = group_clean(c["group"])
            if not groups or groups[-1]["name"] != gname:
                groups.append({"name": gname, "count": gcnt or 0})
            items = []
            for it in c["items"]:
                pl = places.get(it["name"], {"status": "unmatched"})
                pin = {
                    "rank": it["rank"], "name": it["name"], "score": it["score"],
                    "entity_href": it["href"], "entity_url": url_of(it["href"]),
                    "place": None,
                }
                if pl.get("status") == "matched":
                    pin["place"] = {
                        "district": pl.get("district"), "dong": pl.get("dong"), "dong_raw": pl.get("dong_raw"),
                        "address": pl.get("address"), "lat": pl.get("lat"), "lng": pl.get("lng"),
                        "precision": pl.get("precision"), "source": pl.get("source"),
                        "matched_name": pl.get("matched_name"), "note": pl.get("note") or "",
                    }
                    seen_names.add(it["name"])
                else:
                    pin["place_note"] = pl.get("note") or "위치 미확인"
                items.append(pin)
            out_cats.append({
                "name": c["name"], "group": gname,
                "key": (c["href"].split("/c/")[-1].split("/r/")[0] if "/c/" in c["href"] else ""),
                "href": c["href"], "url": url_of(c["href"]), "items": items,
            })
        regions[slug] = {
            "slug": slug, "label": label, "title": meta.get("TITLE", ""), "page_url": url_of(page),
            "category_count": len(out_cats), "groups": groups, "categories": out_cats,
        }

    # ---- 통계 ----
    def region_stats(slug):
        reg = regions[slug]
        top1_total = sum(1 for c in reg["categories"] if c["items"])
        top1 = [c["items"][0] for c in reg["categories"] if c["items"]]
        top3 = [it for c in reg["categories"] for it in c["items"]]
        t1m = [p for p in top1 if p["place"]]
        t3m = [p for p in top3 if p["place"]]
        def by_dist(lst):
            d = {}
            for p in lst:
                d[p["place"]["district"]] = d.get(p["place"]["district"], 0) + 1
            return [{"district": k, "count": v, "share": round(v / len(lst) * 100, 1)} for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))]
        def by_dong(lst):
            d = {}
            for p in lst:
                k = (p["place"]["district"], p["place"]["dong"])
                d[k] = d.get(k, 0) + 1
            return [{"district": k[0], "dong": k[1], "count": v} for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))]
        def days(lst):
            d = {}
            for p in lst:
                k = p["place"]["dong"]
                d[k] = d.get(k, 0) + 1
            return d
        return {
            "category_count": reg["category_count"],
            "top1_total": top1_total, "top1_matched": len(t1m),
            "top3_total": len(top3), "top3_matched": len(t3m),
            "top1_by_district": by_dist(t1m), "top3_by_district": by_dist(t3m),
            "top1_by_dong": by_dong(t1m), "top3_by_dong": by_dong(t3m),
            "top1_unmatched": [{"category": c["name"], "name": c["items"][0]["name"]} for c in reg["categories"] if c["items"] and not c["items"][0]["place"]],
        }

    stats = {"daegu": region_stats("daegu"), "daegu-suseong": region_stats("daegu-suseong")}

    # ---- 핀 목록 (대구 89개 업종 1위) ----
    daegu_top1_pins = []
    for c in regions["daegu"]["categories"]:
        if not c["items"]:
            continue
        it = c["items"][0]
        daegu_top1_pins.append({
            "id": f"d1-{c['key']}", "scope": "daegu", "rank": 1,
            "category": c["name"], "category_group": c["group"], "category_key": c["key"],
            "category_url": c["url"], "region_url": regions["daegu"]["page_url"],
            "name": it["name"], "score": it["score"], "entity_url": it["entity_url"], "entity_href": it["entity_href"],
            "place": it["place"], "place_note": it.get("place_note", ""),
        })
    # 1~3위 확장 핀 (위치 확인된 것만)
    daegu_top3_pins = []
    for c in regions["daegu"]["categories"]:
        for it in c["items"]:
            if not it["place"]:
                continue
            daegu_top3_pins.append({
                "id": f"d{it['rank']}-{c['key']}", "scope": "daegu", "rank": it["rank"],
                "category": c["name"], "category_group": c["group"], "category_key": c["key"],
                "category_url": c["url"], "region_url": regions["daegu"]["page_url"],
                "name": it["name"], "score": it["score"], "entity_url": it["entity_url"], "entity_href": it["entity_href"],
                "place": it["place"], "place_note": "",
            })
    suseong_top1_pins = []
    for c in regions["daegu-suseong"]["categories"]:
        if not c["items"]:
            continue
        it = c["items"][0]
        suseong_top1_pins.append({
            "id": f"s1-{c['key']}", "scope": "suseong", "rank": 1,
            "category": c["name"], "category_group": c["group"], "category_key": c["key"],
            "category_url": c["url"], "region_url": regions["daegu-suseong"]["page_url"],
            "name": it["name"], "score": it["score"], "entity_url": it["entity_url"], "entity_href": it["entity_href"],
            "place": it["place"], "place_note": it.get("place_note", ""),
        })

    # ---- 동 목록 + 동별 "가까운 AI 1위 5곳" + 도장 숫자 ----
    located_top1 = [p for p in daegu_top1_pins if p["place"] and p["place"].get("lat")]
    dong_rows = []
    for d in dongs:
        dist, dong = d["district"], d["dong"]
        own1 = [p for p in daegu_top1_pins if p["place"] and p["place"]["dong"] == dong and p["place"]["district"] == dist]
        own1_loc = [p for p in own1 if p["place"].get("lat")]
        # 가까운 1위 5곳 (자기 동 포함 전체에서 거리순)
        near = []
        for p in located_top1:
            m = haversine_m(d["lat"], d["lng"], p["place"]["lat"], p["place"]["lng"])
            near.append((m, p))
        near.sort(key=lambda x: x[0])
        near5 = []
        for m, p in near[:5]:
            st = min(stations, key=lambda s: haversine_m(p["place"]["lat"], p["place"]["lng"], s["lat"], s["lng"])) if stations else None
            near5.append({
                "category": p["category"], "name": p["name"], "score": p["score"],
                "entity_url": p["entity_url"], "category_url": p["category_url"],
                "dong": p["place"]["dong"], "district": p["place"]["district"],
                "distance_m": int(round(m)), "walk_min": walk_minutes(m),
                "from_here": p["place"]["dong"] == dong and p["place"]["district"] == dist,
            })
        # 관심 업종 5개(미용실·치과·동물병원·카페·필라테스) 각각 가장 가까운 AI 1위
        watch_cats = ["미용실", "치과", "동물병원", "카페 및 베이커리", "요가 및 필라테스 스튜디오"]
        watch5 = []
        for wc in watch_cats:
            cd = [p for p in located_top1 if p["category"] == wc]
            if not cd:
                continue
            best = min(cd, key=lambda p: haversine_m(d["lat"], d["lng"], p["place"]["lat"], p["place"]["lng"]))
            m = haversine_m(d["lat"], d["lng"], best["place"]["lat"], best["place"]["lng"])
            watch5.append({
                "category": wc, "name": best["name"], "score": best["score"],
                "entity_url": best["entity_url"], "category_url": best["category_url"],
                "dong": best["place"]["dong"], "district": best["place"]["district"],
                "address": best["place"]["address"],
                "distance_m": int(round(m)), "walk_min": walk_minutes(m),
            })
        # 가까운 지하철역
        st_near = sorted(stations, key=lambda s: haversine_m(d["lat"], d["lng"], s["lat"], s["lng"]))[:2] if stations else []
        dong_rows.append({
            "dong": dong, "district": dist, "lat": d["lat"], "lng": d["lng"],
            "top1_count": len(own1), "top1_located": len(own1_loc),
            "top1_names": [{"category": p["category"], "name": p["name"], "score": p["score"], "entity_url": p["entity_url"], "category_url": p["category_url"]} for p in own1],
            "nearest5": near5,
            "watch5": watch5,
            "nearest_stations": [{"name": s["name"], "line": s["line"], "distance_m": int(round(haversine_m(d["lat"], d["lng"], s["lat"], s["lng"])))} for s in st_near],
        })

    # 수집 경로 메타: API로 받은 주이면 last_fetch.json의 경로·시각을 적고, 아니면 HTML 수집 사실을 적는다.
    last_fetch = {}
    try:
        last_fetch = json.load(open(os.path.join(RAW, "last_fetch.json"), encoding="utf-8"))
    except Exception:
        last_fetch = {}
    api_collected = (last_fetch.get("source") == "api" and last_fetch.get("week") == WEEK)
    collection_note = (
        f"GenRank API v2 응답으로 수집({last_fetch.get('fetched_at', '')}, 측정 주 {WEEK}). "
        + " / ".join(last_fetch.get("endpoints", []))
        if api_collected else
        f"GenRank API 일일 한도 소진(2026-12-30, 429 QUOTA_EXCEEDED)으로 공개 HTML 지역 페이지(/ko-kr/r/daegu, /ko-kr/r/daegu-suseong)에서 {WEEK} 1~3위를 수집. 주간 갱신은 scripts/fetch_genrank_api.py(API v2)가 맡는다."
    )

    snapshot = {
        "meta": {
            "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
            "week": WEEK,
            "source": "GenRank.com",
            "source_pages": {
                "daegu": url_of("/ko-kr/r/daegu"),
                "daegu-suseong": url_of("/ko-kr/r/daegu-suseong"),
            },
            "collection": collection_note,
            "collected_via": "api" if api_collected else "public-html",
            "api_endpoints": last_fetch.get("endpoints", []) if api_collected else [],
            "address_sources": [
                "소상공인시장진흥공단_상가(상권)정보 2026-09 (data.go.kr 15083033)",
                "건강보험심사평가원_전국 병의원 및 약국 현황 2026-09 (data.go.kr 15051059)",
                "대구광역시교육청 학원·교습소 현황 2025-12-31 (data.go.kr 15016662)",
                "대구광역시 동물병원 현황 2026-05-22 (15010715) · 어린이집 현황 2025-09 (15069119) · 부동산 중개업소 2026-09 (15069124)",
                "OSM Overpass (도시철도 역 좌표)",
            ],
            "counts": {
                "daegu_categories": regions["daegu"]["category_count"],
                "daegu_entries": sum(len(c["items"]) for c in regions["daegu"]["categories"]),
                "suseong_categories": regions["daegu-suseong"]["category_count"],
                "suseong_entries": sum(len(c["items"]) for c in regions["daegu-suseong"]["categories"]),
                "unique_names": len(places),
                "resolved_names": sum(1 for v in places.values() if v.get("status") == "matched"),
                "daegu_top1_pins": len(daegu_top1_pins),
                "daegu_top1_located": len(located_top1),
            },
        },
        "regions": regions,
        "stats": stats,
        "pins": {
            "daegu_top1": daegu_top1_pins,
            "daegu_top3": daegu_top3_pins,
            "suseong_top1": suseong_top1_pins,
        },
        "dongs": dong_rows,
        "stations": stations,
        "districts": districts,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=1)
    print("snapshot ->", OUT, os.path.getsize(OUT), "bytes")
    print("counts:", snapshot["meta"]["counts"])
    print("daegu stats:", json.dumps(stats["daegu"], ensure_ascii=False)[:600])
    print("suseong stats:", json.dumps(stats["daegu-suseong"], ensure_ascii=False)[:400])
    print("stations:", len(stations), "dongs:", len(dong_rows))


if __name__ == "__main__":
    main()
