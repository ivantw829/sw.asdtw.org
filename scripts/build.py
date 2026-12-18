#!/usr/bin/env python3
"""
《不是社工的社工》Podcast 靜態網站產生器
零第三方相依套件（僅使用 Python 3 標準函式庫）。
內建 SEO 結構化資料（JSON-LD / Open Graph / Sitemap）與台灣無障礙規範 2.1 AA（WCAG 2.1 AA）結構。
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import html
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CONTENT_DIR = ROOT_DIR / "content"
STATIC_DIR = ROOT_DIR / "static"


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def parse_timestamp_to_seconds(ts: str) -> float:
    """將 HH:MM:SS,mmm 或 HH:MM:SS 轉換為秒數。"""
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def format_display_time(seconds: float) -> str:
    """格式化時間顯示為 MM:SS（若超過 1 小時則為 HH:MM:SS）。"""
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def parse_srt(srt_path: Path) -> list[dict[str, Any]]:
    """解析 SRT 檔案為字幕項目清單。"""
    if not srt_path.exists():
        return []

    raw = srt_path.read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\r?\n\r?\n+", raw)
    cues: list[dict[str, Any]] = []

    time_re = re.compile(
        r"(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})"
    )

    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        match = time_re.search(lines[1] if len(lines) >= 2 else "")
        text_start = 2
        if not match:
            match = time_re.search(lines[0])
            text_start = 1
        if not match:
            continue

        start_sec = parse_timestamp_to_seconds(match.group(1))
        end_sec = parse_timestamp_to_seconds(match.group(2))
        text = " ".join(lines[text_start:]).strip()
        if text:
            cues.append(
                {
                    "start": start_sec,
                    "end": end_sec,
                    "time_label": format_display_time(start_sec),
                    "text": text,
                }
            )
    return cues


SENTENCE_END_MARKS = ("？", "！", "?", "!", "…", "：", "；", "、")


def episode_number_int(ep: dict[str, Any]) -> int:
    """從單集編號（如 EP10）或 slug 取出整數集數，供排序與結構化資料使用。"""
    match = re.search(r"\d+", str(ep.get("number") or "")) or re.search(
        r"\d+", str(ep.get("slug") or "")
    )
    return int(match.group()) if match else 0


def group_cues_into_paragraphs(cues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    將零碎的單句 SRT 合併為易於閱讀的段落，同時保留段落起始時間。
    合併條件：字數達 ~110 字、或達 4 句、或兩句間停頓 >= 1.2 秒時分段。
    """
    paragraphs: list[dict[str, Any]] = []
    current_texts: list[str] = []
    current_start: float | None = None
    prev_end: float | None = None

    def flush() -> None:
        nonlocal current_texts, current_start
        if current_texts and current_start is not None:
            # 逐句串接：前一句已用問號、驚嘆號等收尾時，不再補逗號（避免「？，」）
            parts = [t.rstrip("，,。. ") for t in current_texts]
            parts = [p for p in parts if p]
            joined = ""
            for i, part in enumerate(parts):
                joined += part
                if i < len(parts) - 1 and not part.endswith(SENTENCE_END_MARKS):
                    joined += "，"
            if not joined.endswith(("？", "！", "。", "?", "!", "…")):
                joined += "。"
            paragraphs.append(
                {
                    "start": current_start,
                    "time_label": format_display_time(current_start),
                    "text": joined,
                }
            )
        current_texts = []
        current_start = None

    for cue in cues:
        pause = (cue["start"] - prev_end) if prev_end is not None else 0.0
        current_len = sum(len(t) for t in current_texts)
        if current_texts and (
            pause >= 1.2 or len(current_texts) >= 4 or current_len >= 100
        ):
            flush()
        if current_start is None:
            current_start = cue["start"]
        current_texts.append(cue["text"])
        prev_end = cue["end"]

    flush()
    return paragraphs


