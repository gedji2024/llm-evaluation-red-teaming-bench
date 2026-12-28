"""Take the dashboard picture of the README. Usage: python ops/screenshot.py FROM_MINUTES   (needs playwright)"""

import sys

from playwright.sync_api import sync_playwright

URL = f"http://127.0.0.1:3000/d/assistant?kiosk&theme=light&from=now-{sys.argv[1]}m&to=now"
with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 1500, "height": 900})
    page.goto(URL)
    page.wait_for_timeout(9000)
    page.screenshot(path="docs/dashboard.png")
