#!/usr/bin/env python3
"""產生社群分享預覽圖（Open Graph／Twitter，1200×630）。

GitHub Actions 部署時會在 build.py 之前自動執行，產出的圖不提交進 repo。
本機想預覽時也可手動執行（需要 Google Chrome／Chromium、網路以載入 Noto 字型，
以及 macOS 內建 sips 或 Python 套件 Pillow 其一，用來縮圖轉 JPG）：

    python3 scripts/make_og.py            # 產生全站預覽圖與所有單集預覽圖
    python3 scripts/make_og.py ep1        # 只產生指定單集

輸出：
    static/assets/og/site.jpg     全站預設預覽圖
    static/assets/og/<slug>.jpg   單集預覽圖（build.py 找得到就會自動套用）
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build import chapter_spans

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "assets" / "og"
ASSETS = ROOT / "static" / "assets"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("google-chrome-stable") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]

W, H = 1200, 630

# 與網站同一套視覺：奶黃與深藍、特粗黑體（節目名大標用襯線體）、兩位主持人的肖像、A→B 章節線
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@125,800&family=Noto+Sans+TC:wght@700;900&family=Noto+Serif+TC:wght@900&display=block');
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1200px; height: 630px; overflow: hidden; }
body {
  position: relative; background: #f3e5bd; color: #2f3a60;
  font: 700 24px/1.5 "Noto Sans TC", "PingFang TC", sans-serif;
  -webkit-font-smoothing: antialiased;
}
.num { font-family: "Archivo", sans-serif; font-weight: 800; font-stretch: 125%; }
.host { position: absolute; bottom: 0; display: block; }
.site .left { left: 0; width: 400px; }
.site .right { right: 0; width: 400px; }
.site .text { position: absolute; left: 310px; top: 44px; width: 580px; }
.site h1 { font-family: "Noto Serif TC", "Songti TC", serif; font-size: 143px; line-height: 1.08; font-weight: 900; }
.site h1 span { display: block; white-space: nowrap; }
.site h1 span + span { text-align: right; }
.site .tagline { margin-top: 14px; font-size: 36px; font-weight: 900; text-align: center; white-space: nowrap; }
.site .url { position: absolute; left: 0; right: 0; bottom: 34px; text-align: center; font-size: 26px; }
.ep .text { position: absolute; left: 56px; top: 44px; width: 1088px; }
.ep .show { display: flex; justify-content: space-between; font-size: 28px; font-weight: 900; }
.ep .no { margin-top: 26px; font-size: 64px; line-height: 1; }
.ep h1 { margin-top: 10px; font-weight: 900; line-height: 1.12; text-wrap: balance; }
.ep .bar {
  position: absolute; left: 0; right: 0; bottom: 0; height: 226px; padding: 34px 56px 0;
  background: #2f3a60; color: #fff;
}
.line { display: flex; align-items: center; gap: 14px; color: #eac874; }
.line b { font-size: 60px; line-height: 1; }
.line span { flex: 1; display: flex; gap: 5px; }
.line i { flex: 1 1 0; height: 20px; background: #eac874; }
.ends { display: flex; justify-content: space-between; gap: 40px; margin-top: 10px; font-size: 27px; line-height: 1.4; }
.ends span { max-width: 520px; text-wrap: balance; }
.ends span + span { text-align: right; }
"""


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def page(kind: str, content: str) -> str:
    return f"""<!DOCTYPE html><html lang="zh-Hant-TW"><head><meta charset="utf-8">
<style>{CSS}</style></head><body class="{kind}">{content}</body></html>"""


def site_card(site: dict) -> str:
    name = site["site_name"]
    cut = name.find("的") if "的" in name else len(name)
    return f"""
<img class="host left" src="{(ASSETS / 'host-mawei.png').as_uri()}" alt="">
<img class="host right" src="{(ASSETS / 'host-yifan.png').as_uri()}" alt="">
<div class="text">
  <h1><span>{esc(name[:cut])}</span><span>{esc(name[cut:])}</span></h1>
  <p class="tagline">{esc(site['tagline'])}</p>
</div>
<p class="url">{esc(site['domain'])}</p>"""


def episode_card(site: dict, ep: dict) -> str:
    title = ep["title"]
    size = 128 if len(title) <= 8 else 104 if len(title) <= 10 else 80 if len(title) <= 26 else 64
    spans = [ch for ch in chapter_spans(ep) if not ch["title"].startswith(("開場", "結尾"))]
    line = ""
    if len(spans) >= 2:
        segments = "".join(f'<i style="flex-grow:{ch["length"]}"></i>' for ch in spans)
        line = f"""
  <div class="line"><b class="num">A</b><span>{segments}</span><b class="num">B</b></div>
  <p class="ends"><span>{esc(spans[0]['title'])}</span><span>{esc(spans[-1]['title'])}</span></p>"""
    return f"""
<div class="text">
  <p class="show"><span>{esc(site['site_name'])}</span><span>{esc(site['domain'])}</span></p>
  <p class="num no">{esc(ep['number'])}</p>
  <h1 style="font-size:{size}px">{esc(title)}</h1>
</div>
<div class="bar">{line}</div>"""


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if c and Path(c).exists():
            return c
    sys.exit("找不到 Google Chrome／Chromium，無法產生預覽圖。")


def to_jpeg(png: Path, out_jpg: Path) -> None:
    """把 2 倍解析度的截圖縮回 1200×630 並轉成 JPG（文字邊緣更銳利）。"""
    try:
        from PIL import Image  # GitHub Actions 上使用 Pillow
    except ImportError:
        Image = None
    if Image is not None:
        with Image.open(png) as im:
            im.convert("RGB").resize((W, H), Image.LANCZOS).save(
                out_jpg, "JPEG", quality=88, optimize=True, progressive=True
            )
        return
    if shutil.which("sips"):  # macOS 內建
        subprocess.run(
            ["sips", "-z", str(H), str(W), "-s", "format", "jpeg", "-s", "formatOptions", "88",
             str(png), "--out", str(out_jpg)],
            check=True, capture_output=True,
        )
        return
    sys.exit("需要 Pillow（pip install pillow）或 macOS 的 sips 才能輸出 JPG。")


def render(chrome: str, html_text: str, out_jpg: Path, tmp: Path) -> None:
    src = tmp / f"{out_jpg.stem}.html"
    png = tmp / f"{out_jpg.stem}.png"
    src.write_text(html_text, encoding="utf-8")
    cmd = [
        chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=2", f"--window-size={W},{H}",
        "--virtual-time-budget=15000", "--allow-file-access-from-files",
        f"--screenshot={png}", src.as_uri(),
    ]
    if sys.platform.startswith("linux"):  # CI 容器內 Chrome 需要關閉沙箱
        cmd[1:1] = ["--no-sandbox", "--disable-dev-shm-usage"]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    if not png.exists():
        sys.exit(f"Chrome 沒有產生截圖：{png}")
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    to_jpeg(png, out_jpg)
    print(f"✓ {out_jpg.relative_to(ROOT)}")


def main(argv: list[str]) -> None:
    site = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8"))
    episodes = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / "content" / "episodes").glob("*/meta.json"))
    ]
    only = set(argv)
    chrome = find_chrome()
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        if not only:
            render(chrome, page("site", site_card(site)), OUT_DIR / "site.jpg", tmp)
        for ep in episodes:
            if only and ep["slug"] not in only:
                continue
            render(chrome, page("ep", episode_card(site, ep)), OUT_DIR / f"{ep['slug']}.jpg", tmp)


if __name__ == "__main__":
    main(sys.argv[1:])