def group_cues_by_chapters(
    cues: list[dict[str, Any]], chapters: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """將字幕依章節起始時間分組，每章內再合併為段落。"""
    if not chapters:
        return [
            {
                "id": "ch-full",
                "start": "00:00",
                "title": "完整逐字稿",
                "paragraphs": group_cues_into_paragraphs(cues),
            }
        ]

    parsed_chapters = [
        {
            "id": ch["id"],
            "start_sec": parse_timestamp_to_seconds(ch["start"]),
            "start_display": format_display_time(parse_timestamp_to_seconds(ch["start"])),
            "title": ch["title"],
            "cues": [],
        }
        for ch in chapters
    ]
    parsed_chapters.sort(key=lambda c: c["start_sec"])

    for cue in cues:
        target = parsed_chapters[0]
        for ch in parsed_chapters:
            if cue["start"] >= ch["start_sec"]:
                target = ch
            else:
                break
        target["cues"].append(cue)

    return [
        {
            "id": ch["id"],
            "start": ch["start_display"],
            "title": ch["title"],
            "paragraphs": group_cues_into_paragraphs(ch["cues"]),
        }
        for ch in parsed_chapters
        if ch["cues"]
    ]


# 全站唯一的收聽平台順序（首頁、單集頁、分享頁、頁尾、關於頁共用）
PLATFORM_ORDER = ["youtube_music", "soundon", "spotify", "apple_podcasts", "kkbox", "youtube"]


def get_podcast_platforms(site: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """回傳已設定網址的 Podcast 收聽平台清單（依 PLATFORM_ORDER，優先呈現 YouTube Music）。"""
    result = []
    for key in PLATFORM_ORDER:
        item = site["links"].get(key)
        if item and item.get("url"):
            result.append((key, item))
    return result


def episode_platform_links(
    site: dict[str, Any], ep: dict[str, Any], labels: dict[str, str]
) -> list[tuple[str, str, str]]:
    """回傳單集各平台的 (key, 網址, 按鈕文字)；單集沒有專屬連結時退回節目連結。"""
    result = []
    for key in PLATFORM_ORDER:
        url = ep.get("links", {}).get(key) or site["links"].get(key, {}).get("url")
        if url and key in labels:
            result.append((key, url, labels[key]))
    return result


def home_href(root_prefix: str) -> str:
    """首頁連結：與 canonical 一致使用目錄網址，不帶 index.html。"""
    return root_prefix or "./"


def rss_url(site: dict[str, Any]) -> str:
    return (site["links"].get("rss") or {}).get("url") or ""


def external_link(url: str, label: str, css_class: str = "", attrs: str = "") -> str:
    """外部連結：另開新視窗並以文字告知（attrs 可附加如 aria-describedby 等屬性）。"""
    cls = f' class="{css_class}"' if css_class else ""
    extra = f" {attrs}" if attrs else ""
    return (
        f'<a href="{esc(url)}"{cls}{extra} target="_blank" rel="noopener noreferrer">'
        f'{esc(label)}<span aria-hidden="true"> ↗</span>'
        f'<span class="sr-only">（另開新視窗）</span></a>'
    )


# 新單集上架後，各平台同步可能延遲；這段時間內提示聽眾改到 SoundOn 收聽
RELEASE_NOTICE_HOURS = 2
TAIPEI_TZ = timezone(timedelta(hours=8))


def episode_published_at(ep: dict[str, Any]) -> datetime:
    """單集上架時間：讀 meta.json 的 published_at（含時區的 ISO 8601），沒填時以發布日 00:00（臺灣時間）計。"""
    raw = ep.get("published_at")
    if raw:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo else dt.replace(tzinfo=TAIPEI_TZ)
    return datetime.fromisoformat(ep["date_published"]).replace(tzinfo=TAIPEI_TZ)


def release_notice_html(site: dict[str, Any], ep: dict[str, Any]) -> str:
    """上架延遲提示：預設隱藏，由 main.js 在上架後 RELEASE_NOTICE_HOURS 小時內顯示。"""
    soundon = (site["links"].get("soundon") or {}).get("url")
    if not soundon:
        return ""
    until = episode_published_at(ep) + timedelta(hours=RELEASE_NOTICE_HOURS)
    return (
        f'<p class="release-notice" data-release-until="{esc(until.isoformat())}" hidden>'
        f"各平台推送上架時間可能有延遲，最新集數請至 "
        f'{external_link(soundon, "SoundOn 聲浪")} 收聽。</p>'
    )


@functools.lru_cache(maxsize=None)
def asset_version(name: str) -> str:
    """以檔案內容雜湊當版本號，內容一變網址就變，避免瀏覽器沿用快取中的舊 CSS／JS。"""
    path = STATIC_DIR / "assets" / name
    if not path.exists():
        return ""
    return "?v=" + hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def cover_picture(
    root_prefix: str, *, css_class: str, sizes: str, width: int, height: int
) -> str:
    """節目封面：依顯示寬度挑 400／800 尺寸，支援 WebP 的瀏覽器優先用 WebP。"""
    a = f"{root_prefix}assets/"
    return (
        "<picture>"
        f'<source type="image/webp" srcset="{a}cover-400.webp 400w, {a}cover-800.webp 800w" sizes="{sizes}">'
        f'<img src="{a}cover-800.jpg" srcset="{a}cover-400.jpg 400w, {a}cover-800.jpg 800w" sizes="{sizes}" '
        f'alt="{esc(COVER_ALT)}" width="{width}" height="{height}" fetchpriority="high" decoding="async" '
        f'class="{css_class}">'
        "</picture>"
    )


YOUTUBE_ID_RE = re.compile(r"(?:watch\?(?:.*&)?v=|youtu\.be/)([A-Za-z0-9_-]{11})")


def youtube_video_id(ep: dict[str, Any]) -> str:
    """從單集的 YouTube 連結（watch?v= 或 youtu.be/）取出 11 碼影片 ID；沒有時回傳空字串。"""
    url = (ep.get("links") or {}).get("youtube") or ""
    m = YOUTUBE_ID_RE.search(url)
    return m.group(1) if m else ""


def youtube_time_url(ep: dict[str, Any], seconds: float) -> str:
    """回傳該集 YouTube 影片從指定秒數開始播放的網址；沒有 YouTube 單集連結時回傳空字串。"""
    video_id = youtube_video_id(ep)
    if not video_id:
        return ""
    return f"https://www.youtube.com/watch?v={video_id}&t={int(seconds)}s"


# 搜尋結果摘要的建議長度上限：Google 中文摘要約顯示 80～100 字，超過會被截斷
SEO_DESCRIPTION_LIMIT = 100


def short_description(text: str, limit: int = SEO_DESCRIPTION_LIMIT) -> str:
    """把長摘要縮成搜尋結果用的描述：取 limit 字內最後一個完整句子，找不到就截斷加「…」。"""
    text = text.strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    cut = max(head.rfind(p) for p in "。！？")
    # 句子太短（不到一半）時，寧可截斷也要保留足夠資訊
    if cut >= limit // 2:
        return head[: cut + 1]
    return head[: limit - 1].rstrip("，、。；：「（ ") + "…"


def episode_seo_description(ep: dict[str, Any]) -> str:
    return ep.get("seo_description") or short_description(ep["summary"])


def site_seo_description(site: dict[str, Any]) -> str:
    return site.get("seo_description") or short_description(site["description"])


def episode_seo_title(site: dict[str, Any], ep: dict[str, Any]) -> str:
    """單集頁 <title>：有 seo_title 就用（再接節目名），否則用「EPn：標題｜節目名」。"""
    title = ep.get("seo_title") or f"{ep['number']}：{ep['title']}"
    return f"{title}｜{site['site_name']}"


def episode_modified_date(ep: dict[str, Any]) -> str:
    """逐字稿勘誤等更新後的日期（meta.json 的 date_modified），沒填就是發布日。"""
    return ep.get("date_modified") or ep["date_published"]


def hosts_json_ld(site: dict[str, Any], ep: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """主持人的 schema.org Person；給單集時只列出該集的主持人。"""
    names = set(ep["hosts"]) if ep and ep.get("hosts") else None
    people = []
    for h in site["hosts"]:
        if names is not None and h["name"] not in names:
            continue
        person: dict[str, Any] = {"@type": "Person", "name": h["name"], "description": h["role"]}
        if h.get("website"):
            person["url"] = h["website"]
        if h.get("same_as"):
            person["sameAs"] = h["same_as"]
        people.append(person)
    return people


def publisher_json_ld(site: dict[str, Any]) -> dict[str, Any] | None:
    pb = site.get("powered_by") or {}
    if not pb.get("url"):
        return None
    org: dict[str, Any] = {"@type": "Organization", "name": pb.get("name", ""), "url": pb["url"]}
    if pb.get("logo"):
        org["logo"] = f"{site['base_url'].rstrip('/')}/{pb['logo']}"
    return org


def render_episode_pager(
    episodes: list[dict[str, Any]], ep: dict[str, Any], *, transcript: bool = False
) -> str:
    """單集頁／逐字稿頁底部的「上一集／下一集」導覽（episodes 為由新到舊排序）。"""
    slugs = [e["slug"] for e in episodes]
    if ep["slug"] not in slugs:
        return ""
    idx = slugs.index(ep["slug"])
    older = episodes[idx + 1] if idx + 1 < len(episodes) else None
    newer = episodes[idx - 1] if idx > 0 else None
    if not older and not newer:
        return ""
    suffix = "逐字稿" if transcript else ""
    items = []
    if older:
        items.append(
            f'''<li class="pager-prev"><a href="{esc(older['slug'])}">'''
            f'''<span class="pager-label"><span aria-hidden="true">← </span>上一集{suffix}</span>'''
            f'''<span class="pager-title">{esc(older['number'])}：{esc(older['title'])}</span></a></li>'''
        )
    if newer:
        items.append(
            f'''<li class="pager-next"><a href="{esc(newer['slug'])}">'''
            f'''<span class="pager-label">下一集{suffix}<span aria-hidden="true"> →</span></span>'''
            f'''<span class="pager-title">{esc(newer['number'])}：{esc(newer['title'])}</span></a></li>'''
        )
    return f"""
        <nav class="episode-pager" aria-label="上一集與下一集">
          <ul>
            {''.join(items)}
          </ul>
        </nav>"""


def render_host_website_button(host: dict[str, Any]) -> str:
    website = host.get("website")
    if not website:
        return ""
    label = f"造訪 {host['name']} 個人網站"
    return f'<p class="host-website-wrap">{external_link(website, label, "host-website-link")}</p>'


COVER_ALT = (
    "《不是社工的社工》Podcast 封面：黃底深藍雙色設計，中央寫有「不是社工的社工」與「帶你用不同的觀點看世界」，"
    "背景搭配性別、女性主義、社會學、心理學、哲學、政治、社會議題等關鍵字，下方為兩位主持人肖像插畫"
)


HEAD_VIEWPORT_META = """<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
  <meta name="theme-color" content="#faf8f2" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#0e1526" media="(prefers-color-scheme: dark)">
  <meta name="color-scheme" content="light dark">
  <meta name="format-detection" content="telephone=no">
  <script>
    /* 在首次繪製前套用已儲存的主題與字級，避免深色模式先閃一下淺色 */
    (function () {
      var d = document.documentElement;
      d.classList.add("js");
      try {
        var t = localStorage.getItem("sw-theme");
        if (t !== "dark" && t !== "light") {
          t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
        }
        d.setAttribute("data-theme", t);
        var s = localStorage.getItem("sw-font-scale");
        if (s === "1.15" || s === "1.3") d.style.setProperty("--base-font-scale", s);
      } catch (e) {}
    })();
  </script>"""

# 字級與深淺主題工具列：手機收合為「顯示設定」按鈕，桌機（有 JS 時）直接展開
A11Y_PANEL_HTML = """<details class="a11y-panel">
        <summary class="tool-btn a11y-summary"><span aria-hidden="true">Aa</span> 顯示設定</summary>
        <div class="a11y-toolbar" role="region" aria-label="閱讀顯示設定">
          <div class="a11y-group" role="group" aria-label="字體大小設定">
            <button type="button" class="tool-btn" data-font-scale="1" aria-pressed="true" aria-label="標準字體">標準</button>
            <button type="button" class="tool-btn" data-font-scale="1.15" aria-pressed="false" aria-label="偏大字體">大</button>
            <button type="button" class="tool-btn" data-font-scale="1.3" aria-pressed="false" aria-label="特大字體">特大</button>
          </div>
          <button type="button" class="tool-btn" id="theme-toggle" aria-pressed="false">深色模式</button>
        </div>
      </details>"""


def og_image_for(site: dict[str, Any], ep: dict[str, Any] | None = None) -> tuple[str, str]:
    """回傳社群預覽圖（1200×630）網址與替代文字；單集有專屬圖就用單集圖，否則用全站圖。"""
    base = site["base_url"].rstrip("/")
    if ep and (STATIC_DIR / "assets" / "og" / f"{ep['slug']}.jpg").exists():
        alt = (
            f"《{site['site_name']}》{ep['number']}「{ep['title']}」分享圖：左側為節目封面，"
            f"右側深藍底寫有單集編號、標題、主持人與 {site['domain']}"
        )
        return f"{base}/assets/og/{ep['slug']}.jpg", alt
    if (STATIC_DIR / "assets" / "og" / "site.jpg").exists():
        alt = (
            f"《{site['site_name']}》Podcast 分享圖：左側為節目封面，右側深藍底寫有節目名稱、"
            f"「{site['tagline']}」與 {site['domain']}"
        )
        return f"{base}/assets/og/site.jpg", alt
    return f"{base}/assets/og-cover.jpg", COVER_ALT


GOOGLE_FONTS_CSS = (
    "https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700"
    "&amp;family=Noto+Serif+TC:wght@700&amp;display=swap"
)


def render_head(
    *,
    site: dict[str, Any],
    root_prefix: str,
    full_title: str,
    description: str,
    keywords: list[str],
    canonical_url: str | None,
    og_title: str,
    og_url: str,
    og_type: str,
    og_episode: dict[str, Any] | None,
    json_ld_list: list[dict[str, Any]],
    robots_meta: str | None = None,
    published_time: str | None = None,
) -> str:
    """所有頁面共用的 <head>（一般頁面與獨立版型的分享頁都由這裡產生）。"""
    og_image, og_alt = og_image_for(site, og_episode)
    og_height = 1200 if og_image.endswith("og-cover.jpg") else 630
    robots_tag = (
        f'\n  <meta name="robots" content="{esc(robots_meta)}">' if robots_meta else ""
    )
    published_tag = (
        f'\n  <meta property="article:published_time" content="{esc(published_time)}">'
        if published_time
        else ""
    )
    canonical_tag = (
        f'\n  <link rel="canonical" href="{esc(canonical_url)}">' if canonical_url else ""
    )
    feed = rss_url(site)
    feed_tag = (
        f'\n  <link rel="alternate" type="application/rss+xml" '
        f'title="{esc(site["site_name"])} Podcast RSS" href="{esc(feed)}">'
        if feed
        else ""
    )
    json_ld_scripts = "\n  ".join(
        f'<script type="application/ld+json">\n{json.dumps(obj, ensure_ascii=False, indent=2)}\n  </script>'
        for obj in json_ld_list
    )
    return f"""<head>
  <meta charset="UTF-8">
  {HEAD_VIEWPORT_META}
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta name="keywords" content="{esc(', '.join(keywords))}">{robots_tag}{canonical_tag}{feed_tag}
  <link rel="icon" href="{root_prefix}favicon.ico?v=2" sizes="32x32">
  <link rel="icon" type="image/png" sizes="64x64" href="{root_prefix}assets/favicon.png?v=2">
  <link rel="apple-touch-icon" sizes="180x180" href="{root_prefix}assets/apple-touch-icon.png?v=2">
  <link rel="manifest" href="{root_prefix}site.webmanifest">

  <!-- Open Graph / Social SEO -->
  <meta property="og:type" content="{esc(og_type)}">
  <meta property="og:locale" content="zh_TW">
  <meta property="og:site_name" content="{esc(site['site_name'])}">
  <meta property="og:title" content="{esc(og_title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(og_url)}">
  <meta property="og:image" content="{esc(og_image)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="{og_height}">
  <meta property="og:image:alt" content="{esc(og_alt)}">{published_tag}

  <!-- Twitter Card -->
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(og_title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{esc(og_image)}">
  <meta name="twitter:image:alt" content="{esc(og_alt)}">

  <!-- 字體非同步載入，不擋首次繪製（載入前先用系統字體） -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="preload" as="style" href="{GOOGLE_FONTS_CSS}" onload="this.onload=null;this.rel='stylesheet'">
  <noscript><link rel="stylesheet" href="{GOOGLE_FONTS_CSS}"></noscript>
  <link rel="stylesheet" href="{root_prefix}assets/style.css{asset_version('style.css')}">

  <!-- 結構化資料 (JSON-LD) -->
  {json_ld_scripts}
</head>"""


def render_base_html(
    *,
    site: dict[str, Any],
    page_title: str,
    description: str,
    canonical_path: str,
    current_nav: str,
    root_prefix: str,
    main_html: str,
    json_ld_list: list[dict[str, Any]],
    og_type: str = "website",
    extra_keywords: list[str] | None = None,
    robots_meta: str | None = None,
    og_episode: dict[str, Any] | None = None,
    nav_is_child: bool = False,
    published_time: str | None = None,
    full_title: str | None = None,
) -> str:
    full_title = full_title or (
        f"{page_title}｜{site['site_name']}"
        if page_title != site["site_name"]
        else f"{site['site_name']}｜{site['tagline']}"
    )
    canonical_url = f"{site['base_url'].rstrip('/')}{canonical_path}"
    keywords = list(dict.fromkeys(site["keywords"] + (extra_keywords or [])))
    head_html = render_head(
        site=site,
        root_prefix=root_prefix,
        full_title=full_title,
        description=description,
        keywords=keywords,
        canonical_url=canonical_url,
        og_title=full_title,
        og_url=canonical_url,
        og_type=og_type,
        og_episode=og_episode,
        json_ld_list=json_ld_list,
        robots_meta=robots_meta,
        published_time=published_time,
    )

    nav_items = [
        ("home", home_href(root_prefix), "首頁"),
        ("episodes", f"{root_prefix}episodes/", "單集列表"),
        ("about", f"{root_prefix}about", "關於我們"),
        ("accessibility", f"{root_prefix}accessibility", "網站導覽與無障礙"),
    ]
    nav_links = []
    for key, href, label in nav_items:
        # 子頁（單集、逐字稿）不是導覽項目本身那一頁，用 "true" 表示所在區段
        current_value = "true" if nav_is_child else "page"
        current_attr = f' aria-current="{current_value}"' if key == current_nav else ""
        nav_links.append(f'<li><a href="{href}"{current_attr}>{label}</a></li>')
    nav_html = "\n          ".join(nav_links)

    dc = site["links"]["discord"]
    year = datetime.now(timezone.utc).year
    feed = rss_url(site)
    footer_rss_item = (
        f"\n            <li>{external_link(feed, '訂閱 Podcast RSS')}</li>" if feed else ""
    )
    footer_listen_items = "\n            ".join(
        f"<li>{external_link(item['url'], item['label'])}</li>"
        for _, item in get_podcast_platforms(site)
    ) + footer_rss_item + f"\n            <li>{external_link(dc['url'], dc['label'] + '（歡迎一起聊天）')}</li>"

    powered_by = site.get("powered_by")
    powered_by_html = ""
    if powered_by and powered_by.get("url"):
        pb_label = powered_by.get("label", "Powered by")
        pb_name = powered_by.get("name", "")
        pb_alt = powered_by.get("alt") or pb_name
        pb_logo = powered_by.get("logo")
        if pb_logo:
            pb_webp = powered_by.get("logo_webp")
            pb_source = (
                f'<source type="image/webp" srcset="{root_prefix}{esc(pb_webp)}">'
                if pb_webp
                else ""
            )
            pb_inner = (
                f"<picture>{pb_source}"
                f'<img src="{root_prefix}{esc(pb_logo)}" alt="{esc(pb_alt)}" '
                f'width="220" height="55" loading="lazy" decoding="async"></picture>'
            )
        else:
            pb_inner = f"<span>{esc(pb_name)}</span>"
        powered_by_html = (
            '\n          <div class="footer-powered">'
            f'\n            <span class="footer-powered-label">{esc(pb_label)}</span>'
            f'\n            <a href="{esc(powered_by["url"])}" class="footer-powered-link" '
            'target="_blank" rel="noopener noreferrer">'
            f"\n              {pb_inner}"
            '\n              <span class="sr-only">（另開新視窗）</span>'
            "\n            </a>"
            "\n          </div>"
        )

    return f"""<!DOCTYPE html>
<html lang="{esc(site['language'])}">
{head_html}
<body>
  <a href="#main-content" class="skip-link">跳到主要內容</a>

  <header class="site-header">
    <div class="container header-inner">
      <div class="brand-group">
        <a href="#AU" id="AU" accesskey="U" title="上方功能區塊" class="accesskey">:::</a>
        <a href="{home_href(root_prefix)}" class="site-brand"><img src="{root_prefix}assets/favicon.png" alt="" width="32" height="32" class="brand-icon" aria-hidden="true"><span>{esc(site['site_name'])}</span></a>
      </div>

      {A11Y_PANEL_HTML}

      <nav class="main-nav" aria-label="主導覽列">
        <ul>
          {nav_html}
        </ul>
      </nav>
    </div>
  </header>

  <main id="main-content" tabindex="-1">
    <div class="container">
      <div class="content-anchor-bar">
        <a href="#AC" id="AC" accesskey="C" title="中央主要內容區塊" class="accesskey">:::</a>
      </div>
      {main_html}
    </div>
  </main>

  <footer class="site-footer">
    <div class="container">
      <div style="margin-bottom: 1rem;">
        <a href="#AZ" id="AZ" accesskey="Z" title="下方功能區塊" class="accesskey">:::</a>
      </div>
      <div class="footer-grid">
        <div>
          <h2 class="footer-heading">{esc(site['site_name'])}</h2>
          <p>{esc(site['tagline'])}<br>{esc(site['subtitle'])}</p>
        </div>
        <div>
          <h2 class="footer-heading">收聽與社群</h2>
          <ul class="footer-links">
            {footer_listen_items}
          </ul>
        </div>
        <div>
          <h2 class="footer-heading">網站資訊</h2>
          <ul class="footer-links">
            <li><a href="{root_prefix}episodes/">所有單集與逐字稿</a></li>
            <li><a href="{root_prefix}about">關於主持人與節目理念</a></li>
            <li><a href="{root_prefix}accessibility">網站導覽與無障礙 2.1 AA 宣告</a></li>
            <li><a href="{root_prefix}sitemap.xml">XML Sitemap</a></li>
          </ul>{powered_by_html}
        </div>
      </div>
      <div class="footer-bottom">
        <span>© {year} {esc(site['site_name'])} Podcast. 保留所有權利。</span>
        <span>本網站依無障礙網頁開發規範 2.1 版 AA 級原則建置。</span>
      </div>
    </div>
  </footer>

  <a href="#main-content" class="back-to-top" data-back-to-top hidden><span aria-hidden="true">↑</span> 回到頂端</a>
  <script src="{root_prefix}assets/main.js{asset_version('main.js')}" defer></script>
</body>
</html>
"""


def build_home_page(site: dict[str, Any], episodes: list[dict[str, Any]]) -> str:
    latest = episodes[0] if episodes else None
    intro_ep = next((ep for ep in episodes if ep.get("slug") == "ep0"), None) or (
        episodes[-1] if episodes else None
    )
    ytm = site["links"]["youtube_music"]
    dc = site["links"]["discord"]

    latest_html = ""
    if latest:
        tags_html = "".join(f'<li class="tag">{esc(t)}</li>' for t in latest["tags"])
        chapters_preview = "".join(
            f'<li><span class="chapter-time">{esc(ch["start"])}</span> {esc(ch["title"])}</li>'
            for ch in latest["chapters"][:5]
        )
        latest_html = f"""
      <section class="section" aria-labelledby="latest-heading">
        <div class="section-header">
          <h2 id="latest-heading">最新單集</h2>
          <a href="episodes/">瀏覽全部單集</a>
        </div>
        <article class="card-featured">
          <div class="meta-row">
            <span class="ep-badge">{esc(latest['number'])}</span>
            <time datetime="{esc(latest['date_published'])}">{esc(latest['date_published'])}</time>
            <span>片長 {esc(latest['duration'])}</span>
            <span>主持：{esc('、'.join(latest['hosts']))}</span>
          </div>
          <h3 id="ep-title-{esc(latest['slug'])}"><a href="episodes/{esc(latest['slug'])}">{esc(latest['number'])}：{esc(latest['title'])}</a></h3>
          <p>{esc(latest['summary'])}</p>
          <ul class="tag-list" aria-label="單集主題標籤">{tags_html}</ul>
          <details class="chapter-preview">
            <summary>快速預覽本集章節</summary>
            <ul>
              {chapters_preview}
            </ul>
          </details>
          {release_notice_html(site, latest)}
          <div class="btn-group">
            {external_link(latest['links'].get('youtube_music') or ytm['url'], '前往 YouTube Music 收聽', 'btn btn-youtube', f'aria-describedby="ep-title-{esc(latest["slug"])}"')}
            <a href="episodes/{esc(latest['slug'])}" class="btn btn-primary" aria-describedby="ep-title-{esc(latest['slug'])}">閱讀本集重點與章節</a>
            <a href="transcripts/{esc(latest['slug'])}" class="btn btn-secondary" aria-describedby="ep-title-{esc(latest['slug'])}">閱讀完整逐字稿</a>
            <a href="share/{esc(latest['slug'])}/" class="btn btn-secondary" aria-describedby="ep-title-{esc(latest['slug'])}">分享本集</a>
          </div>
        </article>
      </section>
"""

    manifesto_cards = "".join(
        f"""
        <article class="card">
          <h3>{esc(item['title'])}</h3>
          <p>{esc(item['body'])}</p>
        </article>"""
        for item in site["manifesto"]
    )

    topic_cards = "".join(
        f"""
        <article class="card">
          <h3>{esc(topic['name'])}</h3>
          <p>{esc(topic['detail'])}</p>
        </article>"""
        for topic in site["topics"]
    )

    host_cards = "".join(
        f"""
        <article class="card">
          <h3>{esc(host['name'])}</h3>
          <p class="meta-row" style="margin-bottom: 0.75rem;">{esc(host['role'])}</p>
          <p>{esc(host['bio'])}</p>
          <ul class="tag-list" aria-label="{esc(host['name'])}關注領域">
            {''.join(f'<li class="tag">{esc(f)}</li>' for f in host['focus'])}
          </ul>
          {render_host_website_button(host)}
        </article>"""
        for host in site["hosts"]
    )

    home_platforms = get_podcast_platforms(site)
    listen_cards = "".join(
        f"""
        <article class="card{' card-listen-primary' if key == 'youtube_music' else ''}">
          <h3>{esc(item['label'])}{'<span class="cc-badge">提供 CC 字幕</span>' if item.get('has_cc') else ''}</h3>
          <p>{esc(item['description'])}</p>
          {external_link(item['url'], f"前往 {item['label']}" if key == 'youtube' else f"前往 {item['label']} 收聽", 'btn btn-youtube' if key == 'youtube_music' else 'btn btn-secondary')}
        </article>"""
        for key, item in home_platforms
    )

    main_html = f"""
      <section class="hero" aria-labelledby="hero-title">
        <div class="hero-grid">
          <div>
            <span class="hero-eyebrow">PODCAST · 社會學 × 心理學 × 倡議對談</span>
            <h1 id="hero-title">{esc(site['site_name'])}</h1>
            <p class="hero-tagline">{esc(site['tagline'])}</p>
            <p class="hero-lead">
              由同名 YouTube 頻道的<strong>馬尾</strong>，與倡議者<strong>賴奕帆</strong>共同主持。
              同一個現象，可以有很多種看法。我們不想用二元、我族非我族的方式看世界，而是試著把「從 A 想到 B」的過程完整說清楚，帶給你不一樣的觀點。
            </p>
            <div class="btn-group">
              {external_link(ytm['url'], '前往 YouTube Music 收聽', 'btn btn-youtube')}
              <a href="episodes/{esc(intro_ep['slug']) if intro_ep else ''}" class="btn btn-primary">從 EP0 開始認識我們</a>
              <a href="#where-to-listen" class="btn btn-secondary">在哪裡收聽？</a>
              {external_link(dc['url'], '加入 Discord 群組', 'btn btn-secondary')}
            </div>
          </div>
          <figure class="hero-cover-wrap">
            {cover_picture("", css_class="hero-cover", sizes="(max-width: 47.99rem) 14rem, 20.5rem", width=800, height=800)}
            <figcaption class="hero-cover-caption">
              <span>PODCAST</span>
              <span>馬尾 × 賴奕帆</span>
            </figcaption>
          </figure>
        </div>
      </section>

      <section class="section" id="where-to-listen" aria-labelledby="listen-heading">
        <div class="section-header">
          <h2 id="listen-heading">在哪裡收聽？</h2>
        </div>
        <p class="cc-note"><strong>CC 字幕說明：</strong>{esc(site['cc_note'])}；其他 Podcast 平台無內建字幕，歡迎搭配本站各單集的完整逐字稿閱讀。</p>
        <div class="grid-2">
          {listen_cards}
        </div>
      </section>

      {latest_html}

      <section class="section" aria-labelledby="manifesto-heading">
        <div class="section-header">
          <h2 id="manifesto-heading">節目理念</h2>
        </div>
        <blockquote class="manifesto-quote">
          「請用我們說了什麼來認識我們，而不是學經歷或智商。」
        </blockquote>
        <div class="grid-3">
          {manifesto_cards}
        </div>
      </section>

      <section class="section" aria-labelledby="topics-heading">
        <div class="section-header">
          <h2 id="topics-heading">你會在這聽到什麼議題</h2>
        </div>
        <div class="grid-3">
          {topic_cards}
        </div>
      </section>

      <section class="section" aria-labelledby="hosts-heading">
        <div class="section-header">
          <h2 id="hosts-heading">共同主持人</h2>
          <a href="about">了解更多背景</a>
        </div>
        <div class="grid-2">
          {host_cards}
        </div>
      </section>
    """

    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": site["site_name"],
            "url": site["base_url"],
            "description": site["description"],
            "inLanguage": site["language"],
        },
        {
            "@context": "https://schema.org",
            "@type": "PodcastSeries",
            "name": site["site_name"],
            "description": site["description"],
            "url": site["base_url"],
            "image": f"{site['base_url'].rstrip('/')}/assets/og-cover.jpg",
            "inLanguage": site["language"],
            "author": hosts_json_ld(site),
            **({"publisher": publisher_json_ld(site)} if publisher_json_ld(site) else {}),
            "sameAs": [item["url"] for _, item in get_podcast_platforms(site)] + [dc["url"]],
            **({"webFeed": rss_url(site)} if rss_url(site) else {}),
        },
    ]

    return render_base_html(
        site=site,
        page_title=site["site_name"],
        description=site_seo_description(site),
        canonical_path="/",
        current_nav="home",
        root_prefix="",
        main_html=main_html,
        json_ld_list=json_ld,
    )


def build_episodes_index_page(
    site: dict[str, Any], episodes: list[dict[str, Any]]
) -> str:
    all_tags = sorted({tag for ep in episodes for tag in ep["tags"]})
    filter_buttons = '<button type="button" class="filter-btn" data-tag-filter="all" aria-pressed="true">全部標籤</button>' + "".join(
        f'<button type="button" class="filter-btn" data-tag-filter="{esc(t)}" aria-pressed="false">{esc(t)}</button>'
        for t in all_tags
    )

    cards_html = "".join(
        f"""
        <article class="card card-stack" data-episode-tags="{esc(','.join(ep['tags']))}">
          <div class="meta-row">
            <span class="ep-badge">{esc(ep['number'])}</span>
            <time datetime="{esc(ep['date_published'])}">{esc(ep['date_published'])}</time>
            <span>片長 {esc(ep['duration'])}</span>
            <span>主持：{esc('、'.join(ep['hosts']))}</span>
          </div>
          <h2 id="ep-title-{esc(ep['slug'])}"><a href="{esc(ep['slug'])}">{esc(ep['number'])}：{esc(ep['title'])}</a></h2>
          <p>{esc(ep['summary'])}</p>
          <ul class="tag-list" aria-label="單集主題標籤">
            {''.join(f'<li class="tag">{esc(t)}</li>' for t in ep['tags'])}
          </ul>
          <div class="btn-group">
            {external_link(ep.get('links', {}).get('youtube_music') or site['links']['youtube_music']['url'], '前往 YouTube Music 收聽', 'btn btn-youtube', f'aria-describedby="ep-title-{esc(ep["slug"])}"')}
            <a href="{esc(ep['slug'])}" class="btn btn-primary" aria-describedby="ep-title-{esc(ep['slug'])}">閱讀本集重點與章節</a>
            <a href="../transcripts/{esc(ep['slug'])}" class="btn btn-secondary" aria-describedby="ep-title-{esc(ep['slug'])}">閱讀完整逐字稿</a>
            <a href="../share/{esc(ep['slug'])}/" class="btn btn-secondary" aria-describedby="ep-title-{esc(ep['slug'])}">分享本集</a>
          </div>
        </article>"""
        for ep in episodes
    )

    main_html = f"""
      <nav class="breadcrumb" aria-label="目前位置">
        <ol>
          <li><a href="../">首頁</a></li>
          <li aria-current="page">單集列表</li>
        </ol>
      </nav>

      <h1>單集列表與完整逐字稿</h1>
      <p class="hero-lead">每一集皆附有章節時間軸與完整逐字稿（符合無障礙規範 WCAG 2.1 AA 文字替代方案），方便檢索、引用與閱讀。</p>

      <div class="filter-bar" role="group" aria-label="依主題標籤篩選單集">
        {filter_buttons}
      </div>
      <p id="episode-filter-status" class="search-status filter-status" aria-live="polite"></p>

      <section aria-label="所有單集">
        {cards_html}
      </section>
    """

    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"單集列表｜{site['site_name']}",
            "url": f"{site['base_url']}/episodes/",
            "description": f"{site['site_name']} Podcast 所有單集摘要、章節與完整逐字稿。",
            "hasPart": [
                {
                    "@type": "PodcastEpisode",
                    "name": f"{ep['number']}：{ep['title']}",
                    "episodeNumber": episode_number_int(ep),
                    "datePublished": ep["date_published"],
                    "url": f"{site['base_url']}/episodes/{ep['slug']}",
                }
                for ep in episodes
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首頁", "item": site["base_url"]},
                {"@type": "ListItem", "position": 2, "name": "單集列表", "item": f"{site['base_url']}/episodes/"},
            ],
        },
    ]

    return render_base_html(
        site=site,
        page_title="單集列表",
        description=f"瀏覽《{site['site_name']}》Podcast 全部單集摘要、章節時間軸與完整無障礙逐字稿。",
        canonical_path="/episodes/",
        current_nav="episodes",
        root_prefix="../",
        main_html=main_html,
        json_ld_list=json_ld,
    )


