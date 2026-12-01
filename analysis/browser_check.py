import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:19899/"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(BASE)
    page.wait_for_function("document.querySelectorAll('select#batches option').length > 1")
    page.select_option("#batches", index=1)
    page.wait_for_selector("#desk:not([hidden])")
    # open the saved B-240ms report
    report_options = page.eval_on_selector_all("#reports option", "els => els.map(e => [e.value, e.textContent])")
    target = next(v for v, t in report_options if "B-240ms" in t)
    page.select_option("#reports", target)
    page.wait_for_selector("#cardIssue:not([hidden])")
    # zone select should offer only 8px+ zones
    zones = page.eval_on_selector_all("#cardZones option", "els => els.map(e => e.textContent)")
    print("card zone options:", zones)
    page.select_option("#cardZones", label="Right field · 264 px wide")
    page.click("#issueCard")
    page.wait_for_selector("#cardDialog[open]")
    evidence = page.eval_on_selector_all("#cardEvidence tr",
        "rows => rows.map(r => Array.from(r.cells).map(c => c.textContent))")
    print("evidence rows:", evidence)
    identity = page.eval_on_selector_all("#cardIdentity dt, #cardIdentity dd",
        "els => els.map(e => e.textContent)")
    print("identity pairs:", list(zip(identity[::2], identity[1::2])))

    def adjudicate(start, end, allowance):
        page.evaluate("document.getElementById('claimResult').textContent = ''")
        page.fill("#claimStart", str(start))
        page.fill("#claimEnd", str(end))
        page.fill("#claimAllowance", str(allowance))
        page.click("#adjudicate")
        page.wait_for_function("document.getElementById('claimResult').textContent.length > 0")
        text = page.text_content("#claimResult")
        cls = page.get_attribute("#claimResult", "class")
        return cls.split()[-1], text

    print("\n1:", adjudicate(6, 8, 0))
    print("2:", adjudicate(3, 5, 0))
    print("3:", adjudicate(3, 4, 1))
    # reopening an existing card from the report list selector
    page.click("#cardDialog .cancel")
    page.wait_for_function("!document.getElementById('cardDialog').open")
    page.select_option("#cards", index=1)
    page.wait_for_function("document.getElementById('cardDialog').open")
    print("\nreopened card evidence:", page.eval_on_selector_all("#cardEvidence tr",
        "rows => rows.map(r => Array.from(r.cells).map(c => c.textContent))"))
    print("page errors:", errors)
    assert not errors
    browser.close()
print("browser flow ok")
