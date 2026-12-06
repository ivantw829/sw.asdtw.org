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

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "assets" / "og"
COVER = ROOT / "static" / "assets" / "og-cover.jpg"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("google-chrome-stable") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]

W, H = 1200, 630

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@500;700;900&family=Noto+Serif+TC:wght@700;900&display=block');
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1200px; height: 630px; overflow: hidden; }
body {
  display: flex; background: #111d3b; color: #f7f4eb;
  font-family: "Noto Sans TC", "PingFang TC", sans-serif;
  -webkit-font-smoothing: antialiased;
}
.cover { width: 630px; height: 630px; flex: none; position: relative; }
.cover img { width: 100%; height: 100%; display: block; }
.cover::after {  /* 封面與資訊欄交界的芥末黃細線 */
  content: ""; position: absolute; top: 0; right: 0; width: 6px; height: 100%; background: #f5bc38;
}
.panel {
  flex: 1; position: relative; padding: 52px 52px 44px 50px;
  display: flex; flex-direction: column; overflow: hidden;
  background:
    radial-gradient(circle at 100% 0%, rgba(245,188,56,.16), transparent 46%),
    linear-gradient(160deg, #162a5c 0%, #111d3b 62%);
}
.watermark {
  position: absolute; right: -36px; bottom: -92px; font: 900 360px/1 "Noto Serif TC", serif;
  color: #f7f4eb; opacity: .05; pointer-events: none;
}
.kicker {
  display: flex; align-items: center; gap: 12px;
  font-weight: 700; font-size: 19px; letter-spacing: .16em; color: #f5bc38;
}
.kicker .dot { width: 8px; height: 8px; border-radius: 50%; background: #f5bc38; }
.kicker .muted { color: #c4cbe0; letter-spacing: .08em; font-weight: 500; }
.kicker .sep { width: 2px; height: 18px; background: rgba(196,203,224,.45); margin: 0 4px; }
.show { margin-top: 30px; font: 900 58px/1.12 "Noto Serif TC", serif; letter-spacing: .02em; }
.show.small { margin-top: 26px; font-size: 26px; color: #c4cbe0; font-weight: 700; letter-spacing: .06em; }
.rule { margin: 26px 0 24px; width: 72px; height: 6px; background: #f5bc38; }
.quote { font: 700 32px/1.45 "Noto Serif TC", serif; color: #f7f4eb; }
.sub { margin-top: 14px; font-size: 20px; line-height: 1.6; color: #c4cbe0; font-weight: 500; }
.ep-title { font: 900 50px/1.25 "Noto Serif TC", serif; color: #f7f4eb; text-wrap: balance; word-break: keep-all; overflow-wrap: anywhere; }
.ep-title.long { font-size: 42px; }
.ep-title.xlong { font-size: 36px; }
.hosts { margin-top: 18px; font-size: 21px; color: #c4cbe0; font-weight: 500; }
.hosts b { color: #f7f4eb; font-weight: 700; }
.foot { margin-top: auto; position: relative; }
.wave { display: flex; align-items: center; gap: 5px; height: 46px; margin-bottom: 18px; }
.wave i { display: block; width: 6px; border-radius: 3px; background: #f5bc38; }
.wave i.dim { background: rgba(245,188,56,.35); }
.url-row { display: flex; align-items: center; justify-content: space-between; }
.cta {
  display: inline-flex; align-items: center; gap: 10px; padding: 10px 20px 10px 16px;
  background: #f5bc38; color: #111d3b; font-weight: 900; font-size: 20px; border-radius: 999px;
}
.cta svg { width: 18px; height: 18px; }
.url { font-weight: 700; font-size: 20px; letter-spacing: .04em; color: #f7f4eb; }
"""

# 固定的波形高度（看起來像音訊波形，又不會每次產生都不同）
WAVE = [10, 18, 30, 22, 40, 34, 46, 28, 16, 24, 38, 44, 30, 20, 12, 22, 36, 42, 26, 14,
        20, 32, 40, 30, 18, 10, 16, 28, 36, 24, 14, 8, 12, 20, 14, 8]
PLAY_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4l15 8-15 8z" fill="#111d3b"/></svg>'


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def wave_html(played_ratio: float) -> str:
    cut = int(len(WAVE) * played_ratio)
    bars = "".join(
        f'<i style="height:{h}px"{"" if i < cut else " class=dim"}></i>' for i, h in enumerate(WAVE)
    )
    return f'<div class="wave">{bars}</div>'


def page(panel: str, cover_uri: str) -> str:
    return f"""<!DOCTYPE html><html lang="zh-Hant-TW"><head><meta charset="utf-8">
<style>{CSS}</style></head><body>
<div class="cover"><img src="{cover_uri}" alt=""></div>
<div class="panel"><div class="watermark">論</div>{panel}</div>
</body></html>"""


def site_panel(site: dict) -> str:
    hosts = " × ".join(h["name"] for h in site["hosts"])
    return f"""
<div class="kicker"><span class="dot"></span>PODCAST<span class="sep"></span><span class="muted">{esc(hosts)}</span></div>
<h1 class="show">{esc(site['site_name'])}</h1>
<div class="rule"></div>
<p class="quote">{esc(site['tagline'])}</p>
<p class="sub">把「從 A 想到 B」的過程完整說清楚，<br>帶給你不一樣的觀點。</p>
<div class="foot">
  {wave_html(0.42)}
  <div class="url-row">
    <span class="cta">{PLAY_SVG}立即收聽</span>
    <span class="url">{esc(site['domain'])}</span>
  </div>
</div>"""


def episode_panel(site: dict, ep: dict) -> str:
    date = ep.get("date_published", "").replace("-", ".")
    meta = "　".join(x for x in [date, ep.get("duration", "")] if x)
    title = ep["title"]
    long_cls = " xlong" if len(title) > 24 else (" long" if len(title) > 14 else "")
    hosts = " × ".join(ep.get("hosts") or [h["name"] for h in site["hosts"]])
    return f"""
<div class="kicker"><span class="dot"></span>{esc(ep['number'])}<span class="sep"></span><span class="muted">{esc(meta)}</span></div>
<p class="show small">{esc(site['site_name'])}</p>
<div class="rule"></div>
<h1 class="ep-title{long_cls}">{esc(title)}</h1>
<p class="hosts">主持　<b>{esc(hosts)}</b></p>
<div class="foot">
  {wave_html(0.3)}
  <div class="url-row">
    <span class="cta">{PLAY_SVG}收聽本集</span>
    <span class="url">{esc(site['domain'])}</span>
  </div>
</div>"""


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
    cover_uri = COVER.as_uri()
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        if not only:
            render(chrome, page(site_panel(site), cover_uri), OUT_DIR / "site.jpg", tmp)
        for ep in episodes:
            if only and ep["slug"] not in only:
                continue
            render(chrome, page(episode_panel(site, ep), cover_uri), OUT_DIR / f"{ep['slug']}.jpg", tmp)


if __name__ == "__main__":
    main(sys.argv[1:])
