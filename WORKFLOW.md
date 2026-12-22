# 《不是社工的社工》Podcast 網站：完整工作流程與規範手冊

本專案為純靜態、零第三方框架相依的 Podcast 官方網站，專為 **GitHub Pages** 部署、**SEO 搜尋引擎最佳化** 與 **台灣無障礙標章 2.1 AA 級（WCAG 2.1 Level AA）** 設計。

---

## 一、專案目錄結構

```text
sw.asdtw.org/
├── brand/
│   ├── Podcast_4000x4000.png     # 原始 4000×4000 封面母檔（不直接發佈至網站）
│   └── icon.png                  # 原始網站主要 Icon 母檔（產出 favicon 與 apple-touch-icon）
├── data/
│   └── site.json                 # 全站設定（節目簡介、主持人、收聽與社群連結、SEO 關鍵字）
├── content/
│   └── episodes/
│       └── ep0/
│           ├── meta.json         # 單集資訊（標題、發布日、片長、章節、重點摘要、連結）
│           └── transcript.srt    # 該集原始 SRT 逐字稿（自動轉為分章節無障礙網頁）
├── static/
│   └── assets/
│       ├── style.css             # 高對比、支援深淺色與字級縮放的樣式表
│       ├── main.js               # 漸進增強腳本（主題、字級、逐字稿即時搜尋）
│       ├── cover-800.jpg         # 800×800 網頁展示封面
│       ├── cover-400/800.webp、cover-400.jpg、asdtw-logo-440.webp、icon-192/512.png
│       │                         # 由 scripts/make_images.py 從母檔產生的多尺寸圖片（母檔更新時在本機重跑並提交）
│       ├── host-mawei／host-yifan（.webp、.png）
│       │                         # 從封面裁出的主持人肖像（透明底），同樣由 make_images.py 產生
│       ├── og-cover.jpg          # 1200×1200 方形封面（JSON-LD 用；找不到 og/ 圖時的分享備援）
│       ├── og/                   # 1200×630 社群分享預覽圖（site.jpg 全站、<slug>.jpg 單集），部署時由 make_og.py 自動產生，不進 git
│       ├── favicon.png           # 64×64 瀏覽器圖示
│       └── apple-touch-icon.png  # 180×180 行動裝置主畫面圖示
├── scripts/
│   ├── build.py                  # Python 3 靜態產生器（產出所有 HTML、404.html、sitemap.xml、robots.txt、site.webmanifest）
│   ├── make_og.py                # 產生 1200×630 社群分享圖（部署時自動執行）
│   ├── indexnow.py               # 部署後通知 Bing 等搜尋引擎有哪些網頁更新（部署時自動執行）
│   ├── serve.py                  # 本機預覽伺服器（模擬 GitHub Pages，支援不帶 .html 的網址）
│   └── make_images.py            # 產生封面／標誌的 WebP 與多尺寸版本（需 Pillow，本機手動執行）
├── .github/
│   └── workflows/
│       └── deploy.yml            # GitHub Actions 自動建置並部署至 GitHub Pages
├── README.md                     # 專案首頁說明
└── WORKFLOW.md                   # 本工作流程手冊
```

---

## 二、首次上線：GitHub Pages 與自訂網域部署流程

### 1. 初始化 Git 並推送到 GitHub
在專案根目錄執行：

```bash
git init -b main
git add .
git commit -m "feat: 初始化 Podcast 網站雛形與 EP0 逐字稿"
git remote add origin https://github.com/<你的帳號>/<你的repo名稱>.git
git push -u origin main
```

### 2. 開啟 GitHub Pages（GitHub Actions 模式）
1. 進入 GitHub Repository 的 **Settings → Pages**。
2. 在 **Build and deployment → Source** 選擇 **GitHub Actions**。
3. 之後每次推送到 `main` 分支，`.github/workflows/deploy.yml` 會在數秒內自動執行 `python3 scripts/build.py` 並完成部署。

### 3. 設定自訂網域 `sw.asdtw.org`
`build.py` 會依據 `data/site.json` 的 `"domain": "sw.asdtw.org"` 自動在 `_site/` 產出 `CNAME` 檔案：
1. 到你的 DNS 代管商（如 Cloudflare）為 `asdtw.org` 新增一筆 `CNAME` 紀錄：
   - **名稱（Name）**：`sw`
   - **目標（Target）**：`<你的GitHub帳號>.github.io`
