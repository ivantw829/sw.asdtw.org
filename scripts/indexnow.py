#!/usr/bin/env python3
"""
部署後通知 IndexNow（Bing 等搜尋引擎）哪些網頁有更新。
只送 sitemap.xml 裡 lastmod 是今天或昨天（臺灣時間）的網址，沒有更新就不送。Google 不支援 IndexNow。

用法：
  python3 scripts/indexnow.py            # 讀線上的 sitemap 並送出
  python3 scripts/indexnow.py --dry-run  # 只列出會送出的網址
"""

from __future__ import annotations

import argparse
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ENDPOINT = "https://api.indexnow.org/indexnow"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def recent_urls(sitemap: bytes) -> list[str]:
    today = datetime.now(timezone(timedelta(hours=8))).date()
    recent = {today.isoformat(), (today - timedelta(days=1)).isoformat()}
    return [
        url.findtext("s:loc", "", NS)
        for url in ET.fromstring(sitemap).findall("s:url", NS)
        if url.findtext("s:lastmod", "", NS) in recent
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Notify IndexNow of recently updated pages.")
    parser.add_argument("--dry-run", action="store_true", help="只列出網址，不送出")
    parser.add_argument("--sitemap", type=Path, help="改讀本機的 sitemap.xml")
    args = parser.parse_args()

    site = json.loads((ROOT_DIR / "data" / "site.json").read_text(encoding="utf-8"))
    base, key = site["base_url"].rstrip("/"), site.get("indexnow_key")
    if not key:
        print("site.json 沒有 indexnow_key，略過。")
        return

    if args.sitemap:
        sitemap = args.sitemap.read_bytes()
    else:
        with urllib.request.urlopen(f"{base}/sitemap.xml", timeout=30) as res:
            sitemap = res.read()

    urls = recent_urls(sitemap)
    print("\n".join(urls) or "最近兩天沒有更新的網頁。")
    if args.dry_run or not urls:
        return

    body = json.dumps(
        {"host": site["domain"], "key": key, "keyLocation": f"{base}/{key}.txt", "urlList": urls}
    ).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=body, headers={"Content-Type": "application/json; charset=utf-8"}
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        print(f"IndexNow 回應：{res.status}")


if __name__ == "__main__":
    main()