def render_youtube_facade(ep: dict[str, Any]) -> str:
    """嵌入該集 YouTube 影片：先只顯示縮圖（不載入 YouTube），點擊後由 main.js 換成播放器。
    沒有 JS 時就是一般的 YouTube 連結。"""
    video_id = youtube_video_id(ep)
    if not video_id:
        return ""
    label = f"{ep['number']}：{ep['title']}"
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    return f"""
        <section class="card card-stack" aria-labelledby="video-heading">
          <h2 id="video-heading">觀看本集影片</h2>
          <div class="video-embed" data-youtube-id="{esc(video_id)}" data-youtube-title="{esc(label)} YouTube 影片播放器">
            <a href="{esc(watch_url)}" class="video-facade" target="_blank" rel="noopener noreferrer">
              <img src="https://i.ytimg.com/vi/{esc(video_id)}/hqdefault.jpg" alt="" width="480" height="360" loading="lazy" decoding="async">
              <span class="video-play" aria-hidden="true"></span>
              <span class="video-facade-label">播放 {esc(label)} 影片<span class="sr-only">（YouTube，另開新視窗）</span></span>
            </a>
          </div>
          <p class="page-header-note">點擊後才會載入 YouTube 播放器；影片提供 CC 字幕。</p>
        </section>"""