2. 回到 GitHub Repository 的 **Settings → Pages → Custom domain**，確認顯示 `sw.asdtw.org` 並勾選 **Enforce HTTPS**。

---

## 三、日常更新：上架新單集 SOP

未來每錄完一集新 Podcast，只需 4 個步驟即可完成網頁上架與 SEO／逐字稿同步：

### 步驟 1：建立單集資料夾並放入 SRT
在 `content/episodes/` 下建立新資料夾（例如 `ep1`），放入該集的字幕檔並命名為 `transcript.srt`：
```text
content/episodes/ep1/transcript.srt
```

### 步驟 2：建立 `meta.json`
複製 `content/episodes/ep0/meta.json` 至 `content/episodes/ep1/meta.json`，並更新以下欄位：
- `slug`：`ep1`（會成為網址 `/episodes/ep1`；檔案仍輸出為 `ep1.html`，GitHub Pages 會自動對應不帶副檔名的網址）
- `number`：`EP1`
- `title`：單集標題（頁面上的大標題，可以照節目原名）
- `seo_title`（選填）：搜尋結果與社群分享用的標題，放進大家實際會搜尋的字，例如 `EP2 外籍移工亂抗議？1220 遊行、看護薪資與仲介`。網站會自動接上「｜不是社工的社工」，整串控制在 30 字左右，超過的部分 Google 會截掉。沒填就用「EPn：title」
- `seo_description`（選填）：搜尋結果下方的摘要，70～100 字，寫成完整句子。沒填就從 `summary` 自動擷取前 100 字內的完整句子
- `date_published`：`YYYY-MM-DD`
- `published_at`：實際上架時間，含時區，例如 `2026-12-15T16:00:00+08:00`。上架後 2 小時內，首頁、單集頁與分享頁會顯示「各平台推送上架時間可能有延遲，請至 SoundOn 聲浪收聽」的提示，時間到自動隱藏（由瀏覽器依當下時間判斷，不需重新部署）。沒填時以發布日 00:00 起算
- `duration` 與 `duration_iso`（例如 `42:15` 與 `PT42M15S`，供 `PodcastEpisode` 結構化資料使用）
- `tags`：3～8 個議題關鍵字標籤
- `summary`：120～200 字摘要（顯示在單集頁與結構化資料；搜尋結果摘要另用 `seo_description`）
- `key_takeaways`：3～5 條本集重點論述
- `chapters`：依據 SRT 時間軸填入章節起始時間（`HH:MM:SS`）與標題。頁面與分享圖上的「A→B」線會自動產生：略過標題以「開場」「結尾」起頭的章節後，第一章是 A、最後一章是 B，所以這兩章的標題值得取得清楚一點。每章可加 `summary`（選填，60～100 字），會顯示在單集頁的章節標題下方，讓讀者和搜尋引擎不必讀完逐字稿就知道這一章談什麼
- `links`：填入 YouTube、Apple Podcasts、Spotify 或音檔連結。還沒填的平台會先連到節目頁，頁面會自動註明「本集連結還沒補上」，補上後註記就消失。填了 `youtube`（`watch?v=` 或 `youtu.be/` 網址）後，單集頁會出現「觀看本集影片」區塊（點擊縮圖才載入 YouTube）並加上 `VideoObject` 結構化資料。Google 要求影片是頁面主體、不必點擊就載入，才會在搜尋結果顯示影片縮圖，單集頁不符合，所以不要期待縮圖
- `references`（選填）：延伸閱讀與資料來源，格式為 `[{ "title": "就業服務法", "url": "https://..." }]`。節目裡引用的數字或法規可以附上出處，會顯示在單集頁的「延伸閱讀與資料來源」
- `updates`（選填）：上架後的後續發展或更正，格式為 `[{ "date": "2026-12-22", "text": "……", "source": "中央社報導", "url": "https://..." }]`，會顯示在單集頁的「上架後更新」
- `date_modified`（選填）：單集頁內容（摘要、重點、章節摘要、更新、資料來源）修改時填 `YYYY-MM-DD`，sitemap 的 `lastmod` 與結構化資料的 `dateModified` 會跟著更新
- `transcript_modified`（選填）：逐字稿勘誤時填 `YYYY-MM-DD`，只影響逐字稿頁

### 步驟 3：本機建置與預覽
```bash
python3 scripts/build.py
python3 scripts/serve.py
```
開啟瀏覽器前往 `http://localhost:8000` 確認排版、章節跳轉、逐字稿搜尋與無障礙操作皆正常。

