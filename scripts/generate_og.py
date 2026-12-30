#!/usr/bin/env python3
"""OG 이미지(1200×630)를 빌드 시점에 만들어 static/og/ 에 저장한다.

  - og-default.png        첫 화면·목록·안내 페이지
  - dong/<동>.png         대구 150개 행정동 + 법정동 별칭 5개 (동 페이지마다 그 동의 도장 숫자)
  - cat/<key>.png         대구 89개 업종 (업종 페이지마다 1위 이름)

런타임에는 정적 파일만 서빙하므로 배포 환경에 Pillow·한글 폰트가 없어도 된다.
"""
import json
import os
import re
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP = os.path.join(ROOT, "data", "snapshot.json")
OUT = os.path.join(ROOT, "genrank_daegu", "static", "og")

SANS_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
]
SERIF_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf",
    "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
]

PAPER = (247, 242, 232)
INK = (28, 26, 23)
MUTED = (106, 98, 84)
ACCENT = (168, 52, 42)
LINE = (216, 207, 189)


def _font(cands, size):
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def font(size):
    return _font(SANS_CANDIDATES, size)


def serif(size):
    return _font(SERIF_CANDIDATES, size) if any(os.path.exists(p) for p in SERIF_CANDIDATES) else font(size)


def fit(draw, text, fnt_cands, size, max_w, min_size=20):
    """글자가 max_w를 넘으면 크기를 줄여 한 줄에 맞춘다."""
    while size > min_size:
        f = fnt_cands(size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return fnt_cands(min_size)


def make(path, headline_lines, stamp_num, stamp_label, sub, kicker="GenRank 지역 지수 · 2026-53 주",
         stamp_small="이 동에서 AI가 부른 1위"):
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=INK)
    d.rectangle([70, 70, 86, 86], fill=ACCENT)
    d.text((100, 62), "대구 89, 핀 꽂기", font=font(30), fill=INK)
    d.text((70, 112), kicker, font=font(24), fill=ACCENT)

    max_head_w = W - 70 - 360 if stamp_num is not None else W - 140
    f_head = serif(64)
    lines = headline_lines
    # 긴 제목은 두 줄에 맞게 크기를 줄인다
    while True:
        widths = [d.textlength(t, font=f_head) for t in lines]
        if max(widths) <= max_head_w or f_head.size <= 34:
            break
        f_head = serif(f_head.size - 2)
    y = 186 if len(lines) > 1 else 230
    for ln in lines:
        d.text((70, y), ln, font=f_head, fill=INK)
        y += int(f_head.size * 1.28)

    d.line([70, y + 16, W - 70, y + 16], fill=LINE, width=2)
    f_sub = fit(d, sub, font, 26, W - 140 - (360 if stamp_num is not None else 0))
    d.text((70, y + 36), sub, font=f_sub, fill=MUTED)

    if stamp_num is not None:
        sx, sy, sw, sh = W - 330, 150, 250, 250
        d.rectangle([sx, sy, sx + sw, sy + sh], outline=ACCENT, width=8)
        d.rectangle([sx + 12, sy + 12, sx + sw - 12, sy + sh - 12], outline=ACCENT, width=2)
        f_small = fit(d, stamp_small, font, 20, sw - 28, min_size=14)
        d.text((sx + sw / 2, sy + 34), stamp_small, font=f_small, fill=ACCENT, anchor="mm")
        d.text((sx + sw / 2, sy + 130), str(stamp_num), font=font(104), fill=ACCENT, anchor="mm")
        f_lab = fit(d, stamp_label, font, 28, sw - 24)
        d.text((sx + sw / 2, sy + 206), stamp_label, font=f_lab, fill=ACCENT, anchor="mm")
    img.save(path, "PNG", optimize=True)


def main():
    snap = json.load(open(SNAP, encoding="utf-8"))
    os.makedirs(os.path.join(OUT, "dong"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "cat"), exist_ok=True)

    st = snap["stats"]["daegu"]
    make(os.path.join(OUT, "og-default.png"),
         ["AI가 아는 대구는", "수성구뿐"], "89", "개 업종 1위 핀",
         f"1위 위치 확인 {st['top1_matched']}곳 중 중구·수성구 66.7% · 출처 GenRank.com",
         stamp_small="대구 89개 업종 1위")

    n = 0
    for d in snap["dongs"]:
        cnt = d["top1_count"]
        near = d["nearest5"][0] if d.get("nearest5") else None
        if cnt > 0:
            sub = f"가까운 1위: {near['category']} {near['name']}" if near else "GenRank.com 2026-53 주"
            label = f"곳 · {d['district']}"
        else:
            sub = (f"가까운 1위: {near['category']} {near['name']} ({near['walk_min']}분)" if near
                   else "GenRank.com 2026-53 주")
            label = f"곳 · {d['district']}"
        make(os.path.join(OUT, "dong", f"{d['dong']}.png"),
             [f"{d['dong']}에서", "AI가 부른 1위"], cnt, label, sub,
             stamp_small="이 동에서 AI가 부른 1위")
        n += 1

    # 법정동 별칭 페이지
    aliases = {"대명동": "대명", "범어동": "범어", "봉덕동": "봉덕", "만촌동": "만촌", "수성동": "수성"}
    for alias, base in aliases.items():
        members = [d for d in snap["dongs"] if d["dong"].startswith(base)]
        if not members:
            continue
        cnt = sum(d["top1_count"] for d in members)
        make(os.path.join(OUT, "dong", f"{alias}.png"),
             [f"{alias}에서", "AI가 부른 1위"], cnt, f"곳 · {members[0]['district']}",
             " · ".join(m["dong"] for m in members[:4]) + (" 등" if len(members) > 4 else ""),
             stamp_small="법정동 묶음 · AI가 부른 1위")
        n += 1

    # 업종 페이지
    c = 0
    for cat in snap["regions"]["daegu"]["categories"]:
        if not cat.get("key") or not cat["items"]:
            continue
        top = cat["items"][0]
        pl = top.get("place")
        where = f"{pl['district']} {pl['dong']}" if pl else "위치 미확인"
        sub = f"1위 {top['name']} ({top['score']:.1f}) · {where} · 출처 GenRank.com"
        make(os.path.join(OUT, "cat", f"{cat['key']}.png"),
             [cat["name"], "AI가 부른 1~3위"], None, "", sub,
             kicker=f"GenRank 대구 지역 지수 · 2026-53 주 · {cat['group']}",
             stamp_small="")
        c += 1
    print("og images: default 1 + dong", n, "+ cat", c, "=", 1 + n + c)


if __name__ == "__main__":
    main()