def render_references(ep: dict[str, Any]) -> str:
    """單集頁「延伸閱讀與資料來源」：meta.json 的 references（[{title, url}]），沒填就不顯示。"""
    refs = [r for r in ep.get("references") or [] if r.get("title") and r.get("url")]
    if not refs:
        return ""
    items = "".join(f"<li>{external_link(r['url'], r['title'])}</li>" for r in refs)
    return f"""
        <section class="card card-stack" aria-labelledby="references-heading">
          <h2 id="references-heading">延伸閱讀與資料來源</h2>
          <ul class="reference-list">
            {items}
          </ul>
        </section>"""


def build_episode_detail_page(
    site: dict[str, Any],
    ep: dict[str, Any],
    chapter_groups: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
) -> str:
    tags_html = "".join(f'<li class="tag">{esc(t)}</li>' for t in ep["tags"])
    takeaways_html = "".join(f"<li>{esc(item)}</li>" for item in ep.get("key_takeaways", []))

    listen_buttons = []
    platform_labels = {
        "youtube_music": "前往 YouTube Music 收聽",
        "soundon": "SoundOn 聲浪收聽",
        "spotify": "Spotify 收聽",
        "apple_podcasts": "Apple Podcasts",
        "kkbox": "KKBOX 收聽",
        "youtube": "YouTube 頻道",
    }
    more_listen_buttons = []
    for key, url, btn_label in episode_platform_links(site, ep, platform_labels):
        css_cls = "btn btn-youtube" if key == "youtube_music" else "btn btn-secondary"
        target = listen_buttons if len(listen_buttons) < 3 else more_listen_buttons
        target.append(external_link(url, btn_label, css_cls))
    more_listen_buttons.append(
        external_link(site["links"]["discord"]["url"], "到 Discord 討論本集", "btn btn-secondary")
    )
    more_listen_html = f"""
          <details class="more-listen">
            <summary>更多收聽平台與社群</summary>
            <div class="btn-group">
              {''.join(more_listen_buttons)}
            </div>
          </details>"""

    audio_html = ""
    if ep["links"].get("audio_url"):
        audio_html = f"""
        <div class="card card-stack">
          <h2 style="font-size: 1.15rem;">線上收聽音檔</h2>
          <audio controls preload="metadata" style="width: 100%;" aria-label="{esc(ep['number'])} {esc(ep['title'])} 音檔播放器">
            <source src="{esc(ep['links']['audio_url'])}" type="audio/mpeg">
            您的瀏覽器不支援內嵌音檔播放，請改用下方外部連結收聽或閱讀完整逐字稿。
          </audio>
        </div>
        """

    video_html = render_youtube_facade(ep)
    references_html = render_references(ep)

    transcript_rel_url = f"../transcripts/{esc(ep['slug'])}"
    chapter_overview_items = "".join(
        f"""
        <li>
          <a href="{transcript_rel_url}#{esc(ch['id'])}">
            <span class="chapter-time">{esc(ch['start'])}</span>
            <span>{esc(ch['title'])}</span>
          </a>
        </li>"""
        for ch in chapter_groups
    )

    main_html = f"""
      <nav class="breadcrumb" aria-label="目前位置">
        <ol>
          <li><a href="../">首頁</a></li>
          <li><a href="./">單集列表</a></li>
          <li aria-current="page">{esc(ep['number'])}：{esc(ep['title'])}</li>
        </ol>
      </nav>

      <article>
        <header class="page-header">
          <div class="meta-row">
            <span class="ep-badge">{esc(ep['number'])}</span>
            <time datetime="{esc(ep['date_published'])}">發布日期：{esc(ep['date_published'])}</time>
            <span>片長：{esc(ep['duration'])}</span>
            <span>主持：{esc('、'.join(ep['hosts']))}</span>
          </div>
          <h1>{esc(ep['number'])}：{esc(ep['title'])}</h1>
          <p class="hero-lead page-header-lead">{esc(ep['summary'])}</p>
          <ul class="tag-list" aria-label="單集主題標籤">{tags_html}</ul>
          {release_notice_html(site, ep)}
          <div class="btn-group">
            {''.join(listen_buttons)}
          </div>
          {more_listen_html}
          <p class="cc-note-inline">註：{esc(site['cc_note'])}。</p>
          <div class="btn-group btn-group-secondary">
            <a href="{transcript_rel_url}" class="btn btn-secondary">閱讀完整逐字稿</a>
            <a href="../share/{esc(ep['slug'])}/" class="btn btn-secondary">分享本集</a>
          </div>
        </header>

        {audio_html}
        {video_html}

        <section class="card card-stack" aria-labelledby="takeaways-heading">
          <h2 id="takeaways-heading">本集重點提要</h2>
          <ul class="takeaway-list">
            {takeaways_html}
          </ul>
        </section>

        <section class="card card-stack" aria-labelledby="chapters-heading">
          <h2 id="chapters-heading">本集章節與完整逐字稿</h2>
          <p class="page-header-note">
            依無障礙規範 WCAG 2.1 AA（1.2.1 預錄純音訊替代方案）於專屬頁面提供本集完整逐字稿，支援關鍵字搜尋與時間軸切換。點選任一章節可直接跳轉至逐字稿對應段落：
          </p>
          <nav class="chapter-nav chapter-nav-inline" aria-label="本集章節目錄（連結至完整逐字稿）">
            <ol>
              {chapter_overview_items}
            </ol>
          </nav>
          <div class="btn-group">
            <a href="{transcript_rel_url}" class="btn btn-primary">前往閱讀完整逐字稿</a>
          </div>
        </section>
        {references_html}
      </article>
      {render_episode_pager(episodes, ep)}
    """

    ep_url = f"{site['base_url']}/episodes/{ep['slug']}"
    published_iso = episode_published_at(ep).isoformat()
    hosts = hosts_json_ld(site, ep)
    publisher = publisher_json_ld(site)
    episode_ld: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "PodcastEpisode",
        "name": f"{ep['number']}：{ep['title']}",
        "episodeNumber": episode_number_int(ep),
        "description": ep["summary"],
        "datePublished": published_iso,
        "duration": ep["duration_iso"],
        "url": ep_url,
        "image": og_image_for(site, ep)[0],
        "inLanguage": site["language"],
        "keywords": ", ".join(ep["tags"]),
        "partOfSeries": {
            "@type": "PodcastSeries",
            "name": site["site_name"],
            "url": site["base_url"],
        },
    }
    if ep.get("date_modified"):
        episode_ld["dateModified"] = ep["date_modified"]
    if hosts:
        episode_ld["author"] = hosts
        episode_ld["actor"] = hosts
    if publisher:
        episode_ld["publisher"] = publisher
    same_as = [url for key, url in ep.get("links", {}).items() if url and key != "audio_url"]
    if same_as:
        episode_ld["sameAs"] = same_as
    if ep["links"].get("audio_url"):
        episode_ld["associatedMedia"] = {
            "@type": "MediaObject",
            "contentUrl": ep["links"]["audio_url"],
            "encodingFormat": "audio/mpeg",
        }
    video_id = youtube_video_id(ep)
    if video_id:
        episode_ld["video"] = {
            "@type": "VideoObject",
            "name": f"{ep['number']}：{ep['title']}｜{site['site_name']}",
            "description": ep["summary"],
            "thumbnailUrl": [
                f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",
                f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
            ],
            "uploadDate": published_iso,
            "duration": ep["duration_iso"],
            "embedUrl": f"https://www.youtube-nocookie.com/embed/{video_id}",
            "contentUrl": f"https://www.youtube.com/watch?v={video_id}",
            "inLanguage": site["language"],
        }
    json_ld = [
        episode_ld,
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首頁", "item": site["base_url"]},
                {"@type": "ListItem", "position": 2, "name": "單集列表", "item": f"{site['base_url']}/episodes/"},
                {"@type": "ListItem", "position": 3, "name": f"{ep['number']}：{ep['title']}", "item": ep_url},
            ],
        },
    ]

    return render_base_html(
        site=site,
        page_title=f"{ep['number']}：{ep['title']}",
        full_title=episode_seo_title(site, ep),
        description=episode_seo_description(ep),
        canonical_path=f"/episodes/{ep['slug']}",
        current_nav="episodes",
        root_prefix="../",
        main_html=main_html,
        json_ld_list=json_ld,
        og_type="article",
        og_episode=ep,
        extra_keywords=ep["tags"],
        nav_is_child=True,
        published_time=ep["date_published"],
    )


