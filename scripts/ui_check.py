"""Playwright로 모바일 폭(320·390px) 화면과 상태(로딩/오류/빈 결과)·재방문 장치·업종 페이지를 확인한다."""
import asyncio, json, os, sys
from urllib.parse import quote
from playwright.async_api import async_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5000")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)

async def shot(page, name, full=False):
    await page.screenshot(path=os.path.join(OUT, name), full_page=full)

async def main():
    report = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for w, h, tag in [(390, 844, "390"), (320, 700, "320")]:
            ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, reduced_motion="reduce")
            page = await ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            await page.goto(BASE + "/", wait_until="networkidle")
            await page.wait_for_timeout(900)
            ov = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            report[f"index_{tag}_overflow_px"] = ov
            report[f"index_{tag}_pins"] = await page.locator("#pins-layer .pin").count()
            # 첫 화면(스크롤 전)에 지도가 보이는가 — 사용자·문제 '설명 없이 첫 화면에서 바로 쓰고'
            map_box = await page.evaluate("(() => { const r = document.getElementById('map').getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; })()")
            report[f"index_{tag}_map_visible_in_first_screen_px"] = max(0, min(h, map_box[1]) - max(0, map_box[0]))
            report[f"index_{tag}_my_dong_chip_is_link"] = await page.evaluate("(() => { const el = document.querySelector('#dong-chips .chip-my'); return el.tagName === 'A' && decodeURIComponent(el.getAttribute('href')) === '/dong/두산동'; })()")
            report[f"index_{tag}_source_text"] = await page.evaluate("document.querySelector('.site-head .source-note').textContent.trim()")
            await shot(page, f"index_{tag}.png")
            await shot(page, f"index_{tag}_full.png", full=True)
            if tag == "320":
                # 320px에서 다른 페이지 유형도 가로 넘침 0
                for name, path in [("about", "/about"), ("c_index", "/c"), ("c_page", "/c/places-cafes"), ("dong_page", "/dong/%EB%91%90%EC%82%B0%EB%8F%99")]:
                    await page.goto(BASE + path, wait_until="networkidle")
                    await page.wait_for_timeout(150)
                    report[f"page_{name}_320_overflow_px"] = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                await page.goto(BASE + "/", wait_until="networkidle")
                await page.wait_for_timeout(800)
            if tag == "390":
                # 동 선택(범어3동) → 스탬프/목록 갱신
                await page.locator("#dong-chips [data-dong='범어3동']").first.click()
                await page.wait_for_function("document.getElementById('stamp-count').textContent === '5'", timeout=5000)
                report["after_click_beomeo3_stamp"] = await page.locator("#stamp-count").inner_text()
                report["after_click_beomeo3_dong"] = await page.locator("#stamp-dong").inner_text()
                report["after_click_url"] = page.url
                report["after_click_title"] = await page.title()
                report["after_click_dim_pins"] = await page.locator("#pins-layer .pin.is-dim").count()
                report["after_click_panel_kicker"] = await page.locator(".dp-preview").inner_text()
                report["after_click_remind_href"] = await page.locator("#remind-link").get_attribute("href")
                await shot(page, "index_390_beomeo3.png")
                # 결과 복사 버튼
                await page.locator("#copy-summary").click()
                await page.wait_for_timeout(300)
                report["copy_done_text"] = (await page.locator("#copy-done").inner_text()) if await page.locator("#copy-done").is_visible() else ""
                # 로딩 텍스트 확인 (지연 라우트)
                async def slow(route):
                    await asyncio.sleep(1.2)
                    try:
                        await route.continue_()
                    except Exception:
                        pass
                await page.route("**/api/dong/*.json", slow)
                await page.locator("#dong-chips [data-dong='삼덕동']").first.click()
                await page.wait_for_timeout(250)
                report["loading_visible"] = await page.locator("#status-loading").is_visible()
                report["loading_text"] = await page.locator("#status-loading").inner_text()
                await shot(page, "index_390_loading.png")
                await page.unroute("**/api/dong/*.json")
                await page.wait_for_function("document.getElementById('stamp-count').textContent === '10'", timeout=6000)
                # 오류 상태: API 차단
                async def aborted(route):
                    try:
                        await route.abort()
                    except Exception:
                        pass
                await page.route("**/api/dong/*.json", aborted)
                await page.locator("#dong-chips [data-dong='만촌1동']").first.click()
                await page.wait_for_selector("#status-error:not([hidden])", timeout=5000)
                report["error_visible"] = await page.locator("#status-error").is_visible()
                report["error_text"] = (await page.locator("#status-error").inner_text())[:80]
                await shot(page, "index_390_error.png")
                await page.unroute("**/api/dong/*.json")
                # 빈 결과 동 (봉덕1동: 0곳)
                await page.locator(".dong-all summary").click()
                await page.locator(".dg-link[data-dong='봉덕1동']").click()
                await page.wait_for_function("document.getElementById('stamp-count').textContent === '0'", timeout=5000)
                report["empty_stamp"] = await page.locator("#stamp-count").inner_text()
                report["empty_text"] = (await page.locator("#dp-pins").inner_text())[:80]
                await shot(page, "index_390_zero.png")
                # 2~3위 펼치기
                await page.locator("#toggle-extra").click()
                report["extra_visible"] = await page.locator("#extra-layer").is_visible()
                report["extra_count"] = await page.locator("#extra-layer .pin").count()
                await page.locator("#toggle-extra").click()
                # 핀 클릭 → 상세
                await page.goto(BASE + "/", wait_until="networkidle")
                await page.wait_for_timeout(1500)
                await page.locator("#pins-layer .pin:not(.is-dim)").first.click(force=True)
                report["pin_detail_visible"] = await page.locator("#pin-detail").is_visible()
                report["pin_detail_text"] = (await page.locator("#pin-detail").inner_text())[:120]
                # 재방문 장치: 새로 열면 '지난번 본 동' 칩이 생긴다
                report["recent_dong_chip"] = await page.locator("#recent-dong").inner_text() if await page.locator("#recent-dong").count() else ""
                # 캘린더 알림(.ics)
                resp = await page.request.get(BASE + quote("/dong/봉덕1동/remind.ics"))
                report["ics_status"] = resp.status
                report["ics_content_type"] = resp.headers.get("content-type", "")
                # 카테고리(업종) 페이지
                await page.goto(BASE + "/c", wait_until="networkidle")
                await page.wait_for_timeout(200)
                report["c_index_overflow_px"] = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                report["c_index_links"] = await page.locator(".cat-link").count()
                await shot(page, "c_index_390.png")
                await page.goto(BASE + "/c/services-health-dental", wait_until="networkidle")
                await page.wait_for_timeout(200)
                report["c_page_overflow_px"] = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                await shot(page, "c_dental_390.png", full=True)
                # 동 고정 페이지
                await page.goto(BASE + "/dong/%EB%91%90%EC%82%B0%EB%8F%99", wait_until="networkidle")
                report["dong_page_overflow"] = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                await shot(page, "dong_dusan_390.png", full=True)
            report[f"index_{tag}_console_errors"] = errors
            await ctx.close()
        await browser.close()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    out_path = os.path.join(os.path.dirname(OUT), "ui_check.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

asyncio.run(main())
