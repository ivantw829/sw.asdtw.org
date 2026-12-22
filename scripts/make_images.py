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
    host-mawei.webp / .png            從封面裁出的主持人肖像（透明底，馬尾，貼齊左緣）
    host-yifan.webp / .png            從封面裁出的主持人肖像（透明底，賴奕帆，貼齊右緣）
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "static" / "assets"
COVER_SOURCE = ROOT / "brand" / "Podcast_4000x4000.png"
ICON_SOURCE = ROOT / "brand" / "icon.png"
LOGO_SOURCE = ASSETS / "asdtw-logo.png"


def resized(img: Image.Image, width: int) -> Image.Image:
    height = round(img.height * width / img.width)
    return img.resize((width, height), Image.LANCZOS)


# 封面實際使用的四個顏色
YELLOW, NAVY, BLUE, BROWN = (242, 181, 30), (31, 44, 94), (52, 70, 140), (137, 112, 62)

# 兩張肖像在 4000×4000 母檔中的位置。retouch 依序把多邊形塗成指定顏色：
# 賴奕帆的頭髮左上角被標題「工」字壓掉一塊，先抹掉標題字，再順著頭髮原本的輪廓補回深藍。
PORTRAITS = {
    "mawei": {"box": (0, 1800, 1720, 4000), "seed": (1000, 40), "retouch": []},
    "yifan": {
        "box": (2280, 1880, 4000, 4000),
        "seed": (100, 40),
        "retouch": [
            (YELLOW, [(2280, 1880), (3450, 1880), (3440, 1950), (3270, 2041), (3150, 2130), (3058, 2236), (2280, 2236)]),
            (NAVY, [(3440, 1953), (3520, 1938), (3610, 1935), (3700, 1945), (3800, 1972), (3800, 2000), (3540, 2240),
                    (3056, 2240), (3150, 2128), (3270, 2040)]),
        ],
    },
}
PORTRAIT_WIDTH = 1000

# 網站的配色比封面柔和，肖像輸出時換成 style.css 用的顏色（封面圖本身不變）
SITE_COLORS = {YELLOW: (234, 200, 116), NAVY: (47, 58, 96), BLUE: (99, 115, 160)}


def nearest(palette: list[tuple[int, int, int]], px: tuple[int, int, int]) -> tuple[int, int, int]:
    return min(palette, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, px)))


def quantized(img: Image.Image, palette: list[tuple[int, int, int]]) -> Image.Image:
    """把每個像素換成色盤裡最接近的顏色（封面只有幾色，邊緣的過渡色用快取查表）。"""
    cache: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    data = []
    for px in img.getdata():
        if px not in cache:
            cache[px] = nearest(palette, px)
        data.append(cache[px])
    out = Image.new("RGB", img.size)
    out.putdata(data)
    return out


def cut_portrait(cover: Image.Image, spec: dict) -> Image.Image:
    """從封面裁出一位主持人：去掉黃底與背景字，只留人像本身的三個顏色。"""
    canvas = cover.copy()
    draw = ImageDraw.Draw(canvas)
    for color, polygon in spec["retouch"]:
        draw.polygon(polygon, fill=color)
    crop = canvas.crop(spec["box"])

    # 背景＝從外側連通的黃色與褐色（臉上的黃色被深藍輪廓包住，不會被填到）
    ground = quantized(crop, [YELLOW, NAVY, BLUE, BROWN])
    ground.putdata([YELLOW if px == BROWN else px for px in ground.getdata()])
    marker = (255, 0, 255)
    w, h = ground.size
    ImageDraw.floodfill(ground, spec["seed"], marker)
    # 右側被手臂圍住的一小塊背景，貼著圖片邊緣
    for y in range(int(h * 0.5), int(h * 0.75), 20):
        if spec["box"][2] == 4000 and ground.getpixel((w - 1, y)) == YELLOW:
            ImageDraw.floodfill(ground, (w - 1, y), marker)

    # 只留下與身體相連的部分，順便去掉標題與副標的深藍字
    mask = Image.new("L", (w, h))
    mask.putdata([0 if px == marker else 128 for px in ground.getdata()])
    anchor = (40, h - 20) if spec["box"][0] == 0 else (w - 40, h - 20)
    ImageDraw.floodfill(mask, anchor, 255)
    mask = mask.point(lambda v: 255 if v == 255 else 0)

    figure = quantized(crop, [YELLOW, NAVY, BLUE])
    figure = Image.composite(figure, Image.new("RGB", (w, h), NAVY), mask)  # 邊緣不留黃邊
    figure.putdata([SITE_COLORS[px] for px in figure.getdata()])
    figure.putalpha(mask)
    return resized(figure, PORTRAIT_WIDTH)


def main() -> None:
    cover = Image.open(COVER_SOURCE).convert("RGB")
    for size in (400, 800):
        resized(cover, size).save(ASSETS / f"cover-{size}.webp", "WEBP", quality=82, method=6)
    resized(cover, 400).save(
        ASSETS / "cover-400.jpg", "JPEG", quality=82, optimize=True, progressive=True
    )

    for name, spec in PORTRAITS.items():
        portrait = cut_portrait(cover, spec)
        portrait.save(ASSETS / f"host-{name}.webp", "WEBP", quality=88, alpha_quality=95, method=6)
        resized(portrait, 700).quantize(64, method=Image.Quantize.FASTOCTREE).save(
            ASSETS / f"host-{name}.png", "PNG", optimize=True
        )

    logo = Image.open(LOGO_SOURCE).convert("RGBA")
    resized(logo, 440).save(ASSETS / "asdtw-logo-440.webp", "WEBP", quality=90, method=6)

    icon = Image.open(ICON_SOURCE).convert("RGB")
    for size in (192, 512):
        resized(icon, size).save(ASSETS / f"icon-{size}.png", "PNG", optimize=True)

    for path in sorted(ASSETS.glob("cover-*")) + sorted(ASSETS.glob("asdtw-logo*")) + sorted(
        ASSETS.glob("icon-*")
    ) + sorted(ASSETS.glob("host-*")):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
