#!/usr/bin/env python3
"""정적 SSR 폴백: 모든 페이지를 HTML 파일로 뽑아 dist/ 에 저장한다.

- 호스팅 콜드 스타트·서버 오류가 걱정될 때 정적 호스트(Cloudflare Pages, GitHub Pages,
  S3 등)에 dist/ 를 그대로 올리면 서버 없이도 첫 HTML·OG·동별 URL·JS 동 전환(정적 JSON)이 동작한다.
- 사용:  python3 scripts/export_static.py
- 로컬 확인:  cd dist && python3 -m http.server 8080
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from genrank_daegu import create_app  # noqa: E402
from genrank_daegu import data as D  # noqa: E402
from urllib.parse import quote  # noqa: E402

DIST = os.path.join(ROOT, "dist")
ALIASES = ["대명동", "범어동", "봉덕동", "만촌동", "수성동"]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)
    app = create_app({"SITE_URL": ""})
    c = app.test_client()
    snap = D.get_snapshot()

    pages = {"/": "index.html", "/dong": "dong/index.html", "/c": "c/index.html", "/about": "about/index.html"}
    for d in snap["dongs"]:
        pages[f"/dong/{d['dong']}"] = f"dong/{d['dong']}/index.html"
    for a in ALIASES:
        if D.find_dong(snap, a):
            pages[f"/dong/{a}"] = f"dong/{a}/index.html"
    for cat in snap["regions"]["daegu"]["categories"]:
        if cat.get("key"):
            pages[f"/c/{cat['key']}"] = f"c/{cat['key']}/index.html"

    for url, out in pages.items():
        r = c.get(quote(url))
        if r.status_code != 200:
            print("skip", url, r.status_code)
            continue
        write(os.path.join(DIST, out), r.get_data(as_text=True))
    # 404
    r = c.get(quote("/dong/없는동"))
    write(os.path.join(DIST, "404.html"), r.get_data(as_text=True))

    # API JSON도 정적 파일로 (JS 동 전환용)
    for d in snap["dongs"]:
        r = c.get("/api/dong/" + quote(d["dong"]) + ".json")
        write(os.path.join(DIST, "api", "dong", quote(d["dong"]) + ".json"), r.get_data(as_text=True))
    for a in ALIASES:
        if D.find_dong(snap, a):
            r = c.get("/api/dong/" + quote(a) + ".json")
            write(os.path.join(DIST, "api", "dong", quote(a) + ".json"), r.get_data(as_text=True))
    r = c.get("/api/dongs.json")
    write(os.path.join(DIST, "api", "dongs.json"), r.get_data(as_text=True))
    r = c.get("/healthz")
    write(os.path.join(DIST, "healthz.json"), r.get_data(as_text=True))
    r = c.get("/sitemap.xml")
    write(os.path.join(DIST, "sitemap.xml"), r.get_data(as_text=True))
    r = c.get("/robots.txt")
    write(os.path.join(DIST, "robots.txt"), r.get_data(as_text=True))

    shutil.copytree(os.path.join(ROOT, "genrank_daegu", "static"), os.path.join(DIST, "static"))
    print("static export ->", DIST, "pages:", len(pages))


if __name__ == "__main__":
    main()