def transcript_description(site: dict[str, Any], ep: dict[str, Any]) -> str:
    """逐字稿頁描述：說明這是完整逐字稿，再列出章節標題，讓搜尋結果看得出談了什麼。"""
    prefix = f"{ep['number']}「{ep['title']}」完整逐字稿，依章節分段、可搜尋。"
    skip = {"開場", "結尾"}
    titles = [c["title"] for c in ep.get("chapters", []) if c["title"] not in skip]
    if not titles:
        return prefix + short_description(ep["summary"], max(SEO_DESCRIPTION_LIMIT - len(prefix), 40))
    chapters = "章節：" + "、".join(titles) + "。"
    return prefix + short_description(chapters, max(SEO_DESCRIPTION_LIMIT - len(prefix), 40))


def build_episode_transcript_page(
    site: dict[str, Any],
    ep: dict[str, Any],
    chapter_groups: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
) -> str:
    chapter_nav_items = "".join(
        f"""
        <li>
          <a href="#{esc(ch['id'])}">
            <span class="chapter-time">{esc(ch['start'])}</span>
            <span>{esc(ch['title'])}</span>
          </a>
        </li>"""
        for ch in chapter_groups
    )

    transcript_sections = []
    used_block_ids: set[str] = set()

    def render_block(p: dict[str, Any]) -> str:
        seconds = int(p["start"])
        block_id = f"t-{seconds}"
        while block_id in used_block_ids:  # 同一秒開始的段落加上後綴，確保 id 不重複
            block_id += "b"
        used_block_ids.add(block_id)
        time_html = f'<time datetime="PT{seconds}S">{esc(p["time_label"])}</time>'
        yt_url = youtube_time_url(ep, p["start"])
        if yt_url:
            time_html = (
                f'<a class="transcript-time" href="{esc(yt_url)}" target="_blank" rel="noopener noreferrer" '
                f'aria-label="從 {esc(p["time_label"])} 開始在 YouTube 播放（另開新視窗）">'
                f'{time_html}<span aria-hidden="true"> ↗</span></a>'
            )
        else:
            time_html = f'<span class="transcript-time">{time_html}</span>'
        return f"""
            <div class="transcript-block" id="{block_id}">
              {time_html}
              <p class="transcript-text">{esc(p['text'])}</p>
            </div>"""

    for ch in chapter_groups:
        blocks = "".join(render_block(p) for p in ch["paragraphs"])
        transcript_sections.append(
            f"""
          <section class="transcript-chapter" id="{esc(ch['id'])}" aria-labelledby="{esc(ch['id'])}-title">
            <h3 id="{esc(ch['id'])}-title">{esc(ch['start'])}｜{esc(ch['title'])}</h3>
            {blocks}
          </section>"""
        )

    ep_rel_url = f"../episodes/{esc(ep['slug'])}"
    ytm_url = ep.get("links", {}).get("youtube_music") or site["links"]["youtube_music"]["url"]
    listen_btn = external_link(ytm_url, "前往 YouTube Music 邊聽邊讀", "btn btn-youtube")
    time_hint = (
        "點選各段落的時間可在 YouTube 從該處開始播放。"
        if youtube_time_url(ep, 0)
        else ""
    )
    search_placeholder = (
        "例如：" + "、".join(ep["tags"][:3]) if ep.get("tags") else "輸入關鍵字"
    )
    main_html = f"""
      <nav class="breadcrumb" aria-label="目前位置">
        <ol>
          <li><a href="../">首頁</a></li>
          <li><a href="../episodes/">單集列表</a></li>
          <li><a href="{ep_rel_url}">{esc(ep['number'])}：{esc(ep['title'])}</a></li>
          <li aria-current="page">完整逐字稿</li>
        </ol>
      </nav>

      <article>
        <header class="page-header">
          <div class="meta-row">
            <span class="ep-badge">{esc(ep['number'])}</span>
            <time datetime="{esc(ep['date_published'])}">發布日期：{esc(ep['date_published'])}</time>
            <span>片長：{esc(ep['duration'])}</span>
            <span>主持：{esc('、'.join(ep['hosts']))}</span>
          </div>
          <h1>{esc(ep['number'])}：{esc(ep['title'])} — 完整逐字稿</h1>
          <p class="page-header-note">
            依無障礙規範 WCAG 2.1 AA（1.2.1 預錄純音訊替代方案）提供完整文字逐字稿，可直接使用下方欄位搜尋關鍵字或切換時間軸顯示。{time_hint}
          </p>
          <div class="btn-group">
            {listen_btn}
            <a href="{ep_rel_url}" class="btn btn-secondary">← 返回單集簡介與其他收聽平台</a>
          </div>
        </header>

        <div class="episode-layout">
          <aside class="episode-sidebar" aria-label="章節目錄">
            <details class="toc-details" data-toc-details>
              <summary class="toc-summary"><span id="toc-heading">章節快速跳轉</span> <span class="toc-count">（{len(chapter_groups)} 章）</span></summary>
              <nav class="chapter-nav" aria-labelledby="toc-heading">
                <ol>
                  {chapter_nav_items}
                </ol>
              </nav>
            </details>
          </aside>

          <section aria-labelledby="transcript-heading">
            <h2 id="transcript-heading">完整逐字稿</h2>

            <div class="transcript-controls">
              <div class="search-field" role="search" aria-label="逐字稿搜尋">
                <label for="transcript-search">搜尋本集逐字稿關鍵字</label>
                <input type="search" id="transcript-search" placeholder="{esc(search_placeholder)}" autocomplete="off">
              </div>
              <button type="button" id="toggle-timestamps" class="tool-btn" aria-pressed="false">隱藏時間軸</button>
              <p id="transcript-search-status" class="search-status" aria-live="polite"></p>
            </div>

            <div id="transcript-content">
              {''.join(transcript_sections)}
            </div>
          </section>
        </div>
      </article>
      {render_episode_pager(episodes, ep, transcript=True)}
    """

    ep_url = f"{site['base_url']}/episodes/{ep['slug']}"
    transcript_url = f"{site['base_url']}/transcripts/{ep['slug']}"
    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": f"{ep['number']}：{ep['title']} 完整逐字稿",
            "description": transcript_description(site, ep),
            "url": transcript_url,
            **({"dateModified": ep["date_modified"]} if ep.get("date_modified") else {}),
            "inLanguage": site["language"],
            "isPartOf": {
                "@type": "PodcastEpisode",
                "name": f"{ep['number']}：{ep['title']}",
                "url": ep_url,
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首頁", "item": site["base_url"]},
                {"@type": "ListItem", "position": 2, "name": "單集列表", "item": f"{site['base_url']}/episodes/"},
                {"@type": "ListItem", "position": 3, "name": f"{ep['number']}：{ep['title']}", "item": ep_url},
                {"@type": "ListItem", "position": 4, "name": "完整逐字稿", "item": transcript_url},
            ],
        },
    ]

    return render_base_html(
        site=site,
        page_title=f"{ep['number']}：{ep['title']} 完整逐字稿",
        description=transcript_description(site, ep),
        canonical_path=f"/transcripts/{ep['slug']}",
        current_nav="episodes",
        root_prefix="../",
        main_html=main_html,
        json_ld_list=json_ld,
        og_type="article",
        og_episode=ep,
        extra_keywords=ep["tags"],
        nav_is_child=True,
        robots_meta="noai, noimageai",
    )


