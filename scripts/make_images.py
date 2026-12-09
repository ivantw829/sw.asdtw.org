#!/usr/bin/env python3
"""由母檔產生網站用的多尺寸圖片（WebP／JPG／PNG）。

母檔更新時在本機手動執行一次，並把產出的檔案一起提交進 repo
（部署流程不會執行這支腳本，build.py 只負責引用產出的檔案）：

    pip install pillow
    python3 scripts/make_images.py

輸出（皆位於 static/assets/）：
    cover-400.webp / cover-800.webp   首頁與分享頁封面（srcset 用）
    cover-400.jpg                     不支援 WebP 時的小尺寸後備（cover-800.jpg 為既有檔案）
    asdtw-logo-440.webp               頁尾 Powered by 標誌（顯示 220px 的 2 倍）
    icon-192.png / icon-512.png       web manifest 用圖示
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "static" / "assets"
COVER_SOURCE = ROOT / "brand" / "Podcast_4000x4000.png"
ICON_SOURCE = ROOT / "brand" / "icon.png"
LOGO_SOURCE = ASSETS / "asdtw-logo.png"


def resized(img: Image.Image, width: int) -> Image.Image:
    height = round(img.height * width / img.width)
    return img.resize((width, height), Image.LANCZOS)


def main() -> None:
    cover = Image.open(COVER_SOURCE).convert("RGB")
    for size in (400, 800):
        resized(cover, size).save(ASSETS / f"cover-{size}.webp", "WEBP", quality=82, method=6)
    resized(cover, 400).save(
        ASSETS / "cover-400.jpg", "JPEG", quality=82, optimize=True, progressive=True
    )

    logo = Image.open(LOGO_SOURCE).convert("RGBA")
    resized(logo, 440).save(ASSETS / "asdtw-logo-440.webp", "WEBP", quality=90, method=6)

    icon = Image.open(ICON_SOURCE).convert("RGB")
    for size in (192, 512):
        resized(icon, size).save(ASSETS / f"icon-{size}.png", "PNG", optimize=True)

    for path in sorted(ASSETS.glob("cover-*")) + sorted(ASSETS.glob("asdtw-logo*")) + sorted(
        ASSETS.glob("icon-*")
    ):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
