"""Browser test of the main flows against the production build. See README."""
import os
import sys

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("BASE_URL", "http://localhost:4173")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: "Content Security Policy" in m.text and problems.append(m.text))

    def shot(name, **kwargs):
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/{name}.png", **kwargs)

    def nav(name):
        page.get_by_role("link", name=name).click()

    def sign_out():
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("button", name="Sign in")).to_be_visible()

    def saved():
        page.get_by_role("button", name="Save").click()
        expect(page.get_by_role("dialog")).to_have_count(0)

    page.goto(BASE)
    page.get_by_role("button", name="owner").click()
    expect(page.get_by_text("Daily sales")).to_be_visible()
    shot("dashboard", full_page=True)

    # The session survives a reload, and no token is left in browser storage.
    page.reload()
    expect(page.get_by_text("Gross profit, 14 days")).to_be_visible()
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert "franchiseos" not in page.evaluate("document.cookie")

    nav("New bill")
    page.get_by_role("button", name="Coffee powder").click()
    page.get_by_role("button", name="Masala tea").click()
    page.get_by_role("button", name="Add one Coffee powder 250 g").click()
    shot("billing")
    page.get_by_role("button", name="Create invoice").click()
    expect(page.get_by_role("heading", name="Invoice #43")).to_be_visible()
    expect(page.get_by_text("₹510.00")).to_be_visible()
    shot("invoice")
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Cancel invoice").click()
    expect(page.get_by_text("cancelled", exact=True)).to_be_visible()

    nav("Inventory")
    page.get_by_role("button", name="Purchase or correction").click()
    page.get_by_label("Quantity").fill("5")
    page.get_by_label("Cost per unit").fill("41.50")
    saved()
    page.get_by_role("button", name="Transfer").click()
    page.get_by_label("Quantity").fill("2")
    saved()
    page.get_by_role("button", name="History").click()
    with page.expect_download():
        page.get_by_role("button", name="Export CSV").click()

    nav("Suppliers")
    page.get_by_role("button", name="Add supplier").click()
    page.get_by_label("Supplier name").fill("Sample Dairy")
    saved()
    expect(page.get_by_text("Sample Dairy")).to_be_visible()
    nav("Audit log")
    expect(page.get_by_text("cancelled invoice")).to_be_visible()

    sign_out()
    page.reload()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible()
    page.get_by_role("button", name="staff").click()
    expect(page.get_by_text("Daily sales")).to_be_visible()
    expect(page.get_by_text("Gross profit, 14 days")).to_have_count(0)
    expect(page.get_by_role("link", name="Suppliers")).to_have_count(0)

    page.set_viewport_size({"width": 390, "height": 800})
    for name in ("Dashboard", "New bill", "Invoices", "Inventory"):
        nav(name)
        page.wait_for_load_state("networkidle")
        overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        if overflow > 0:
            problems.append(f"{name} overflows by {overflow}px")
    nav("New bill")
    expect(page.get_by_role("button", name="Coffee powder")).to_be_visible()
    shot("mobile")

    assert not problems, problems
    browser.close()
print("E2E OK")