### 步驟 4：提交並自動部署
```bash
git add content/episodes/ep1
git commit -m "content: 新增 EP1 單集與完整逐字稿"
git push
```
GitHub Actions 會自動重新生成首頁、單集列表、單集專頁、完整逐字稿頁、單集分享頁（`/share/<slug>/`）與 `sitemap.xml` 並部署上線。

### 步驟 5：通知搜尋引擎並放上單集網址
- 部署完成後，到 Google Search Console 用「網址審查」貼上 `https://sw.asdtw.org/episodes/<slug>` 與 `https://sw.asdtw.org/transcripts/<slug>`，各按一次「要求建立索引」。
- YouTube 影片說明、SoundOn 單集說明（會同步到 Spotify、Apple Podcasts）與社群貼文，放這一集的單集頁網址與逐字稿網址，而不只放首頁。

> 小提示：每集自動生成的專屬分享頁位於 `https://sw.asdtw.org/share/<slug>/`（例如 `https://sw.asdtw.org/share/ep1/`），專為 IG 限動、Threads、LINE 與 Discord 分享設計，內含所有收聽平台按鈕、一鍵複製連結／推薦文案與社群預覽卡片（Open Graph）。

> **社群分享圖會自動產生**：GitHub Actions 部署時會先執行 `scripts/make_og.py`，依 `meta.json` 為每一集產出 1200×630 分享圖（淺黃底大字標題，下方是本集的 A→B 章節線），再由 `build.py` 套用到單集頁、逐字稿頁與分享頁。這一步若失敗不會中斷部署，分享圖會退回方形封面。想在本機先看圖長怎樣，可執行 `python3 scripts/make_og.py ep1`，產出的圖在 `static/assets/og/`。

---

## 四、SEO 最佳化檢核清單

本網站已內建以下 SEO 基礎建設：
- **純靜態 HTML 輸出**：搜尋引擎爬蟲無需執行 JS 即可完整索引每一集逐字稿（長尾關鍵字流量極高）。
- **完整結構化資料（JSON-LD）**：
  - 首頁：`WebSite` + `PodcastSeries`
  - 單集頁：`PodcastEpisode`（含主持人 `Person`、發行單位 `Organization`，有 YouTube 影片時含 `VideoObject`）+ `BreadcrumbList`
  - 逐字稿頁：`WebPage` + `BreadcrumbList`
  - 單集列表：`CollectionPage` + `BreadcrumbList`
- **技術 SEO 必備檔**：自動產生 `sitemap.xml`、`robots.txt`、每頁唯一 `<link rel="canonical">`、Open Graph 與 Twitter Card。分享頁（`/share/<slug>/`）是 `noindex`，不加 canonical。
- **搜尋結果標題與摘要**：單集可用 `seo_title`、`seo_description` 另外指定；首頁標題與摘要在 `data/site.json` 的 `seo_title`、`seo_description`，關於頁摘要在 `about_seo_description`。
- **sitemap 的更新日**：Google 只採信準確的 `lastmod`。改了首頁、單集列表、關於頁或網站導覽頁的內容時，更新 `data/site.json` 的 `pages_modified`；單集與逐字稿頁看各集的 `date_modified`、`transcript_modified`。
- **IndexNow**：部署後 GitHub Actions 會執行 `scripts/indexnow.py`，把最近兩天有更新的網址通知 Bing 等搜尋引擎（Google 不支援）。金鑰是 `data/site.json` 的 `indexnow_key`，依規定要公開在網站根目錄，不是機密。
- **大圖預覽**：可收錄的頁面都有 `max-image-preview:large`，符合 Google Discover 顯示大圖的條件。
- **robots.txt 與 AI 爬蟲**：一般搜尋引擎與 AI 搜尋型爬蟲（ChatGPT 搜尋、Claude、Perplexity 等，使用者搜尋時引用並附連結）可以爬全站；訓練型 AI 爬蟲（`GPTBot`、`ClaudeBot`、`Google-Extended`、`CCBot` 等）不能爬 `/transcripts/`。清單在 `scripts/build.py` 的 `AI_CRAWLER_USER_AGENTS`。
- **字型非同步載入**：Google Fonts 不擋首次繪製，載入前先用系統字型。

