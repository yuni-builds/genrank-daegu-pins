"""Flask 앱: 「대구 89, 핀 꽂기」 (GenRank 지역 지수 2026-53 주 스냅샷).

주의 원칙
- 런타임 외부 호출 없음: data/snapshot.json 하나만 읽는다.
- 어떤 경로에서도 HTTP 500을 내지 않는다: view · errorhandler 모두 스냅샷 폴백 화면으로 응답.
- 모든 수치·장소 옆에 GenRank.com 원문 딥링크와 측정 주(2026-53 주)를 붙인다.
"""
from __future__ import annotations

import datetime
import json
import os
from flask import Flask, Response, abort, jsonify, make_response, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from . import data as D

SITE_NAME = "대구 89, 핀 꽂기"
DEFAULT_DESC = "AI가 대구에서 1위로 부른 89개 업종, 지도에 핀을 꽂으면 중구·수성구에 몰리고 우리 동에는 0곳입니다. GenRank 지역 지수 2026-53 주 실측."


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(JSON_AS_ASCII=False)
    if config:
        app.config.update(config)
    # Render·Cloudflare 같은 HTTPS 프록시 뒤에서도 request.scheme·host·url_root가
    # 실제 공개 주소(https://…)를 가리키게 한다. (canonical·og:image·sitemap 주소용)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    def _cat_key(url):
        """GenRank 업종 URL(.../c/<key>/r/<region>)에서 업종 key만 뽑는다."""
        if not url or "/c/" not in url:
            return ""
        return url.split("/c/")[-1].split("/r/")[0].strip("/")

    app.jinja_env.globals["cat_key"] = _cat_key

    # ------------------------------------------------------------ helpers
    def _base_url():
        # 우선순위: app config SITE_URL > 환경변수 SITE_URL > Render가 넣어 주는
        # RENDER_EXTERNAL_URL > 요청의 url_root(ProxyFix 반영).
        base = (app.config.get("SITE_URL") or os.environ.get("SITE_URL")
                or os.environ.get("RENDER_EXTERNAL_URL") or request.url_root)
        return base.rstrip("/")

    def _og_image(path="/static/og/og-default.png"):
        return _base_url() + path

    def _render(template, status=200, **ctx):
        snap = D.get_snapshot()
        generated_raw = snap["meta"].get("generated_at", "")
        common = {
            "site_name": SITE_NAME,
            "week": snap["meta"].get("week", ""),
            "generated_at": generated_raw[:16].replace("T", " "),  # 2026-12-30 13:06
            "genrank_daegu": snap["meta"]["source_pages"]["daegu"],
            "genrank_suseong": snap["meta"]["source_pages"]["daegu-suseong"],
            "counts": snap["meta"].get("counts", {}),
        }
        common.update(ctx)
        resp = make_response(render_template(template, **common), status)
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    def _map_ctx(snap, proj):
        """지도에 그릴 역·노선·구 라벨을 화면 좌표로 바꿔 준다."""
        stations = []
        for s in snap.get("stations", []):
            x, y = proj.xy(s["lat"], s["lng"])
            stations.append({"name": s["name"], "line": s["line"], "order": s.get("order", 0), "x": x, "y": y, "lat": s["lat"], "lng": s["lng"]})
        lines = {}
        for ln in (1, 2, 3):
            pts = [s for s in stations if s["line"] == ln]
            pts.sort(key=lambda s: s.get("order", 0))
            lines[str(ln)] = [{"name": s["name"], "x": s["x"], "y": s["y"]} for s in pts]
        district_labels = []
        for dist, info in snap.get("districts", {}).items():
            if not proj.contains(info["lat"], info["lng"]):
                continue  # 지도 범위 밖 구·군 라벨은 그리지 않는다
            x, y = proj.xy(info["lat"], info["lng"])
            district_labels.append({"name": dist, "x": x, "y": y})
        return {"stations": stations, "lines": lines, "district_labels": district_labels, "map_w": proj.W, "map_h": proj.H}

    # ------------------------------------------------------------ pages
    @app.route("/")
    def index():
        try:
            snap = D.get_snapshot()
            proj = D.get_projection(snap)
            facts = D.hero_facts(snap)

            pins, out_pins = [], []
            placed = []

            def _jitter(x, y):
                """같은 건물·같은 동 중심에 겹친 핀을 나선형으로 살짝 흩어 놓는다."""
                for k in range(1, 16):
                    clash = any((x - px) ** 2 + (y - py) ** 2 < 16 ** 2 for px, py in placed)
                    if not clash:
                        break
                    ang = k * 2.399963
                    rad = 15 + 5.5 * k
                    x, y = x + rad * __import__("math").cos(ang), y + rad * __import__("math").sin(ang)
                placed.append((x, y))
                return round(x, 1), round(y, 1)

            for i, p in enumerate(snap["pins"]["daegu_top1"]):
                pl = p["place"]
                x = y = None
                if pl and pl.get("lat") is not None and pl.get("lng") is not None:
                    if proj.contains(pl["lat"], pl["lng"]):
                        x, y = _jitter(*proj.xy(pl["lat"], pl["lng"]))
                    else:
                        out_pins.append({
                            "category": p["category"], "name": p["name"], "score": p["score"],
                            "district": pl.get("district"), "dong": pl.get("dong"), "address": pl.get("address", ""),
                            "entity_url": p["entity_url"], "category_url": p["category_url"],
                        })
                pins.append({
                    "id": p["id"], "rank": 1, "x": x, "y": y,
                    "lat": pl["lat"] if pl else None, "lng": pl["lng"] if pl else None,
                    "category": p["category"], "name": p["name"], "score": p["score"],
                    "entity_url": p["entity_url"], "category_url": p["category_url"],
                    "dong": pl["dong"] if pl else None, "district": pl["district"] if pl else None,
                    "address": pl.get("address", "") if pl else "",
                    "precision": pl.get("precision") if pl else None,
                    "note": p.get("place_note", ""),
                    "i": i,
                })
            extra = []
            for i, p in enumerate(snap["pins"]["daegu_top3"]):
                if p["rank"] == 1:
                    continue
                pl = p["place"]
                if not pl or pl.get("lat") is None or pl.get("lng") is None:
                    continue
                if not proj.contains(pl["lat"], pl["lng"]):
                    continue  # 지도 밖(군위·경산)은 1위 목록에서만 안내
                x, y = _jitter(*proj.xy(pl["lat"], pl["lng"]))
                extra.append({
                    "id": p["id"], "rank": p["rank"], "x": x, "y": y,
                    "lat": pl["lat"], "lng": pl["lng"],
                    "category": p["category"], "name": p["name"], "score": p["score"],
                    "entity_url": p["entity_url"], "category_url": p["category_url"],
                    "dong": pl["dong"], "district": pl["district"],
                    "address": pl.get("address", ""), "precision": pl.get("precision"),
                })
            mctx = _map_ctx(snap, proj)
            stations, lines, district_labels = mctx["stations"], mctx["lines"], mctx["district_labels"]

            default_dong = "두산동"
            view = D.find_dong(snap, default_dong) or D.find_dong(snap, snap["dongs"][0]["dong"])
            view_payload = D.dong_payload(snap, view, proj) if view else None

            top_dongs = [d for d in sorted(snap["dongs"], key=lambda x: (-x["top1_count"], x["dong"])) if d["top1_count"] > 0][:10]

            return _render(
                "index.html",
                title=f"{SITE_NAME} — AI가 아는 대구는 수성구뿐 (GenRank 지역 지수 {snap['meta'].get('week','')})",
                description=DEFAULT_DESC,
                canonical=_base_url() + "/",
                og_image=_og_image(),
                facts=facts,
                map_w=proj.W, map_h=proj.H,
                pins=pins, extra_pins=extra, out_pins=out_pins, stations=stations, lines=lines, district_labels=district_labels,
                dongs_compact=D.compact_dongs(snap),
                dong_groups=D.dongs_by_district(snap),
                top_dongs=top_dongs,
                default_dong=default_dong,
                default_view=view,
                bootstrap={"defaultDong": default_dong, "view": view_payload, "top1Count": len(pins), "located": facts["t1_matched"],
                           "week": snap["meta"].get("week", ""),
                           "proj": {"minLat": proj.min_lat, "maxLat": proj.max_lat, "minLng": proj.min_lng, "maxLng": proj.max_lng,
                                    "kx": proj.kx, "scale": proj.scale, "offX": proj.off_x, "offY": proj.off_y},
                           "dongIndex": {d["dong"]: {"lat": d["lat"], "lng": d["lng"], "district": d["district"], "count": d["top1_count"]} for d in snap["dongs"]}},
                stats=snap["stats"],
                page="map",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.route("/dong")
    def dong_index():
        try:
            snap = D.get_snapshot()
            return _render(
                "dongs.html",
                title=f"대구 동별 AI 1위 지도 — 동을 고르면 도장이 찍힙니다 | {SITE_NAME}",
                description="대구 89개 업종에서 AI가 1위로 부른 곳을 동별로 모았습니다. 동을 고르면 '이 동에서 AI가 부른 1위: N곳' 도장과 가까운 1위 5곳을 보여 줍니다.",
                canonical=_base_url() + "/dong",
                og_image=_og_image(),
                dong_groups=D.dongs_by_district(snap),
                facts=D.hero_facts(snap),
                page="dongs",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.route("/dong/<path:name>")
    def dong_page(name):
        try:
            snap = D.get_snapshot()
            view = D.find_dong(snap, name)
            if not view:
                return _not_found(f"'{name}' 동을 찾을 수 없습니다. 대구 150개 행정동 목록에서 골라 주세요.")
            proj = D.get_projection(snap)
            if view.get("lat") is not None and not proj.contains(view["lat"], view["lng"], margin=0.01):
                proj = D.local_projection(view["lat"], view["lng"])
            payload = D.dong_payload(snap, view, proj)
            og_path = f"/static/og/dong/{view['name']}.png"
            import os
            if not os.path.exists(os.path.join(app.root_path, "static", "og", "dong", f"{view['name']}.png")):
                og_path = "/static/og/og-default.png"
            count = view["top1_count"]
            if view["alias"]:
                members = "·".join(view["members"][:4]) + (" 등" if len(view["members"]) > 4 else "")
                title = f"{view['name']} ({members})에서 AI가 부른 1위: {count}곳 | {SITE_NAME}"
                heading = f"{view['name']} — AI가 부른 1위 {count}곳"
            else:
                title = f"{view['name']}에서 AI가 부른 1위: {count}곳 | {SITE_NAME}"
                heading = f"{view['district']} {view['name']}"
            nearby = view["nearest5"][0] if view.get("nearest5") else None
            desc = (f"GenRank 2026-53 주 기준, 대구 89개 업종 1위 중 {view['name']}에 자리한 곳은 {count}곳. "
                    + (f"가장 가까운 1위는 {nearby['category']} '{nearby['name']}' (약 {nearby['walk_min']}분)." if nearby else "")
                    + " 모든 수치 옆에 GenRank.com 원문 링크.")
            return _render(
                "dong.html",
                title=title, description=desc,
                canonical=_base_url() + "/dong/" + view["name"],
                og_image=_og_image(og_path),
                view=view, payload=payload, heading=heading,
                **_map_ctx(snap, proj),
                bootstrap={"defaultDong": view["name"], "view": payload, "onDongPage": True},
                stats=snap["stats"],
                page="dong",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.route("/dong/<path:name>/remind.ics")
    def dong_remind(name):
        """내 동네의 새 측정 주를 월요일 아침에 확인하는 캘린더 일정(.ics)을 내려 준다."""
        try:
            snap = D.get_snapshot()
            view = D.find_dong(snap, name)
            if not view:
                return _not_found("그런 동 이름이 없습니다. 동별 목록에서 골라 주세요.")
            kst = datetime.timezone(datetime.timedelta(hours=9))
            now = datetime.datetime.now(kst)
            days = (7 - now.weekday()) % 7  # Monday=0
            if days == 0 and now.hour >= 8:
                days = 7
            target = (now + datetime.timedelta(days=days)).replace(hour=8, minute=0, second=0, microsecond=0)
            dtstamp = now.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            url = _base_url() + "/dong/" + view["name"]
            summary = f"AI가 부른 우리 동 1위 확인 \u2014 {view['name']}"
            desc = (f"GenRank.com 지역 지수 새 측정 주를 확인하세요. {view['name']}에서 AI가 부른 1위 "
                    f"(측정 주 {snap['meta'].get('week', '')})는 {view['top1_count']}곳입니다. "
                    f"출처: GenRank.com \u2014 {url}")
            lines = [
                "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//daegu-89-pins//GenRank//KO", "CALSCALE:GREGORIAN",
                "BEGIN:VTIMEZONE", "TZID:Asia/Seoul", "BEGIN:STANDARD", "DTSTART:19700101T000000",
                "TZOFFSETFROM:+0900", "TZOFFSETTO:+0900", "TZNAME:KST", "END:STANDARD", "END:VTIMEZONE",
                "BEGIN:VEVENT",
                f"UID:daegu-pins-{view['name']}-{snap['meta'].get('week', '').split()[0]}@daegu-pins",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART;TZID=Asia/Seoul:{target.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND;TZID=Asia/Seoul:{(target + datetime.timedelta(minutes=30)).strftime('%Y%m%dT%H%M%S')}",
                "RRULE:FREQ=WEEKLY;BYDAY=MO;COUNT=8",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                f"URL:{url}",
                "END:VEVENT", "END:VCALENDAR",
            ]
            def fold(line):
                if len(line.encode("utf-8")) <= 75:
                    return line
                out, cur = [], ""
                for ch in line:
                    if len((cur + ch).encode("utf-8")) > 73:
                        out.append(cur)
                        cur = ch
                    else:
                        cur += ch
                if cur:
                    out.append(cur)
                return "\r\n ".join(out)
            body = "\r\n".join(fold(l) for l in lines) + "\r\n"
            resp = Response(body, mimetype="text/calendar")
            # HTTP 헤더은 latin-1만 가능 — 한글 동 이름은 RFC 5987 filename*로 넣는다.
            from urllib.parse import quote as _q
            resp.headers["Content-Disposition"] = (
                "attachment; filename=\"daegu-pins-remind.ics\"; "
                f"filename*=UTF-8''{_q('daegu-pins-' + view['name'] + '-remind.ics')}"
            )
            resp.headers["Cache-Control"] = "public, max-age=3600"
            return resp
        except Exception:
            app.logger.exception("ics failed")
            return _fallback()

    @app.route("/c")
    def category_index():
        try:
            snap = D.get_snapshot()
            groups = D.category_groups(snap)
            return _render(
                "categories.html",
                title=f"업종별 AI 1위 — 대구 89개 업종 1~3위 | {SITE_NAME}",
                description="GenRank 대구 지역 지수 89개 업종마다 AI가 1~3위로 부른 곳과 위치·동을 정리했습니다. 1위 72곳 중 66.7%가 중구·수성구에 몰려 있습니다.",
                canonical=_base_url() + "/c",
                og_image=_og_image("/static/og/og-default.png"),
                groups=groups, facts=D.hero_facts(snap), stats=snap["stats"],
                page="categories",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.route("/c/<key>")
    def category_page(key):
        try:
            snap = D.get_snapshot()
            view = D.category_view(snap, key)
            if not view:
                return _not_found("그런 업종 key가 없습니다. 업종별 목록에서 골라 주세요.")
            og_path = f"/static/og/cat/{key}.png"
            if not os.path.exists(os.path.join(app.root_path, "static", "og", "cat", f"{key}.png")):
                og_path = "/static/og/og-default.png"
            top = view["top1"]
            desc = (f"GenRank 대구 지역 지수({snap['meta'].get('week', '')}) 기준 {view['name']} 1~3위. "
                    + (f"1위는 {top['name']}({top['score']:.1f})." if top else "")
                    + (f" {top['district']} {top['dong']}에 있는 곳." if top and top["dong"] else "")
                    + " 모든 순위 옆에 GenRank.com 원문 링크.")
            return _render(
                "category.html",
                title=f"{view['name']} AI 추천 1~3위 (대구) — 1위 {top['name'] if top else ''} | {SITE_NAME}",
                description=desc,
                canonical=_base_url() + "/c/" + view["key"],
                og_image=_og_image(og_path),
                view=view, week=snap["meta"].get("week", ""),
                facts=D.hero_facts(snap),
                page="category",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.route("/about")
    def about():
        try:
            snap = D.get_snapshot()
            return _render(
                "about.html",
                title=f"데이터와 출처 — {SITE_NAME}",
                description="GenRank 지역 지수 2026-53 주 수집 방법, 측정 주, 공공데이터 매칭 출처, 한계를 적었습니다.",
                canonical=_base_url() + "/about",
                og_image=_og_image(),
                meta=snap["meta"], stats=snap["stats"], facts=D.hero_facts(snap),
                page="about",
            )
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    # ------------------------------------------------------------ JSON API
    @app.route("/api/dong/<path:name>.json")
    def api_dong(name):
        try:
            snap = D.get_snapshot()
            view = D.find_dong(snap, name)
            if not view:
                return jsonify({"ok": False, "error": "UNKNOWN_DONG", "message": f"'{name}' 동을 찾을 수 없습니다."}), 404
            proj = D.get_projection(snap)
            payload = D.dong_payload(snap, view, proj)
            payload["ok"] = True
            payload["week"] = snap["meta"].get("week")
            resp = jsonify(payload)
            resp.headers["Cache-Control"] = "public, max-age=600"
            return resp
        except Exception:
            return jsonify({"ok": False, "error": "SNAPSHOT_UNAVAILABLE", "message": "스냅샷을 읽지 못했습니다. 잠시 뒤 다시 시도해 주세요."}), 200

    @app.route("/api/dongs.json")
    def api_dongs():
        try:
            snap = D.get_snapshot()
            return jsonify({"ok": True, "week": snap["meta"].get("week"), "dongs": D.compact_dongs(snap)})
        except Exception:
            return jsonify({"ok": False, "error": "SNAPSHOT_UNAVAILABLE", "dongs": []}), 200

    @app.route("/healthz")
    def healthz():
        try:
            snap = D.get_snapshot()
            return jsonify({"ok": True, "week": snap["meta"].get("week"), "pins": len(snap["pins"]["daegu_top1"])})
        except Exception as e:  # 헬스체크는 항상 200 (배포 안정성)
            return jsonify({"ok": False, "error": str(e)}), 200

    @app.route("/robots.txt")
    def robots():
        body = "User-agent: *\nAllow: /\nSitemap: " + _base_url() + "/sitemap.xml\n"
        return Response(body, mimetype="text/plain")

    @app.route("/sitemap.xml")
    def sitemap():
        try:
            snap = D.get_snapshot()
            base = _base_url()
            urls = [base + "/", base + "/dong", base + "/c", base + "/about"]
            for d in snap["dongs"]:
                urls.append(base + "/dong/" + d["dong"])
            for alias in D.ALIAS_NAMES:
                urls.append(base + "/dong/" + alias)
            for c in snap["regions"]["daegu"]["categories"]:
                if c.get("key"):
                    urls.append(base + "/c/" + c["key"])
            xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
            for u in urls:
                xml.append(f"<url><loc>{u}</loc></url>")
            xml.append("</urlset>")
            return Response("\n".join(xml), mimetype="application/xml")
        except Exception:
            return Response("<?xml version='1.0'?><urlset/>", mimetype="application/xml")

    # ------------------------------------------------------------ error handling
    def _fallback():
        """스냅샷을 못 읽어도 500 대신 안내 화면(HTTP 200)을 돌려준다."""
        try:
            return _render("error.html", status=200, title=f"잠시 문제가 생겼습니다 — {SITE_NAME}",
                           description="기본 안내 화면입니다.", canonical=_base_url() + "/",
                           og_image=_og_image(), reason="snapshot", page="error")
        except Exception:
            html = ("<!doctype html><html lang='ko'><meta charset='utf-8'><title>대구 89, 핀 꽂기</title>"
                    "<body style='font-family:sans-serif;padding:24px;background:#f6f1e7;color:#1e1c19'>"
                    "<h1>대구 89, 핀 꽂기</h1><p>GenRank 지역 지수 2026-53 주 기준, AI가 대구에서 1위로 부른 89개 업종을 "
                    "지도에 핀으로 꽂아 보여 주는 서비스입니다. 잠시 데이터를 불러오지 못했습니다. "
                    "GenRank 원문: <a href='https://www.genrank.com/ko-kr/r/daegu'>대구 지역 지수</a></p></body></html>")
            return make_response(html, 200)

    def _not_found(message, status=404):
        try:
            return _render("error.html", status=status, title=f"찾을 수 없습니다 — {SITE_NAME}",
                           description=message, canonical=_base_url() + "/",
                           og_image=_og_image(), reason="not_found", message=message, page="error")
        except Exception:
            app.logger.exception("view failed; serving fallback")
            return _fallback()

    @app.errorhandler(404)
    def handle_404(e):
        return _not_found("주소를 다시 확인해 주세요.")

    @app.errorhandler(405)
    def handle_405(e):
        return _not_found("지원하지 않는 요청 방식입니다.", status=405)

    @app.errorhandler(Exception)
    def handle_exception(e):
        # 절대 500을 내지 않는다: 스냅샷 폴백 화면(200)으로 응답.
        try:
            app.logger.exception("unhandled error: %s", e)
        except Exception:
            pass
        return _fallback()

    return app
