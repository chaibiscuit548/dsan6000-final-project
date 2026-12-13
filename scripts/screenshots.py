"""Screenshot the Spark Master UI and a finished job's UI pages (from the history server).

  uvx --with playwright python scripts/screenshots.py MASTER_IP APP_ID [OUT_DIR=figures/spark]

Start the history server first so finished jobs can be viewed:
  ~/spark-4.1.4-bin-hadoop3/sbin/start-history-server.sh   (reads ~/spark-events, port 18080)
"""

import pathlib
import sys

from playwright.sync_api import sync_playwright

master_ip, app_id = sys.argv[1], sys.argv[2]
out = pathlib.Path(sys.argv[3] if len(sys.argv) > 3 else "figures/spark")
out.mkdir(parents=True, exist_ok=True)

pages = {
    "master-ui": f"http://{master_ip}:8080/",
    f"{app_id}-jobs": f"http://localhost:18080/history/{app_id}/jobs/",
    f"{app_id}-stages": f"http://localhost:18080/history/{app_id}/stages/",
    f"{app_id}-executors": f"http://localhost:18080/history/{app_id}/executors/",
    f"{app_id}-sql": f"http://localhost:18080/history/{app_id}/SQL/",
}
with sync_playwright() as p:
    browser = p.chromium.launch()
    for name, url in pages.items():
        # The history server redirects while it first loads an app's event log: retry on a fresh page.
        for attempt in range(4):
            page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=2)
            try:
                page.goto(url, wait_until="networkidle")
                page.wait_for_timeout(1500)
                page.screenshot(path=out / f"{name}.png", full_page=True)
                print(out / f"{name}.png")
                break
            except Exception as e:  # e.g. master already stopped
                err = str(e).splitlines()[0]
            finally:
                page.close()
            page_wait = 3 * (attempt + 1)
            import time; time.sleep(page_wait)
        else:
            print(f"skip {name}: {err}")
    browser.close()