### 上線後建議執行：
1. **註冊 Google Search Console**：驗證 `sw.asdtw.org` 並提交 `https://sw.asdtw.org/sitemap.xml`。
2. **驗證結構化資料**：使用 [Google 複合式搜尋結果測試](https://search.google.com/test/rich-results) 檢查首頁與單集頁（有 YouTube 影片的單集應偵測到影片）。Google 沒有 Podcast 的複合式搜尋結果，`PodcastEpisode` 不會被列為可用項目是正常的。
3. **Bing Webmaster Tools**：從 Google Search Console 匯入網站，Bing 的索引也供 DuckDuckGo 與 ChatGPT 搜尋使用。
4. **看 GSC「成效」報表**：累積幾週資料後，找曝光高但點閱率低的查詢字，回頭調整該集的 `seo_title`、`seo_description`。
5. **更新封面與 Icon 流程**：若未來更換 `brand/Podcast_4000x4000.png`，可用 macOS 內建 `sips` 重新產出 `static/assets/` 內的 `cover-800.jpg`（800px）與 `og-cover.jpg`（1200px），再執行 `scripts/make_images.py`（主持人肖像的裁切座標寫在該檔的 `PORTRAITS`，構圖不同時要一併調整）；若更換 `brand/icon.png`，則重新產出 `apple-touch-icon.png`（180px）與 `favicon.png`（64px）。
6. **新增串流平台**：目前已在 `data/site.json` 整合 SoundOn、Spotify、KKBOX、YouTube Music、YouTube 與 Discord；未來上架 Apple Podcasts 或填入 RSS Feed 後，更新 `data/site.json` 並推送即自動顯示。

---

## 五、無障礙標章 2.1 AA 級（WCAG 2.1 AA）設計與檢測流程

### 本網站已落實之核心規範對照
| 規範項目 | WCAG 2.1 / 台灣 2.1 準則 | 本網站實作方式 |
| :--- | :--- | :--- |
| 預錄純音訊替代方案 | 1.2.1 (A) | 每集提供完整分章節、附時間軸與搜尋功能之純文字逐字稿 |
| 語意與資訊關聯 | 1.3.1 (A) | 嚴格使用 `<header>`, `<nav>`, `<main>`, `<article>`, `<footer>` 與不跳階標題 `h1`→`h2`→`h3` |
| 色彩對比度 | 1.4.3 (AA) / 1.4.11 (AA) | 淺色與深色模式的內文對比皆 > 7:1，其餘文字（藍底黃字的大標）> 4.5:1；輸入框與按鈕邊框 > 7:1。色票集中在 `style.css` 開頭，奶黃、淡藍與黃底只能配深藍字、不能配白字。改了 `--yellow`、`--navy` 時，`make_images.py`、`make_og.py` 的色碼與 `build.py` 的 `theme-color` 要一起改 |
| 縮放與重排 | 1.4.4 (AA) / 1.4.10 (AA) | 全站採用 `rem` 相對單位，支援 200% 縮放與 320px 無水平捲軸，並附字級切換按鈕 |
| 鍵盤操作與焦點 | 2.1.1 (A) / 2.4.7 (AA) | 100% 支援純鍵盤 `Tab` 操作，並設定高對比 3px `:focus-visible` 外框 |
| 略過重複區塊與導盲磚 | 2.4.1 (A) + 台灣標章慣例 | 頁首第一位設「跳到主要內容」連結，並設 `:::` 快速鍵 `U`（上方）、`C`（中央）、`Z`（下方）與專屬《網站導覽與無障礙宣告》頁 |
| 連結目的明確 | 2.4.4 (A) | 所有外部連結均附視覺 `↗` 圖示與螢幕閱讀器專用 `（另開新視窗）` 提示 |
| 頁面語言宣告 | 3.1.1 (A) | `<html lang="zh-Hant-TW">` |
| 動態訊息通知 | 4.1.3 (AA) | 逐字稿搜尋與單集篩選結果皆以 `aria-live="polite"` 即時朗讀筆數 |

### 發布前無障礙檢測步驟
1. **數位發展部 Freego 檢測軟體**：下載台灣官方「無障礙網頁檢測工具 Freego」掃描已部署之網址，確認 AA 級 0 錯誤。
2. **Chrome Lighthouse（Accessibility）**：於無痕視窗執行 Lighthouse，確認 Accessibility 與 SEO 分數皆達 95～100 分。
3. **純鍵盤實測**：拔掉滑鼠，從進站按 `Tab` 確認「跳到主要內容」、導覽列、字級切換、深淺模式、逐字稿搜尋框與章節跳轉皆可流暢操作且焦點清晰可見。
4. **螢幕閱讀器抽測**：在 macOS 使用內建 VoiceOver（`Command + F5`）抽測首頁與 EP0 逐字稿頁。
