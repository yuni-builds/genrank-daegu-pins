import html as H
import json
import os
import re
import sys
from urllib.parse import quote

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from genrank_daegu import create_app  # noqa: E402
from genrank_daegu import data as D  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return create_app({"TESTING": True})


@pytest.fixture(scope="module")
def client(app):
    return app.test_client()


@pytest.fixture(scope="module")
def snap():
    return D.get_snapshot()


def get(client, url):
    return client.get(quote(url))


# ------------------------------------------------------------- snapshot facts
def test_snapshot_counts(snap):
    counts = snap["meta"]["counts"]
    assert counts["daegu_categories"] == 89
    assert counts["daegu_entries"] == 267
    assert counts["suseong_categories"] == 35
    assert counts["suseong_entries"] == 105
    assert counts["daegu_top1_pins"] == 89
    assert counts["daegu_top1_located"] == 72
    assert snap["meta"]["week"] == "2026-53 주"
    assert len(snap["pins"]["daegu_top1"]) == 89
    assert len(snap["pins"]["suseong_top1"]) == 35
    assert len(snap["dongs"]) == 150
    # 위치를 확인한 1위 핀은 모두 좌표를 가진다
    located = [p for p in snap["pins"]["daegu_top1"] if p["place"]]
    assert len(located) == 72
    assert all(p["place"]["lat"] is not None and p["place"]["lng"] is not None for p in located)


def test_every_entry_has_genrank_deeplink(snap):
    for slug in ("daegu", "daegu-suseong"):
        for cat in snap["regions"][slug]["categories"]:
            assert cat["url"].startswith("https://www.genrank.com/ko-kr/c/")
            assert f"/r/{slug}" in cat["url"]
            assert len(cat["items"]) == 3
            for it in cat["items"]:
                assert it["entity_url"].startswith("https://www.genrank.com/ko-kr/e/")
                assert it["score"] > 0


def test_stats_are_consistent(snap):
    st = snap["stats"]["daegu"]
    assert sum(x["count"] for x in st["top1_by_district"]) == st["top1_matched"] == 72
    assert sum(x["count"] for x in st["top3_by_district"]) == st["top3_matched"] == 186
    assert st["top1_by_district"][0]["district"] == "중구" and st["top1_by_district"][0]["count"] == 25
    assert st["top1_by_district"][1]["district"] == "수성구" and st["top1_by_district"][1]["count"] == 23
    assert sum(x["count"] for x in st["top1_by_dong"]) == 72
    ss = snap["stats"]["daegu-suseong"]
    assert ss["top1_matched"] == 34
    assert ss["top1_by_district"] == [{"district": "수성구", "count": 34, "share": 100.0}]


