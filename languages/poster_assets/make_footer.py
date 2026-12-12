"""Draws the poster footer (social icons + website) from footer.html with a headless browser, once.
Run: cd /tmp && PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright HOME=/tmp python3 <this file>"""
import os
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "footer.html")).read()
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox", "--allow-file-access-from-files"])
    for lang, follow in (("en", "Follow"), ("hi", "सोशल मीडिया पर")):
        f = os.path.join(HERE, f"_footer_{lang}.html")
        open(f, "w").write(src.replace("__FOLLOW__", follow))
        g = b.new_page(viewport={"width": 1080, "height": 150}, device_scale_factor=1)
        g.goto("file://" + f); g.wait_for_timeout(400)
        g.locator(".f").screenshot(path=os.path.join(HERE, f"footer-{lang}.png"), omit_background=True)
        os.remove(f)
