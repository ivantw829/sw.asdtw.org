# 《不是社工的社工》Podcast 官方網站

> **這裡全是論述，我們沒有感情。**

本專案為 Podcast 節目 **《不是社工的社工》**（[sw.asdtw.org](https://sw.asdtw.org)）的官方靜態網站原始碼，由同名 YouTube 頻道的**馬尾**與 18 歲倡議者**[賴奕帆](https://me.asdtw.org)**共同主持。

同一個現象，可以有很多種看法。我們不想用二元、我族非我族的方式看世界，而是試著把「從 A 想到 B」的過程完整說清楚，帶給你不一樣的觀點。請用我們說了什麼來認識我們，而不是學經歷或智商。

- ▶ **SoundOn 聲浪**：[前往收聽](https://player.soundon.fm/p/d6f9a61f-d20c-44a0-9a65-38d9400efb67)
- ▶ **Spotify**：[前往收聽](https://open.spotify.com/show/2hmCsmkuCeb4Tv3nypqdVI)
- ▶ **KKBOX**：[前往收聽](https://podcast.kkbox.com/tw/channel/5YDGGVOabD2upaKIBj)
- ▶ **YouTube Music**：[前往收聽](https://music.youtube.com/playlist?list=PLMJuRWEq_T2E)
- ▶ **YouTube 頻道**：[不是社工的社工](https://www.youtube.com/@nonsocialworker)
- ▶ **Discord 社群**：[加入群組一起聊天](https://discord.gg/YJqMPd3Aep)

---

## 網站特色

- **純靜態、零相依建置**：僅使用 Python 3 標準函式庫（`scripts/build.py`）將單集設定檔與 `.srt` 逐字稿編譯為純靜態 HTML，由 GitHub Actions 自動部署至 GitHub Pages。
- **SEO 搜尋引擎最佳化**：
  - 每集提供純靜態完整逐字稿，利於搜尋引擎索引長尾議題關鍵字。
  - 內建 JSON-LD 結構化資料（`WebSite`、`PodcastSeries`、`PodcastEpisode`、`BreadcrumbList`）。
  - 自動產出 `sitemap.xml`、`robots.txt`、`canonical`、Open Graph 與 Twitter Card。
- **無障礙標章 2.1 AA 級（WCAG 2.1 AA）設計**：
  - 每集皆附分章節、可即時關鍵字搜尋與開關時間軸的完整逐字稿（WCAG 1.2.1）。
  - 內建「跳到主要內容」連結、台灣無障礙標準導盲磚快速鍵 `:::`（`U` / `C` / `Z`）與專屬《網站導覽與無障礙宣告》頁。
  - 淺色／深色雙高對比主題、三段字級縮放、完整鍵盤操作與清晰 `:focus-visible` 焦點外框。
  - 漸進增強設計，關閉 JavaScript 仍可正常閱讀全站與逐字稿。

---

## 快速開始（本機建置與預覽）

需安裝 Python 3（macOS 與 Linux 皆已內建，無需額外安裝套件）：

```bash
# 1. 建置靜態網站至 _site/
python3 scripts/build.py

# 2. 啟動本機預覽伺服器
python3 -m http.server 8000 --directory _site
```

接著在瀏覽器開啟 `http://localhost:8000` 即可預覽。

---

## 目錄結構

```text
.
├── brand/                       # 原始高解析品牌素材（如 Podcast_4000x4000.png）
├── data/site.json               # 全站設定（節目介紹、主持人、議題、收聽與社群連結）
├── content/episodes/            # 各單集資料夾（每集含 meta.json 與 transcript.srt）
│   └── ep0/
├── static/assets/               # CSS、漸進增強 JS、最佳化封面與 Favicon
├── scripts/build.py             # Python 3 靜態網站產生器
├── .github/workflows/deploy.yml # GitHub Pages 自動建置與部署設定
├── LICENSE                      # 著作權聲明（All Rights Reserved）
└── WORKFLOW.md                  # 完整部署、新單集上架 SOP、SEO 與無障礙檢測手冊
```

---

## 完整工作流程

關於首次部署到 GitHub Pages、自訂網域 `sw.asdtw.org` 設定、每次上架新單集與 `.srt` 逐字稿的 SOP，以及 SEO／無障礙 2.1 AA 檢測步驟，請參閱 [WORKFLOW.md](./WORKFLOW.md)。

---

## 授權條款（License）

© 2026 不是社工的社工 Podcast. 保留所有權利（All Rights Reserved）。

本專案之所有原始碼、視覺與品牌素材、逐字稿、文案與音訊內容皆未授權任何形式之重製、改作、散布、商用或 AI／機器學習訓練。詳情請參閱 [LICENSE](./LICENSE)。