# ------------------------------------------------------------- pages
def test_index_ssr_and_seo(client):
    r = get(client, "/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "<title>" in html and "대구 89, 핀 꽂기" in html
    assert re.search(r'<meta name="description" content="[^"]{30,}"', html)
    assert re.search(r'<meta property="og:image" content="https?://[^"]+og-default\.png"', html)
    assert re.search(r'<link rel="canonical" href="[^"]+/"', html)
    # SSR 본문: 제목·핵심 수치·스탬프
    assert "AI가 아는 대구는" in html
    assert "66.7%" in html
    assert "중구 25곳" in html and "수성구 23곳" in html
    assert "이 동에서 AI가 부른 1위" in html
    assert "측정 주 2026-53 주" in html
    # 딥링크가 수치·장소 옆에 실제로 붙어 있다
    assert html.count("https://www.genrank.com/ko-kr/r/daegu") > 3
    assert html.count("https://www.genrank.com/ko-kr/e/") > 60
    assert html.count("https://www.genrank.com/ko-kr/c/") > 40
    # 지도 핀: 위치 확인 72곳 중 지도 범위 안 70곳은 SVG에, 지도 밖 2곳(군위·경산)은 목록으로
    pins = re.findall(r'class="pin pin-r1"', html)
    assert len(pins) == 70
    assert "지도 밖(군위·경산) 1위" in html
    assert "리틀포즈 반려동물 장례식장" in html and "대구CC" in html
    # 위치 미확인 17곳은 지도에 꽂지 않고 목록으로 안내
    assert "위치를 확인하지 못한 1위 17곳" in html
    assert "김과외" in html


def test_index_has_loading_and_error_ui(client):
    html = get(client, "/").get_data(as_text=True)
    for marker in ('id="status-loading"', 'id="status-error"', 'id="retry-btn"', 'id="status"', 'id="stamp"', 'id="dong-chips"'):
        assert marker in html
    assert "핀을 이 동으로 옮기는 중" in html
    assert "동 정보를 불러오지 못했습니다" in html


def test_dong_page_dusan(client):
    r = get(client, "/dong/두산동")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "<title>두산동에서 AI가 부른 1위: 2곳" in html
    assert 'id="stamp-count">2<' in html
    assert 'href="https://www.genrank.com/ko-kr/e/' in html
    assert "테라스 수성" in html and "골프존파크 뉴욕뉴욕" in html
    assert "여기서 가장 가까운 AI 1위 5곳" in html
    assert "og/dong/두산동.png" in html
    assert "/dong/두산동" in html  # canonical


def test_dong_alias_page(client):
    r = get(client, "/dong/대명동")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "대명동" in html
    assert "대명1동" in html and "대명11동" in html
    assert "이 동에서 AI가 부른 1위" in html


def test_dong_zero_result_page(client):
    r = get(client, "/dong/봉덕1동")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'id="stamp-count">0<' in html
    assert "이 동에는 위치를 확인한 AI 1위가 없습니다" in html
    assert "여기서 가장 가까운 AI 1위 5곳" in html


def test_unknown_dong_is_404_not_500(client):
    r = get(client, "/dong/없는동")
    assert r.status_code == 404
    assert "찾을 수 없는" in r.get_data(as_text=True)


def test_all_150_dong_pages_ok(client, snap):
    for d in snap["dongs"]:
        r = get(client, "/dong/" + d["dong"])
        assert r.status_code == 200, d["dong"]
        assert "이 동에서 AI가 부른 1위" in r.get_data(as_text=True)


def test_dongs_index_and_about(client):
    r = get(client, "/dong")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "대구 동별" in html and html.count('href="/dong/') >= 150
    r = get(client, "/about")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "/api/v2/regions" in html and "15083033" in html and "2026-53 주" in html


def test_api_dong(client):
    r = get(client, "/api/dong/두산동.json")
    assert r.status_code == 200
    j = r.get_json()
    assert j["ok"] is True
    assert j["stamp"]["count"] == 2
    assert len(j["nearest5"]) == 5
    assert len(j["watch5"]) == 5
    assert all("entity_url" in n for n in j["nearest5"])
    assert j["week"] == "2026-53 주"
    r = get(client, "/api/dong/없는동.json")
    assert r.status_code == 404 and r.get_json()["error"] == "UNKNOWN_DONG"


def test_healthz_robots_sitemap(client):
    assert client.get("/healthz").get_json()["ok"] is True
    assert client.get("/robots.txt").status_code == 200
    r = client.get("/sitemap.xml")
    assert r.status_code == 200 and b"/dong/" in r.data


def test_proxy_https_base_url_and_405(app):
    """HTTPS 프록시(Render) 뒤에서도 canonical·og:image·sitemap이 https 공개 주소를 쓴다."""
    c = app.test_client()
    headers = {"Host": "genrank-daegu-pins.onrender.com", "X-Forwarded-Proto": "https"}
    html = c.get("/", headers=headers).get_data(as_text=True)
    assert '<link rel="canonical" href="https://genrank-daegu-pins.onrender.com/">' in html
    assert 'content="https://genrank-daegu-pins.onrender.com/static/og/og-default.png"' in html
    sm = c.get("/sitemap.xml", headers=headers).get_data(as_text=True)
    assert "<loc>https://genrank-daegu-pins.onrender.com/</loc>" in sm
    assert all(loc.startswith("https://") for loc in re.findall(r"<loc>(.*?)</loc>", sm))
    rb = c.get("/robots.txt", headers=headers).get_data(as_text=True)
    assert "Sitemap: https://genrank-daegu-pins.onrender.com/sitemap.xml" in rb
    # 지원하지 않는 메서드는 405 (404가 아니다)
    r = c.post("/")
    assert r.status_code == 405
    assert "찾을 수 없는" in r.get_data(as_text=True)


def test_source_attribution_visible_everywhere(client):
    """예선 기준 '화면에 출처: GenRank.com' — 모든 페이지의 화면 본문에 정확한 문구가 있다."""
    for url in ("/", "/dong", "/dong/두산동", "/dong/봉덕1동", "/about"):
        html = get(client, url).get_data(as_text=True)
        assert "출처: " in html and "GenRank.com" in html
        flat = re.sub(r"<[^>]+>", "", html)
        flat = re.sub(r"\s+", " ", flat)
        assert "출처: GenRank.com" in flat, url


def test_dong_remind_ics(client):
    r = get(client, "/dong/두산동/remind.ics")
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/calendar")
    body = r.data.decode("utf-8")
    assert "BEGIN:VCALENDAR" in body and "END:VCALENDAR" in body
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO" in body
    assert "두산동" in H.unescape(body)
    assert "/dong/" in body
    assert body.count("BEGIN:VEVENT") == 1
    # 헤더는 latin-1로 인코딩 가능해야 한글 환경(wsgi)에서도 깨지지 않는다
    cd = r.headers["Content-Disposition"]
    cd.encode("latin-1")
    assert "filename*=UTF-8''" in cd
    assert get(client, "/dong/없는동/remind.ics").status_code == 404


def test_og_images_exist():
    base = os.path.join(ROOT, "genrank_daegu", "static", "og")
    assert os.path.exists(os.path.join(base, "og-default.png"))
    assert os.path.exists(os.path.join(base, "dong", "두산동.png"))


def test_every_page_has_own_existing_og_image(client, snap):
    """모든 동·별칭·업종 페이지가 그 페이지 고유의 og:image 파일을 가진다."""
    base = os.path.join(ROOT, "genrank_daegu", "static", "og")
    urls = ["/dong/" + d["dong"] for d in snap["dongs"]] + ["/dong/" + a for a in D.ALIAS_NAMES]
    urls += ["/c/" + c["key"] for c in snap["regions"]["daegu"]["categories"] if c.get("key")]
    for u in urls:
        html = get(client, u).get_data(as_text=True)
        m = re.search(r'property="og:image" content="https?://[^/]+(/static/og/[^\"]+)"', html)
        assert m, u
        assert m.group(1) != "/static/og/og-default.png", u
        assert os.path.exists(os.path.join(ROOT, "genrank_daegu", m.group(1).lstrip("/"))), (u, m.group(1))


def test_category_pages(client, snap):
    cats = snap["regions"]["daegu"]["categories"]
    r = get(client, "/c")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert html.count('class="cat-link"') == 89
    # 89개 업종 페이지 전부 200 + 1~3위 + 원문 딥링크
    for c in cats:
        r = get(client, "/c/" + c["key"])
        assert r.status_code == 200, c["key"]
        html = H.unescape(r.get_data(as_text=True))
        assert c["name"] in html
        for it in c["items"]:
            assert it["name"] in html
        assert f"https://www.genrank.com/ko-kr/c/{c['key']}/r/daegu" in html
        assert f"<link rel=\"canonical\" href=\"http://localhost/c/{c['key']}\">" in html
    # 수성구에서 따로 묻는 업종이면 수성구 순위 절도 있다
    r = get(client, "/c/services-health-dental") if any(c["key"] == "services-health-dental" for c in cats) else None
    if r is not None:
        assert "수성구에서 따로 물은" in r.get_data(as_text=True)
    assert get(client, "/c/no-such-key").status_code == 404


def test_sitemap_covers_dongs_aliases_and_categories(client, snap):
    sm = client.get("/sitemap.xml").get_data(as_text=True)
    locs = re.findall(r"<loc>(.*?)</loc>", sm)
    assert len(locs) == 4 + len(snap["dongs"]) + len(D.ALIAS_NAMES) + 89
    for u in ("/", "/dong", "/c", "/about", "/dong/두산동", "/dong/대명동", "/c/services-health-dental"):
        assert any(loc.endswith(u) and not loc.endswith(u + "/") or loc.endswith("localhost" + u) for loc in locs), u


# ------------------------------------------------------------- stability
def test_missing_snapshot_never_500(client, monkeypatch):
    """스냅샷 파일이 없거나 깨져도 500 대신 200 안내 화면을 돌려준다."""
    real = os.environ.get("GENRANK_PINS_SNAPSHOT")
    monkeypatch.setenv("GENRANK_PINS_SNAPSHOT", "/nonexistent/snapshot.json")
    D._load.cache_clear()
    try:
        for url in ("/", "/dong", "/dong/두산동", "/about", "/api/dong/두산동.json", "/api/dongs.json", "/healthz"):
            r = get(client, url)
            assert r.status_code == 200, url
            assert "500" not in r.get_data(as_text=True)[:200]
    finally:
        if real is None:
            monkeypatch.delenv("GENRANK_PINS_SNAPSHOT", raising=False)
        else:
            monkeypatch.setenv("GENRANK_PINS_SNAPSHOT", real)
        D._load.cache_clear()
    # 원래 스냅샷으로 복구되는지
    assert get(client, "/").status_code == 200
    assert "AI가 아는 대구는" in get(client, "/").get_data(as_text=True)


def test_corrupt_snapshot_never_500(tmp_path, monkeypatch):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("GENRANK_PINS_SNAPSHOT", str(bad))
    D._load.cache_clear()
    app = create_app({"TESTING": True})
    c = app.test_client()
    try:
        r = get(c, "/")
        assert r.status_code == 200
        assert "잠시 데이터를" in r.get_data(as_text=True) or "대구 89, 핀 꽂기" in r.get_data(as_text=True)
    finally:
        D._load.cache_clear()


# ------------------------------------------------------------- privacy / hygiene
def test_no_personal_identifiers_in_project():
    # 이 테스트 파일 자신은 단어 목록을 담으므로 제외
    me = os.path.abspath(__file__)
    forbidden = ["허윤수", "윤수", "다쏘", "Dassault", "YUNSU", "hys990730", "yungsu"]
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache", "dist", "static")]
        if os.sep + "data" + os.sep in root + os.sep and "raw" not in root:
            continue  # snapshot.json(장소명)은 공개 데이터라 제외
        for fn in files:
            p = os.path.join(root, fn)
            if os.path.abspath(p) == me:
                continue
            if not fn.endswith((".py", ".html", ".md", ".css", ".js", ".txt", ".yml", ".yaml")):
                continue
            text = open(p, encoding="utf-8", errors="ignore").read()
            for word in forbidden:
                assert word not in text, f"{word} found in {p}"


def test_snapshot_contains_no_api_key():
    marker = "grk" + "_"
    me = os.path.abspath(__file__)
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache", "dist")]
        for fn in files:
            p = os.path.join(root, fn)
            if os.path.abspath(p) == me:
                continue
            if fn.endswith((".py", ".json", ".html", ".md", ".js", ".css")):
                text = open(p, encoding="utf-8", errors="ignore").read()
                assert marker not in text, p