def build_episode_share_page(site: dict[str, Any], ep: dict[str, Any]) -> str:
    """建立獨立極簡、手機優先的單集分享與收聽傳送門頁面（/share/<slug>/）。"""
    root_prefix = "../../"
    base_url = site["base_url"].rstrip("/")
    share_url = f"{base_url}/share/{ep['slug']}/"
    episode_url = f"{base_url}/episodes/{ep['slug']}"
    full_title = f"{ep['number']}：{ep['title']}｜收聽與分享｜{site['site_name']}"
    og_title = episode_seo_title(site, ep)
    description = episode_seo_description(ep)
    year = datetime.now(timezone.utc).year

    keywords = list(dict.fromkeys(site["keywords"] + ep.get("tags", [])))
    tags_html = "".join(f'<li class="tag">{esc(t)}</li>' for t in ep.get("tags", []))

    platform_labels = {
        "youtube_music": "在 YouTube Music 收聽",
        "soundon": "在 SoundOn 聲浪收聽",
        "spotify": "在 Spotify 收聽",
        "apple_podcasts": "在 Apple Podcasts 收聽",
        "kkbox": "在 KKBOX 收聽",
        "youtube": "前往 YouTube 頻道",
    }
    platform_items: list[str] = []
    for key, url, btn_label in episode_platform_links(site, ep, platform_labels):
        btn_cls = "btn btn-youtube share-platform-btn" if key == "youtube_music" else "btn btn-secondary share-platform-btn"
        platform_items.append(f"<li>{external_link(url, btn_label, btn_cls)}</li>")

    discord_url = site["links"].get("discord", {}).get("url")
    if discord_url:
        platform_items.append(
            f'<li>{external_link(discord_url, "加入 Discord 社群討論本集", "btn btn-secondary share-platform-btn")}</li>'
        )

    short_summary = short_description(ep["summary"], 90)
    share_copy_text = (
        f"推薦收聽《{site['site_name']}》{ep['number']}「{ep['title']}」\n"
        f"{short_summary}\n"
        f"👉 選擇平台收聽：{share_url}"
    )

    encoded_url = quote(share_url, safe="")
    encoded_text_with_url = quote(share_copy_text, safe="")
    encoded_tweet_text = quote(
        f"推薦收聽《{site['site_name']}》{ep['number']}「{ep['title']}」", safe=""
    )

    social_share_links = [
        (f"https://www.threads.net/intent/post?text={encoded_text_with_url}", "分享至 Threads"),
        (f"https://social-plugins.line.me/lineit/share?url={encoded_url}", "分享至 LINE"),
        (f"https://www.facebook.com/sharer/sharer.php?u={encoded_url}", "分享至 Facebook"),
        (f"https://twitter.com/intent/tweet?text={encoded_tweet_text}&url={encoded_url}", "分享至 X"),
    ]
    social_buttons_html = "\n            ".join(
        f'<li>{external_link(url, label, "btn btn-secondary share-social-btn")}</li>'
        for url, label in social_share_links
    )

    json_ld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": full_title,
        "description": description,
        "url": share_url,
        "inLanguage": site["language"],
        "mainEntity": {
            "@type": "PodcastEpisode",
            "name": f"{ep['number']}：{ep['title']}",
            "episodeNumber": episode_number_int(ep),
            "url": episode_url,
        },
    }
    head_html = render_head(
        site=site,
        root_prefix=root_prefix,
        full_title=full_title,
        description=description,
        keywords=keywords,
        # 分享頁是 noindex，不再加 canonical，避免和 noindex 互相矛盾
        canonical_url=None,
        og_title=og_title,
        og_url=share_url,
        og_type="article",
        og_episode=ep,
        json_ld_list=[json_ld],
        robots_meta="noindex, follow",
        published_time=ep["date_published"],
    )

    return f"""<!DOCTYPE html>
<html lang="{esc(site['language'])}">
{head_html}
<body class="share-page">
  <a href="#main-content" class="skip-link">跳到主要內容</a>

  <header class="share-header">
    <div class="share-container share-header-inner">
      <div class="brand-group">
        <a href="#AU" id="AU" accesskey="U" title="上方功能區塊" class="accesskey">:::</a>
        <a href="{home_href(root_prefix)}" class="site-brand"><img src="{root_prefix}assets/favicon.png" alt="" width="32" height="32" class="brand-icon" aria-hidden="true"><span>{esc(site['site_name'])}</span></a>
      </div>

      {A11Y_PANEL_HTML}
    </div>
  </header>

  <main id="main-content" class="share-main" tabindex="-1">
    <div class="share-container">
      <div class="content-anchor-bar">
        <a href="#AC" id="AC" accesskey="C" title="中央主要內容區塊" class="accesskey">:::</a>
      </div>

      <article aria-labelledby="share-episode-title">
        <section class="share-hero-card">
          <div class="share-hero-top">
            {cover_picture(root_prefix, css_class="share-cover", sizes="9rem", width=160, height=160)}
            <div class="share-hero-meta">
              <div class="meta-row">
                <span class="ep-badge">{esc(ep['number'])}</span>
                <time datetime="{esc(ep['date_published'])}">{esc(ep['date_published'])}</time>
                <span>片長 {esc(ep['duration'])}</span>
              </div>
              <h1 id="share-episode-title" class="share-title">{esc(ep['title'])}</h1>
              <p class="share-hosts">主持：{esc('、'.join(ep['hosts']))}</p>
            </div>
          </div>
          <p class="share-summary">{esc(ep['summary'])}</p>
          <ul class="tag-list share-tags" aria-label="單集主題標籤">{tags_html}</ul>
        </section>

        <section class="share-section" aria-labelledby="share-listen-heading">
          <h2 id="share-listen-heading" class="share-section-title">選擇平台收聽</h2>
          {release_notice_html(site, ep)}
          <p class="cc-note">{esc(site['cc_note'])}。</p>
          <ul class="share-platform-list">
            {''.join(platform_items)}
          </ul>
        </section>

        <section class="share-section" aria-labelledby="share-read-heading">
          <h2 id="share-read-heading" class="share-section-title">本集重點與無障礙逐字稿</h2>
          <div class="share-read-grid">
            <a href="{root_prefix}episodes/{esc(ep['slug'])}" class="btn btn-secondary share-platform-btn">閱讀本集重點與章節</a>
            <a href="{root_prefix}transcripts/{esc(ep['slug'])}" class="btn btn-secondary share-platform-btn">閱讀完整逐字稿</a>
          </div>
        </section>

        <section class="card share-tools-card" aria-labelledby="share-tools-heading">
          <h2 id="share-tools-heading" class="share-section-title">分享這集給朋友</h2>
          <div class="share-url-field">
            <label for="share-url-input">本集專屬分享網址</label>
            <div class="share-url-row">
              <input type="url" id="share-url-input" value="{esc(share_url)}" readonly aria-label="本集專屬分享網址">
              <button type="button" class="btn btn-primary" data-copy-url="{esc(share_url)}">複製連結</button>
            </div>
          </div>

          <div class="btn-group share-action-row">
            <button type="button" class="btn btn-secondary" data-copy-text="{esc(share_copy_text)}">複製推薦文案</button>
            <button type="button" class="btn btn-secondary" data-native-share data-share-title="{esc(og_title)}" data-share-text="{esc(short_summary)}" data-share-url="{esc(share_url)}" hidden>透過裝置分享</button>
          </div>

          <p id="share-status" class="search-status share-status" aria-live="polite"></p>

          <ul class="share-social-grid" aria-label="直接分享至社群平台">
            {social_buttons_html}
          </ul>
        </section>
      </article>
    </div>
  </main>

  <footer class="share-footer">
    <div class="share-container share-footer-inner">
      <a href="#AZ" id="AZ" accesskey="Z" title="下方功能區塊" class="accesskey">:::</a>
      <nav aria-label="網站精簡導覽">
        <ul class="share-footer-links">
          <li><a href="{home_href(root_prefix)}">前往官網首頁</a></li>
          <li><a href="{root_prefix}episodes/">瀏覽所有單集</a></li>
          <li><a href="{root_prefix}accessibility">無障礙宣告</a></li>
        </ul>
      </nav>
      <p class="share-copyright">© {year} {esc(site['site_name'])} Podcast. {esc(site['tagline'])}</p>
    </div>
  </footer>

  <a href="#main-content" class="back-to-top" data-back-to-top hidden><span aria-hidden="true">↑</span> 回到頂端</a>
  <script src="{root_prefix}assets/main.js{asset_version('main.js')}" defer></script>
</body>
</html>
"""


