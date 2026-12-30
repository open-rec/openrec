"""Language choice, narrow screens and preview safety in the running applications."""
import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("width", [390, 1360])
def test_demo_language_and_layout(browser, clients, width):
    page = browser.new_page(locale="en-GB", viewport={"width": width, "height": 850})
    try:
        page.goto(clients["web"].base)
        expect(page.locator("html")).to_have_attribute("lang", "en")
        tab = page.locator('[data-tab="hot"]')
        expect(tab).to_have_text("Popular")
        tab.click()
        expect(page.locator("#grid .card").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#language").click()
        expect(tab).to_have_text("热门推荐")
        expect(tab).to_have_attribute("aria-pressed", "true")
        page.reload()
        expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
        page.locator("#language").click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
    finally:
        page.close()


def test_console_language_and_navigation(browser, clients):
    page = browser.new_page(locale="en-US")
    try:
        page.goto(clients["console"].base)
        page.locator("nav button").filter(has_text="Online A/B tests").click()
        expect(page.locator("main")).to_contain_text("Runtimes")
        page.locator(".language-switch").click()
        expect(page.locator(".nav-item.active")).to_contain_text("在线AB实验")
        page.reload()
        expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
        page.locator(".language-switch").click()
        expect(page.locator(".nav-item.active")).to_contain_text("Online A/B tests")
    finally:
        page.close()


def test_preview_language_does_not_switch_to_live_traffic(page, clients):
    plan = {"ab_id": "1234abcd", "revision": 3, "scene": "scene_0", "name": "自然语言"}
    requested = []
    page.route("**/api/experiments", lambda r: r.fulfill(json={"available": True, "activeExperiments": [plan]}))

    def serve(route):
        requested.append(route.request.url)
        context = {**plan, "group_id": "B", "source": "preview"} if "ab_id=" in route.request.url else {}
        route.fulfill(json={"userId": "user_0", "scene": "scene_0", "items": [], "context": context})

    page.route("**/api/tab/guess?*", serve)
    page.goto(clients["web"].base)
    page.locator("#experiment").select_option(plan["ab_id"])
    with page.expect_response(lambda result: "group_id=B" in result.url):
        page.locator("#group").select_option("B")
    requested.clear()
    page.locator("#language").click()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator("#reset")).to_be_disabled()
    expect(page.locator("#decision")).to_contain_text("Read-only preview")
    expect(page.locator("#experiment option")).to_contain_text(plan["name"])
    assert requested and all("ab_id=1234abcd" in url and "revision=3" in url and "group_id=B" in url for url in requested)
