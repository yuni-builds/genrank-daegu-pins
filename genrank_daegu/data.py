"""스냅샷 로딩과 화면용 가공.

이 앱은 런타임에 외부 API를 호출하지 않는다. 모든 수치는 저장소에 들어 있는
data/snapshot.json(GenRank 2026-53 주 스냅샷)에서만 읽는다. 그래서 외부 서비스가
느리거나 끊겨도 화면은 항상 같은 내용을 그린다(배포 안정성).
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SNAPSHOT = os.path.join(ROOT, "data", "snapshot.json")

WATCH_CATS = ["미용실", "치과", "동물병원", "카페 및 베이커리", "요가 및 필라테스 스튜디오"]
LINE_NAMES = {1: "1호선", 2: "2호선", 3: "3호선"}
# 법정동 이름으로 행정동 묶음을 보여 주는 별칭 페이지 (find_dong 참고)
ALIAS_NAMES = ["대명동", "범어동", "봉덕동", "만촌동", "수성동"]


class SnapshotMissing(Exception):
    pass


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    if not isinstance(snap, dict) or "pins" not in snap or "dongs" not in snap:
        raise SnapshotMissing("snapshot schema mismatch")
    return snap


def get_snapshot() -> dict:
    path = os.environ.get("GENRANK_PINS_SNAPSHOT", DEFAULT_SNAPSHOT)
    return _load(path)


def haversine_m(lat1, lng1, lat2, lng2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def walk_minutes(m):
    return max(1, int(round(m * 1.3 / 80.0)))


# ---------------------------------------------------------------- map projection
class MapProjection:
    """위·경도를 SVG viewBox(0..W, 0..H) 안의 x,y로 선형 투영.

    기본 지도는 도시철도 역 범위(대구 도심·수성·달서)에 맞춘다. 군위·경산처럼
    이 범위 밖의 장소는 지도에 꽂지 않고 ‘지도 밖’ 목록으로 따로 보여 준다.
    """

    def __init__(self, snap=None, width=1000, pad=40, bounds=None):
        if bounds:
            self.min_lat, self.max_lat, self.min_lng, self.max_lng = bounds
        else:
            lats, lngs = [], []
            for s in (snap or {}).get("stations", []):
                lats.append(s["lat"]); lngs.append(s["lng"])
            if not lats:
                lats, lngs = [35.79, 35.96], [128.45, 128.76]
            self.min_lat, self.max_lat = min(lats) - 0.012, max(lats) + 0.012
            self.min_lng, self.max_lng = min(lngs) - 0.012, max(lngs) + 0.012
        self.W, self.pad = width, pad
        self.kx = 0.80  # 위도 1도 ≈ 111km, 경도 1도 ≈ 89km(북위 35.8)
        span_x = (self.max_lng - self.min_lng) * self.kx
        span_y = (self.max_lat - self.min_lat)
        self.scale = (self.W - 2 * self.pad) / span_x
        self.H = int(round(span_y * self.scale + 2 * self.pad))
        self.off_x = self.pad
        self.off_y = self.pad

    def xy(self, lat, lng):
        x = self.off_x + (lng - self.min_lng) * self.kx * self.scale
        y = self.off_y + (self.max_lat - lat) * self.scale
        return round(x, 1), round(y, 1)

    def contains(self, lat, lng, margin=0.0):
        return (self.min_lat - margin <= lat <= self.max_lat + margin
                and self.min_lng - margin <= lng <= self.max_lng + margin)


def get_projection(snap):
    return MapProjection(snap)


def local_projection(lat, lng, span=0.055, width=1000, pad=40):
    """지도 범위 밖 동(군위·경산 등)을 그릴 때 그 동 주변만 잡는 지도."""
    lat_half = span / 2
    lng_half = span / 2 / 0.80
    return MapProjection(bounds=(lat - lat_half, lat + lat_half, lng - lng_half, lng + lng_half), width=width, pad=pad)


# ---------------------------------------------------------------- dong helpers
def find_dong(snap, name):
    """동 이름으로 동 뷰 데이터를 만든다.

    - 정확한 행정동('두산동') → 그 동
    - 법정동 별칭('대명동', '범어동', '봉덕동') → 앞글자가 같은 행정동 묶음
    - 없으면 None
    """
    name = (name or "").strip()
    if not name:
        return None
    rows = snap["dongs"]
    exact = [d for d in rows if d["dong"] == name]
    if exact:
        return _dong_view(snap, exact, label=exact[0]["dong"], alias=False)
    # 법정동 별칭: '대명동' → 대명1동~대명11동, '범어동' → 범어1동~범어4동
    base = name[:-1] if name.endswith("동") else None
    prefix = [d for d in rows if base and len(base) >= 2 and d["dong"].startswith(base)] if base else []
    if prefix:
        return _dong_view(snap, prefix, label=name, alias=True)
    return None


def _dong_view(snap, rows, label, alias):
    if len(rows) == 1 and not alias:
        d = rows[0]
        return {
            "name": d["dong"], "label": d["dong"], "district": d["district"], "alias": False,
            "members": [d["dong"]], "lat": d["lat"], "lng": d["lng"],
            "top1_count": d["top1_count"], "top1_located": d["top1_located"],
            "top1_names": d["top1_names"],
            "nearest5": d["nearest5"], "watch5": d.get("watch5", []),
            "nearest_stations": d["nearest_stations"],
        }
    # 묶음(법정동 별칭)
    lat = sum(r["lat"] for r in rows) / len(rows)
    lng = sum(r["lng"] for r in rows) / len(rows)
    names, seen = [], set()
    for r in rows:
        for n in r["top1_names"]:
            key = (n["category"], n["name"])
            if key not in seen:
                seen.add(key); names.append(n)
    located = [p for p in snap["pins"]["daegu_top1"] if p["place"] and p["place"].get("lat")]
    near = sorted(((haversine_m(lat, lng, p["place"]["lat"], p["place"]["lng"]), p) for p in located), key=lambda x: x[0])
    near5 = []
    for m, p in near[:5]:
        near5.append({
            "category": p["category"], "name": p["name"], "score": p["score"],
            "entity_url": p["entity_url"], "category_url": p["category_url"],
            "dong": p["place"]["dong"], "district": p["place"]["district"],
            "distance_m": int(round(m)), "walk_min": walk_minutes(m),
            "from_here": p["place"]["dong"] in {r["dong"] for r in rows},
        })
    watch5 = []
    for wc in WATCH_CATS:
        cands = [p for p in located if p["category"] == wc]
        if not cands:
            continue
        best = min(cands, key=lambda p: haversine_m(lat, lng, p["place"]["lat"], p["place"]["lng"]))
        m = haversine_m(lat, lng, best["place"]["lat"], best["place"]["lng"])
        watch5.append({
            "category": wc, "name": best["name"], "score": best["score"],
            "entity_url": best["entity_url"], "category_url": best["category_url"],
            "dong": best["place"]["dong"], "district": best["place"]["district"],
            "address": best["place"]["address"], "distance_m": int(round(m)), "walk_min": walk_minutes(m),
        })
    stations = snap.get("stations", [])
    st = sorted(stations, key=lambda s: haversine_m(lat, lng, s["lat"], s["lng"]))[:2]
    districts = sorted({r["district"] for r in rows})
    return {
        "name": label, "label": label, "district": districts[0] if len(districts) == 1 else "·".join(districts),
        "alias": True, "members": [r["dong"] for r in rows], "lat": round(lat, 6), "lng": round(lng, 6),
        "top1_count": sum(r["top1_count"] for r in rows), "top1_located": len(names),
        "top1_names": names, "nearest5": near5, "watch5": watch5,
        "nearest_stations": [{"name": s["name"], "line": s["line"], "distance_m": int(round(haversine_m(lat, lng, s["lat"], s["lng"])))} for s in st],
    }


def spread(x, y, placed, base=16.0, step=5.5):
    """같은 건물·같은 동 중심에 겹친 핀을 나선형으로 살짝 흩어 놓는다(결정적)."""
    for k in range(1, 16):
        if not any((x - px) ** 2 + (y - py) ** 2 < base ** 2 for px, py in placed):
            break
        ang = k * 2.399963
        rad = (base - 1) + step * k
        x, y = x + rad * math.cos(ang), y + rad * math.sin(ang)
    placed.append((x, y))
    return round(x, 1), round(y, 1)


def dong_payload(snap, view, proj=None):
    """JS 필터링용 JSON. 좌표가 있는 1위 핀과 동 정보를 담는다."""
    members = set(view["members"])
    pins = []
    placed = []
    for p in snap["pins"]["daegu_top1"]:
        pl = p["place"]
        if not pl or not pl.get("lat"):
            continue
        if pl["dong"] in members:
            x, y = spread(*proj.xy(pl["lat"], pl["lng"]), placed) if proj else (None, None)
            pins.append({
                "x": x, "y": y, "lat": pl["lat"], "lng": pl["lng"],
                "category": p["category"], "name": p["name"], "score": p["score"],
                "entity_url": p["entity_url"], "category_url": p["category_url"],
                "dong": pl["dong"], "district": pl["district"], "address": pl.get("address", ""),
                "precision": pl.get("precision"),
            })
    return {
        "name": view["name"], "label": view["label"], "district": view["district"],
        "alias": view["alias"], "members": view["members"],
        "lat": view["lat"], "lng": view["lng"],
        "top1_count": view["top1_count"], "top1_located": view["top1_located"],
        "stamp": {"count": view["top1_count"], "located": view["top1_located"]},
        "pins": pins,
        "top1_names": view["top1_names"],
        "nearest5": view["nearest5"],
        "watch5": view["watch5"],
        "nearest_stations": view["nearest_stations"],
        "group_url": "/dong/" + view["name"],
    }


# ---------------------------------------------------------------- category helpers
def category_view(snap, key):
    """업종 페이지(/c/<key>)용 뷰. 대구 89개 업종 기준 + 수성구에서 따로 물은 같은 업종."""
    daegu = snap["regions"]["daegu"]
    cat = next((c for c in daegu["categories"] if c["key"] == key), None)
    if not cat:
        return None
    sus_cat = next((c for c in snap["regions"]["daegu-suseong"]["categories"] if c["key"] == key), None)

    def _items(c, region_slug):
        out = []
        for it in c["items"]:
            pl = it.get("place")
            out.append({
                "rank": it["rank"], "name": it["name"], "score": it["score"],
                "entity_url": it["entity_url"],
                "category_url": f"https://www.genrank.com/ko-kr/c/{key}/r/{region_slug}",
                "district": pl.get("district") if pl else None, "dong": pl.get("dong") if pl else None,
                "address": (pl.get("address") or "") if pl else "",
                "precision": pl.get("precision") if pl else None,
                "located": bool(pl and pl.get("lat") is not None),
                "place_note": it.get("place_note", ""),
            })
        return out

    items = _items(cat, "daegu")
    sus_items = _items(sus_cat, "daegu-suseong") if sus_cat else []
    located = [i for i in items if i["located"]]
    dongs, seen = [], set()
    for i in located:
        if i["dong"] not in seen:
            seen.add(i["dong"])
            dongs.append({"dong": i["dong"], "district": i["district"], "rank": i["rank"]})
    siblings = [{"name": c["name"], "key": c["key"], "top1": (c["items"][0]["name"] if c["items"] else "")}
                for c in daegu["categories"] if c["group"] == cat["group"] and c["key"] != key]
    return {
        "key": key, "name": cat["name"], "group": cat["group"], "url": cat["url"],
        "items": items, "located_count": len(located),
        "top1": items[0] if items else None,
        "suseong_url": sus_cat["url"] if sus_cat else None, "suseong_items": sus_items,
        "suseong_located": len([i for i in sus_items if i["located"]]),
        "dongs": dongs, "siblings": siblings,
        "region_url": daegu["page_url"], "suseong_page_url": snap["regions"]["daegu-suseong"]["page_url"],
    }


def category_groups(snap):
    """업종 목록(/c)용: 그룹별로 업종과 1위를 묶는다."""
    daegu = snap["regions"]["daegu"]
    groups = []
    for g in daegu["groups"]:
        cats = [c for c in daegu["categories"] if c["group"] == g["name"]]
        rows = []
        for c in cats:
            top = c["items"][0] if c["items"] else None
            pl = top.get("place") if top else None
            rows.append({
                "key": c["key"], "name": c["name"],
                "top1": top["name"] if top else "",
                "where": (f"{pl['district']} {pl['dong']}" if pl else "위치 미확인") if top else "",
                "located": bool(pl),
            })
        groups.append({"name": g["name"], "categories": rows})
    return groups


# ---------------------------------------------------------------- index helpers
def compact_dongs(snap):
    """동 칩/목록용 축약 데이터."""
    out = []
    for d in snap["dongs"]:
        out.append({
            "dong": d["dong"], "district": d["district"], "count": d["top1_count"],
            "lat": d["lat"], "lng": d["lng"],
        })
    return out


def dongs_by_district(snap):
    groups = {}
    for d in snap["dongs"]:
        groups.setdefault(d["district"], []).append(d)
    order = ["중구", "수성구", "달서구", "북구", "동구", "서구", "남구", "달성군", "군위군"]
    keys = [k for k in order if k in groups] + [k for k in groups if k not in order]
    return [(k, sorted(groups[k], key=lambda x: (-x["top1_count"], x["dong"]))) for k in keys]


def hero_facts(snap):
    """첫 화면에 쓰는 실측 숫자."""
    ds = snap["stats"]["daegu"]
    ss = snap["stats"]["daegu-suseong"]
    d1 = {x["district"]: x for x in ds["top1_by_district"]}
    d3 = {x["district"]: x for x in ds["top3_by_district"]}
    t1m = ds["top1_matched"]
    t3m = ds["top3_matched"]
    top2_t1 = d1.get("중구", {}).get("count", 0) + d1.get("수성구", {}).get("count", 0)
    top2_t3 = d3.get("중구", {}).get("count", 0) + d3.get("수성구", {}).get("count", 0)
    # 대구 9개 구·군 밖(경산시 등)에서 위치가 확인된 1위 수
    daegu_districts = {"중구", "수성구", "달서구", "동구", "북구", "서구", "남구", "달성군", "군위군"}
    outside_t1 = sum(x["count"] for x in ds["top1_by_district"] if x["district"] not in daegu_districts)
    outside_names = [x["district"] for x in ds["top1_by_district"] if x["district"] not in daegu_districts]
    top_dongs = sorted(ds["top1_by_dong"], key=lambda x: -x["count"])[:5]
    return {
        "t1_total": ds["top1_total"], "t1_matched": t1m,
        "t3_total": ds["top3_total"], "t3_matched": t3m,
        "jung": d1.get("중구", {"count": 0, "share": 0}),
        "suseong": d1.get("수성구", {"count": 0, "share": 0}),
        "top2_t1": top2_t1, "top2_t1_share": round(top2_t1 / t1m * 100, 1) if t1m else 0,
        "outside_t1": outside_t1, "outside_names": outside_names,
        "rest_daegu_t1": (t1m - top2_t1 - outside_t1) if t1m else 0,
        "top2_t3": top2_t3, "top2_t3_share": round(top2_t3 / t3m * 100, 1) if t3m else 0,
        "jung3": d3.get("중구", {"count": 0, "share": 0}),
        "suseong3": d3.get("수성구", {"count": 0, "share": 0}),
        "beomeo3": next((x["count"] for x in ds["top1_by_dong"] if x["dong"] == "범어3동"), 0),
        "samdeok": next((x["count"] for x in ds["top1_by_dong"] if x["dong"] == "삼덕동"), 0),
        "seongnae1": next((x["count"] for x in ds["top1_by_dong"] if x["dong"] == "성내1동"), 0),
        "namgu": d1.get("남구", {"count": 0, "share": 0}),
        "seogu": d1.get("서구", {"count": 0, "share": 0}),
        "dalgu": d1.get("달서구", {"count": 0, "share": 0}),
        "donggu": d1.get("동구", {"count": 0, "share": 0}),
        "bukgu": d1.get("북구", {"count": 0, "share": 0}),
        "suseong_cats": ss["category_count"],
        "suseong_cat_share": round(ss["category_count"] / ds["category_count"] * 100, 1) if ds["category_count"] else 0,
        "suseong_t1_matched": ss["top1_matched"], "suseong_t1_total": ss["top1_total"],
        "suseong_t1_in_suseong": ss["top1_by_district"][0]["count"] if ss["top1_by_district"] else 0,
        "top_dongs": top_dongs,
        "unmatched_top1": len(ds["top1_unmatched"]),
        "unmatched_top1_names": ds["top1_unmatched"],
    }