def build_about_page(site: dict[str, Any]) -> str:
    dc = site["links"]["discord"]
    host_sections = "".join(
        f"""
        <article class="card card-stack">
          <h3>{esc(h['name'])}</h3>
          <p class="meta-row">{esc(h['role'])}</p>
          <p>{esc(h['bio'])}</p>
          <p style="margin-bottom: 0.4rem; font-weight: 700;">關注與討論主題：</p>
          <ul class="tag-list">
            {''.join(f'<li class="tag">{esc(f)}</li>' for f in h['focus'])}
          </ul>
          {render_host_website_button(h)}
        </article>"""
        for h in site["hosts"]
    )

    contact_items = "".join(
        f'<li>{esc(c["label"])}信箱：<a href="mailto:{esc(c["email"])}">{esc(c["email"])}</a></li>'
        for c in site.get("contacts", [])
    )

    main_html = f"""
      <nav class="breadcrumb" aria-label="目前位置">
        <ol>
          <li><a href="./">首頁</a></li>
          <li aria-current="page">關於我們</li>
        </ol>
      </nav>

      <div class="reading-container">
        <h1>關於《{esc(site['site_name'])}》</h1>
        <p class="hero-tagline">{esc(site['tagline'])}</p>
        <p>{esc(site['description'])}</p>
        <p>
          同一個現象，可以有很多種看法。我們不想用二元、我族非我族的方式看世界，而是試著把「從 A 想到 B」的過程完整說清楚，帶給你不一樣的觀點。
        </p>
        <blockquote class="manifesto-quote">
          請用我們說了什麼來認識我們，而不是學經歷或智商。
        </blockquote>

        <section class="section" aria-labelledby="about-hosts">
          <h2 id="about-hosts">主持人介紹</h2>
          {host_sections}
        </section>

        <section class="section" aria-labelledby="about-community">
          <h2 id="about-community">在哪裡收聽與加入討論</h2>
          <p>如果你喜歡我們的討論風格，或對任何一集的論述有不同想法，歡迎透過以下平台收聽並加入社群對話：</p>
          <div class="btn-group">
            {''.join(external_link(item['url'], '前往 YouTube Music 收聽' if key == 'youtube_music' else item['label'], 'btn btn-youtube' if key == 'youtube_music' else 'btn btn-secondary') for key, item in get_podcast_platforms(site))}
            {external_link(dc['url'], '加入 Discord 群組一起聊天', 'btn btn-secondary')}
          </div>
          <p class="cc-note-inline">註：{esc(site['cc_note'])}。</p>
        </section>

        <section class="section" aria-labelledby="about-contact">
          <h2 id="about-contact">聯絡我們</h2>
          <ul>
            {contact_items}
          </ul>
        </section>
      </div>
    """

    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "AboutPage",
            "name": f"關於我們｜{site['site_name']}",
            "url": f"{site['base_url']}/about",
            "description": site["description"],
        }
    ]

    return render_base_html(
        site=site,
        page_title="關於我們",
        description=site_seo_description(site),
        canonical_path="/about",
        current_nav="about",
        root_prefix="",
        main_html=main_html,
        json_ld_list=json_ld,
    )


def build_accessibility_page(
    site: dict[str, Any], episodes: list[dict[str, Any]]
) -> str:
    ep_links = "".join(
        f'<li><a href="episodes/{esc(ep["slug"])}">{esc(ep["number"])}：{esc(ep["title"])}</a>（<a href="transcripts/{esc(ep["slug"])}">完整逐字稿</a>｜<a href="share/{esc(ep["slug"])}/">分享頁</a>）</li>'
        for ep in episodes
    )
    email = site.get("email", "sw@asdtw.org")

    main_html = f"""
      <nav class="breadcrumb" aria-label="目前位置">
        <ol>
          <li><a href="./">首頁</a></li>
          <li aria-current="page">網站導覽與無障礙宣告</li>
        </ol>
      </nav>

      <div class="reading-container">
        <h1>網站導覽與無障礙 2.1 AA 設計宣告</h1>
        <p>
          本網站依循中華民國數位發展部《網站無障礙規範 2.1 版》AA 級（對應國際標準 W3C WCAG 2.1 Level AA）原則設計與建置，致力於讓所有使用者——包含使用螢幕閱讀器、純鍵盤操作、低視能或聽覺障礙的朋友——皆能順暢取得本 Podcast 的所有內容與論述。
        </p>

        <section class="section" aria-labelledby="accesskey-heading">
          <h2 id="accesskey-heading">快速鍵（Accesskey）使用說明</h2>
          <p>
            本網站於頁首、主要內容與頁尾皆設有導盲磚定位點（<code>:::</code>）。各作業系統與瀏覽器觸發方式如下：
          </p>
          <ul>
            <li><strong>Windows（Chrome / Edge / Safari）：</strong><kbd>Alt</kbd> + 快速鍵</li>
            <li><strong>Windows（Firefox）：</strong><kbd>Alt</kbd> + <kbd>Shift</kbd> + 快速鍵</li>
            <li><strong>macOS（Chrome / Edge / Safari / Firefox）：</strong><kbd>Control</kbd> + <kbd>Option</kbd> + 快速鍵</li>
          </ul>
          <div class="table-wrap">
            <table>
              <caption>本網站快速鍵對應區塊一覽表</caption>
              <thead>
                <tr>
                  <th scope="col">快速鍵</th>
                  <th scope="col">對應區塊</th>
                  <th scope="col">功能說明</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><kbd>U</kbd></td>
                  <td>上方功能區塊</td>
                  <td>包含網站名稱、主導覽列、字體大小與深淺主題切換工具列。</td>
                </tr>
                <tr>
                  <td><kbd>C</kbd></td>
                  <td>中央主要內容區塊</td>
                  <td>本頁核心文章、單集介紹與完整逐字稿所在區域（亦可於進站後按 <kbd>Tab</kbd> 鍵直接點擊「跳到主要內容」）。</td>
                </tr>
                <tr>
                  <td><kbd>Z</kbd></td>
                  <td>下方功能區塊</td>
                  <td>頁尾社群連結、網站導覽與無障礙宣告資訊。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="section" aria-labelledby="a11y-features-heading">
          <h2 id="a11y-features-heading">本網站落實的無障礙設計項目</h2>
          <ul>
            <li><strong>完整音訊文字替代方案（WCAG 1.2.1）：</strong>每一集 Podcast 皆提供分章節、附時間軸且支援關鍵字即時篩選的完整逐字稿。</li>
            <li><strong>平台 CC 字幕說明：</strong>若需搭配同步字幕收聽，目前僅於 YouTube 與 YouTube Music 平台提供 CC 字幕；使用其他 Podcast 平台收聽時，建議搭配本站各單集之完整逐字稿。</li>
            <li><strong>高對比色彩與雙主題（WCAG 1.4.3 / 1.4.11）：</strong>淺色與深色模式之內文對比度皆遠高於 4.5:1，互動元件邊框與焦點指示亦大於 3:1。</li>
            <li><strong>彈性字級與響應式重排（WCAG 1.4.4 / 1.4.10）：</strong>全站採用相對單位 <code>rem</code>，支援瀏覽器縮放至 200% 及 320px 寬度無水平捲軸，並內建「標準／大／特大」字級切換。</li>
            <li><strong>完整鍵盤操作與清晰焦點（WCAG 2.1.1 / 2.4.7）：</strong>所有按鈕、連結與搜尋欄皆可透過鍵盤操作，並具備高辨識度的焦點外框（Focus Ring）。</li>
            <li><strong>漸進增強（Progressive Enhancement）：</strong>即使在關閉 JavaScript 的環境下，所有頁面內容、導覽與完整逐字稿仍可正常閱讀。</li>
            <li><strong>降低動態效果偏好（Reduced Motion）：</strong>自動偵測作業系統的 <code>prefers-reduced-motion</code> 設定並關閉捲動動畫。</li>
          </ul>
        </section>

        <section class="section" aria-labelledby="sitemap-heading">
          <h2 id="sitemap-heading">網站架構導覽（Site Map）</h2>
          <ul>
            <li><a href="./">1. 首頁</a></li>
            <li>
              <a href="episodes/">2. 單集列表</a>
              <ul>
                {ep_links}
              </ul>
            </li>
            <li><a href="about">3. 關於我們</a></li>
            <li><a href="accessibility">4. 網站導覽與無障礙宣告</a></li>
          </ul>
        </section>

        <section class="section" aria-labelledby="feedback-heading">
          <h2 id="feedback-heading">無障礙體驗回饋</h2>
          <p>
            若您在瀏覽本網站或使用輔助科技時遇到任何操作障礙，歡迎寄信至 <a href="mailto:{esc(email)}">{esc(email)}</a> 告知我們，我們會盡速改善。
          </p>
        </section>
      </div>
    """

    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": f"網站導覽與無障礙宣告｜{site['site_name']}",
            "url": f"{site['base_url']}/accessibility",
            "description": "本網站快速鍵說明、網站架構導覽與無障礙規範 2.1 版 AA 級設計宣告。",
        }
    ]

    return render_base_html(
        site=site,
        page_title="網站導覽與無障礙宣告",
        description="《不是社工的社工》Podcast 網站導覽、快速鍵（Accesskey）說明與無障礙 2.1 AA 設計宣告。",
        canonical_path="/accessibility",
        current_nav="accessibility",
        root_prefix="",
        main_html=main_html,
        json_ld_list=json_ld,
    )


