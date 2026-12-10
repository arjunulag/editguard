"""Download the public cancer.gov patient pages used in the benchmark.

cancer.gov is run by the US National Cancer Institute; its text is in the
public domain. Pages are cached in data/raw/ (not committed) and the list of
URLs, fetch dates and hashes goes in results/pages.json."""
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
URLS = ROOT / "scripts" / "urls.txt"
OUT = ROOT / "results" / "pages.json"
HEADERS = {"User-Agent": "editguard-research/0.1 (student project; polite single-thread fetch)"}


def slug(url: str) -> str:
    return url.rstrip("/").split("cancer.gov/")[-1].replace("/", "__")


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = {m["url"]: m for m in json.loads(OUT.read_text())} if OUT.exists() else {}
    urls = [u.strip() for u in URLS.read_text().splitlines() if u.strip() and not u.startswith("#")]
    manifest = []
    for url in urls:
        path = RAW / f"{slug(url)}.html"
        fetched = old.get(url, {}).get("fetched", str(date.today()))
        if not path.exists():
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code != 200 or "<article" not in r.text:
                print(f"skip {url}: HTTP {r.status_code}", file=sys.stderr)
                continue
            path.write_text(r.text, encoding="utf-8")
            fetched = str(date.today())
            time.sleep(1.0)
        html = path.read_text(encoding="utf-8")
        manifest.append({"url": url, "file": path.name, "fetched": fetched,
                         "sha256": hashlib.sha256(html.encode()).hexdigest()[:16]})
        print(f"ok   {url}")
    OUT.write_text(json.dumps(manifest, indent=1))
    print(f"{len(manifest)} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
