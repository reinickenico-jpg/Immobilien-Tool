"""Browser-Smoke-Test; Screenshots dienen der visuellen Review, nicht als Pixelbaseline."""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8501"


def main():
    if not os.environ.get("IMMO_DATEN"):
        raise RuntimeError("IMMO_DATEN muss auf einen isolierten Testordner zeigen.")
    out = Path("ui-screenshots")
    out.mkdir(exist_ok=True)
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.headless=true",
            "--server.address=127.0.0.1",
            "--server.port=8501",
        ]
    )
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(URL + "/_stcore/health", timeout=2) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("Streamlit nicht erreichbar")
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (1440, 1024, 390):
                for theme in ("light", "dark"):
                    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                    page.goto(URL)
                    page.get_by_role("heading", name="Investment Analytics Center").wait_for(timeout=60000)
                    page.get_by_text("Noch keine gespeicherten Analysen", exact=False).wait_for()
                    page.screenshot(path=str(out / f"dashboard-{width}-{theme}.png"), full_page=True)
                    assert page.locator('[data-testid="stException"]').count() == 0
                    page.close()
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)


if __name__ == "__main__":
    main()