def build_404_page(site: dict[str, Any], episodes: list[dict[str, Any]]) -> str:
    """找不到頁面時顯示的 404 頁。會出現在任意路徑，所以連結與資源一律用根目錄絕對路徑。"""
    latest = episodes[0] if episodes else None
    latest_item = (
        f'<li><a href="/episodes/{esc(latest["slug"])}">收聽最新一集：{esc(latest["number"])}：{esc(latest["title"])}</a></li>'
        if latest
        else ""
    )
    email = site.get("email", "")
    report_html = (
        f'<p>如果你是從本站的連結來到這裡，歡迎寄信到 <a href="mailto:{esc(email)}">{esc(email)}</a> 告訴我們，我們會盡快修正。</p>'
        if email
        else ""
    )
    main_html = f"""
      <div class="reading-container">
        <h1>找不到這個頁面</h1>
        <p class="hero-lead">你要找的頁面不存在，可能是網址輸入錯誤，或頁面已經搬移。</p>
        <p>可以從下面幾個地方繼續：</p>
        <ul>
          <li><a href="/">回到首頁</a></li>
          <li><a href="/episodes/">瀏覽所有單集與逐字稿</a></li>
          {latest_item}
          <li><a href="/accessibility">查看網站導覽</a></li>
        </ul>
        {report_html}
      </div>
    """
    return render_base_html(
        site=site,
        page_title="找不到頁面",
        description=f"《{site['site_name']}》找不到這個頁面，請從首頁或單集列表繼續瀏覽。",
        canonical_path="/404.html",
        current_nav="",
        root_prefix="/",
        main_html=main_html,
        json_ld_list=[],
        robots_meta="noindex, follow",
    )


def build_web_manifest(site: dict[str, Any]) -> str:
    manifest = {
        "name": f"{site['site_name']} Podcast",
        "short_name": site["site_name"],
        "description": site["tagline"],
        "lang": site["language"],
        "start_url": "/",
        "scope": "/",
        "display": "browser",
        "background_color": "#faf8f2",
        "theme_color": "#111d3b",
        "icons": [
            {"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/assets/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def build_sitemap_xml(site: dict[str, Any], episodes: list[dict[str, Any]]) -> str:
    base = site["base_url"].rstrip("/")
    # 以最新一集的發布日當作列表類頁面的更新日，避免每次部署都改動 lastmod
    latest = max(
        (episode_modified_date(ep) for ep in episodes),
        default=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    urls = [
        (f"{base}/", latest, "1.0"),
        (f"{base}/episodes/", latest, "0.9"),
        (f"{base}/about", latest, "0.7"),
        (f"{base}/accessibility", latest, "0.5"),
    ]
    for ep in episodes:
        modified = episode_modified_date(ep)
        urls.append((f"{base}/episodes/{ep['slug']}", modified, "0.9"))
        urls.append((f"{base}/transcripts/{ep['slug']}", modified, "0.8"))

    entries = "\n".join(
        f"""  <url>
    <loc>{esc(loc)}</loc>
    <lastmod>{esc(lastmod)}</lastmod>
    <priority>{priority}</priority>
  </url>"""
        for loc, lastmod, priority in urls
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""


# 訓練型 AI 爬蟲：收集內容拿去訓練模型，不讓它們爬 /transcripts/ 下的完整逐字稿。
# 搜尋型／使用者觸發的爬蟲（OAI-SearchBot、ChatGPT-User、Claude-SearchBot、Claude-User、
# PerplexityBot、Perplexity-User、DuckAssistBot、MistralAI-User、YouBot、PetalBot）
# 刻意不列在這裡：它們是在使用者搜尋時抓網頁並附上連結，適用一般搜尋引擎的規則。
AI_CRAWLER_USER_AGENTS = [
    "GPTBot",
    "ClaudeBot",
    "Claude-Web",
    "anthropic-ai",
    "Google-Extended",
    "Google-CloudVertexBot",
    "Applebot-Extended",
    "Meta-ExternalAgent",
    "Meta-ExternalFetcher",
    "FacebookBot",
    "Amazonbot",
    "CCBot",
    "Bytespider",
    "cohere-ai",
    "cohere-training-data-crawler",
    "AI2Bot",
    "Ai2Bot-Dolma",
    "Diffbot",
    "Timpibot",
    "omgili",
    "omgilibot",
    "Webzio-Extended",
    "PanguBot",
]


def build_robots_txt(site: dict[str, Any]) -> str:
    ai_agents_block = "\n".join(f"User-agent: {ua}" for ua in AI_CRAWLER_USER_AGENTS)
    return (
        "# 允許一般搜尋引擎（Google、Bing 等）與 AI 搜尋型爬蟲（ChatGPT 搜尋、Claude、\n"
        "# Perplexity 等，使用者搜尋時引用並附上連結）完整索引全站與逐字稿\n"
        "User-agent: *\n"
        "Allow: /\n\n"
        "# 訓練型 AI 爬蟲可以爬網站主體內容（首頁、關於我們、單集簡介與重點提要），\n"
        "# 但禁止爬取 /transcripts/ 下的完整逐字稿\n"
        f"{ai_agents_block}\n"
        "Disallow: /transcripts/\n"
        "Allow: /\n\n"
        f"Sitemap: {site['base_url'].rstrip('/')}/sitemap.xml\n"
    )


def build_site(out_dir: Path) -> None:
    site = json.loads((DATA_DIR / "site.json").read_text(encoding="utf-8"))

    episodes_dir = CONTENT_DIR / "episodes"
    episodes: list[dict[str, Any]] = []
    episode_transcripts: dict[str, list[dict[str, Any]]] = {}

    if episodes_dir.exists():
        for meta_path in sorted(episodes_dir.glob("*/meta.json")):
            ep = json.loads(meta_path.read_text(encoding="utf-8"))
            srt_path = meta_path.parent / "transcript.srt"
            cues = parse_srt(srt_path)
            chapter_groups = group_cues_by_chapters(cues, ep.get("chapters", []))
            episodes.append(ep)
            episode_transcripts[ep["slug"]] = chapter_groups

    # 依發布日期由新到舊排序
    # 同一天發布時以整數集數決定先後（字串排序會把 ep10 排在 ep2 前面）
    episodes.sort(
        key=lambda e: (e["date_published"], episode_number_int(e)), reverse=True
    )

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "episodes").mkdir(parents=True, exist_ok=True)
    (out_dir / "transcripts").mkdir(parents=True, exist_ok=True)
    (out_dir / "share").mkdir(parents=True, exist_ok=True)

    # 複製靜態資源
    if STATIC_DIR.exists():
        shutil.copytree(STATIC_DIR, out_dir, dirs_exist_ok=True)

    # 寫入各 HTML 頁面
    (out_dir / "index.html").write_text(
        build_home_page(site, episodes), encoding="utf-8"
    )
    (out_dir / "episodes" / "index.html").write_text(
        build_episodes_index_page(site, episodes), encoding="utf-8"
    )
    for ep in episodes:
        (out_dir / "episodes" / f"{ep['slug']}.html").write_text(
            build_episode_detail_page(
                site, ep, episode_transcripts[ep["slug"]], episodes
            ),
            encoding="utf-8",
        )
        (out_dir / "transcripts" / f"{ep['slug']}.html").write_text(
            build_episode_transcript_page(
                site, ep, episode_transcripts[ep["slug"]], episodes
            ),
            encoding="utf-8",
        )
        share_dir = out_dir / "share" / ep["slug"]
        share_dir.mkdir(parents=True, exist_ok=True)
        (share_dir / "index.html").write_text(
            build_episode_share_page(site, ep),
            encoding="utf-8",
        )
    (out_dir / "about.html").write_text(build_about_page(site), encoding="utf-8")
    (out_dir / "accessibility.html").write_text(
        build_accessibility_page(site, episodes), encoding="utf-8"
    )

    (out_dir / "404.html").write_text(build_404_page(site, episodes), encoding="utf-8")

    # SEO 與 GitHub Pages 必要檔案
    (out_dir / "site.webmanifest").write_text(
        build_web_manifest(site), encoding="utf-8"
    )
    (out_dir / "sitemap.xml").write_text(
        build_sitemap_xml(site, episodes), encoding="utf-8"
    )
    (out_dir / "robots.txt").write_text(
        build_robots_txt(site),
        encoding="utf-8",
    )
    if site.get("domain"):
        (out_dir / "CNAME").write_text(f"{site['domain']}\n", encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    print(f"Built {len(episodes)} episode(s) -> {out_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Podcast static site.")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT_DIR / "_site",
        help="Output directory (default: _site)",
    )
    args = parser.parse_args()
    build_site(args.out)


if __name__ == "__main__":
    main()
