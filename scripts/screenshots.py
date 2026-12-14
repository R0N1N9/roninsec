#!/usr/bin/env python3
"""Regenerate the README screenshots in docs/screenshots/ from the current site.

    pip install playwright pillow && playwright install chromium
    python3 scripts/screenshots.py [--cti PATH]

Serves this folder on a free loopback port and photographs the home page, the Pillars &
Projects section, the Digital OPSEC pillar and the /cti page at desktop and phone sizes. The /cti page shows a
made-up DEMO feed and report (answered in the browser instead of the real feed on
raw.githubusercontent.com), so no published finding appears in a README. The Spotify
embed is blocked. With --cti PATH the two /cti pictures are also copied into that
checkout of R0N1N9/cti (its docs/screenshots/). Pillow, when installed, cuts each PNG to
256 colours, which keeps it small and leaves no metadata in it.

SCREENSHOT_CHROMIUM=/path/to/chrome uses that browser instead of Playwright's own.
"""
from __future__ import annotations

import argparse
import functools
import io
import json
import os
import shutil
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
DESKTOP = {"width": 1360, "height": 900}
PHONE = {"width": 390, "height": 844}
RAW = "https://raw.githubusercontent.com/R0N1N9/cti/main/"
DEMO_MD = RAW + "reports/2026/CTI-2026-9001-demo-nightloader-delivery-cluster.md"

DEMO_FEED = {"schema_version": 1, "generated_at": "2026-12-14T06:00:00Z", "bundle": RAW + "stix/all.stix.json", "reports": [
    {"id": "CTI-2026-9001", "title": "DEMO: NightLoader delivery infrastructure sharing one address (3 assets)",
     "type": "Infrastructure", "confidence": "moderate", "status": "active", "published": "2026-12-13", "updated": "2026-12-14",
     "summary": "Made-up example for the README. Three .example domains resolve to the same documentation address and serve the same page title. No tracked publication covers them.",
     "tags": ["malware", "loader"], "tlp": "CLEAR", "indicator_count": 4, "url": "https://roninsec.org/cti/?r=CTI-2026-9001",
     "report": DEMO_MD, "files": {"stix": RAW + "demo.stix.json", "iocs_csv": RAW + "demo.iocs.csv", "yara": RAW + "demo.yar"},
     "trail": [], "evidence": []},
    {"id": "CTI-2026-9002", "title": "DEMO: CVE-2026-30001 exploitation in Acme FileShare before KEV listing",
     "type": "Vulnerability exploitation", "confidence": "high", "status": "active", "published": "2026-12-12", "updated": "2026-12-12",
     "summary": "Made-up example for the README. Honeypot and scanner signals point to exploitation of a fictional product's flaw that is not yet in CISA KEV.",
     "tags": [], "tlp": "CLEAR", "indicator_count": 2, "url": "https://roninsec.org/cti/?r=CTI-2026-9002",
     "report": DEMO_MD, "files": {"stix": RAW + "demo.stix.json"}, "trail": [], "evidence": []},
    {"id": "CTI-2026-9003", "title": "DEMO: New extortion brand \"nightforge\" lists five victims",
     "type": "Actor", "confidence": "moderate", "status": "withdrawn", "published": "2026-12-10", "updated": "2026-12-11",
     "summary": "Made-up example for the README, shown withdrawn.", "tags": ["ransomware"], "tlp": "CLEAR", "indicator_count": 0,
     "url": "https://roninsec.org/cti/?r=CTI-2026-9003", "report": DEMO_MD, "files": {}, "trail": [], "evidence": []},
]}
DEMO_REPORT = """# CTI-2026-9001: DEMO: NightLoader delivery infrastructure sharing one address

> Made-up example. Every name, domain and address here is invented or reserved for documentation.

## Bottom line

Three domains that deliver the fictional NightLoader loader resolve to one address and serve the same page.
No tracked publication covers them. Treat them as leads.

## Key judgments

- The three domains are **likely** run by one operator (moderate confidence): same address, certificate and page title.
- The cluster is **probably** new: the earliest sighting is two days old.

## Indicators

| Type | Value | First seen |
| :--- | :--- | :--- |
| domain | nl-cdn-one[.]example | 2026-12-10 |
| domain | nl-cdn-two[.]example | 2026-12-10 |
| domain | nl-cdn-six[.]example | 2026-12-11 |
| ipv4 | 203.0.113[.]10 | 2026-12-10 |

## Detection

```yara
rule DEMO_NightLoader_Delivery_Title
{
    strings:
        $t = "Brightwave Update Service" ascii wide
    condition:
        $t
}
```

## Recommended actions

1. Search proxy and DNS logs for the three domains since 2026-12-01.
2. Block the address at the edge after checking it in your own environment.
"""


def save(page, name: str) -> Path:
    raw = page.screenshot()
    path = OUT / name
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(raw)).convert("RGB").quantize(256, method=Image.Quantize.FASTOCTREE)
        img.save(path, optimize=True)
    except ImportError:
        path.write_bytes(raw)
    print(f"  {path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")
    return path


def route_demo(ctx) -> None:
    ctx.route(RAW + "feed.json", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(DEMO_FEED)))
    ctx.route(DEMO_MD, lambda r: r.fulfill(status=200, content_type="text/plain", body=DEMO_REPORT))
    ctx.route("https://open.spotify.com/**", lambda r: r.abort())


def main() -> int:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cti", help="a checkout of R0N1N9/cti to copy the /cti pictures into")
    args = ap.parse_args()

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    OUT.mkdir(parents=True, exist_ok=True)
    exe = os.environ.get("SCREENSHOT_CHROMIUM")
    cti_shots = []
    with sync_playwright() as p:
        browser = p.chromium.launch(**({"executable_path": exe} if exe else {}))
        for view, suffix in ((DESKTOP, ""), (PHONE, "-phone")):
            phone = view is PHONE
            ctx = browser.new_context(viewport=view, device_scale_factor=2 if phone else 1, is_mobile=phone,
                                      has_touch=phone, service_workers="block", reduced_motion="reduce")
            route_demo(ctx)
            page = ctx.new_page()
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_timeout(1500)
            save(page, f"home{suffix}.png")
            page.evaluate("document.querySelector('#pillars').scrollIntoView()")
            page.wait_for_timeout(1200)
            save(page, f"pillars{suffix}.png")
            if not phone:
                page.evaluate("document.querySelector('#future').scrollIntoView()")
                page.wait_for_timeout(1200)
                save(page, "digital-opsec.png")
            page.goto(base + "/cti/", wait_until="networkidle")
            page.wait_for_timeout(1200)
            shot = save(page, f"cti{suffix}.png")
            if not phone:
                cti_shots.append(shot)
            if not phone:
                page.goto(base + "/cti/?r=CTI-2026-9001", wait_until="networkidle")
                page.wait_for_timeout(1200)
                cti_shots.append(save(page, "cti-report.png"))
            ctx.close()
        browser.close()
    server.shutdown()
    if args.cti:
        dest = Path(args.cti) / "docs" / "screenshots"
        dest.mkdir(parents=True, exist_ok=True)
        for shot in cti_shots:
            shutil.copy2(shot, dest / shot.name)
            print(f"  copied to {dest / shot.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
