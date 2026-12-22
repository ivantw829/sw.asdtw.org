/**
 * 《不是社工的社工》漸進增強無障礙腳本
 * 即使完全關閉 JavaScript，所有頁面內容、導覽與逐字稿皆可正常閱讀與操作。
 */
(function () {
  "use strict";

  const root = document.documentElement;
  root.classList.add("js");

  // 部分瀏覽器的隱私模式會讓 localStorage 丟出例外；包起來避免整支腳本中斷
  function storageGet(key) {
    try {
      return window.localStorage.getItem(key);
    } catch (err) {
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (err) {
      /* 無法儲存時仍套用本次設定，只是下次造訪不會記住 */
    }
  }

  const mq = function (query) {
    return window.matchMedia ? window.matchMedia(query) : { matches: false };
  };

  function onChange(list, fn) {
    if (list.addEventListener) list.addEventListener("change", fn);
    else if (list.addListener) list.addListener(fn);
  }

  /* ------------------------------------------------------------------
   * 0. 頁首「Aa」面板、章節目錄與章節線
   * ------------------------------------------------------------------ */
  // 點面板外或按 Esc 收起
  const displayPanel = document.querySelector(".display");
  if (displayPanel) {
    document.addEventListener("click", function (event) {
      if (displayPanel.open && !displayPanel.contains(event.target)) displayPanel.open = false;
    });
    displayPanel.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && displayPanel.open) {
        displayPanel.open = false;
        displayPanel.querySelector("summary").focus();
      }
    });
    displayPanel.addEventListener("focusout", function (event) {
      if (event.relatedTarget && !displayPanel.contains(event.relatedTarget)) displayPanel.open = false;
    });
  }

  // 逐字稿章節目錄：桌機（≥ 60rem）展開成側欄，手機收合在頂端；點章節後收起
  const tocDetails = document.querySelector("[data-toc-details]");
  const wide = mq("(min-width: 60rem)");
  const stickyControls = document.querySelector(".transcript-controls");

  // 錨點跳轉時，扣掉黏在上方的目錄列與搜尋列高度
  function updateStickyOffset() {
    if (!stickyControls) return;
    const summary = tocDetails && !wide.matches ? tocDetails.querySelector("summary") : null;
    const bar = summary ? summary.offsetHeight + 2 : 0;
    stickyControls.style.top = bar ? bar + "px" : "";
    root.style.setProperty("--sticky-offset", bar + stickyControls.offsetHeight + "px");
  }

  if (tocDetails) {
    const syncToc = function () {
      tocDetails.open = wide.matches;
      updateStickyOffset();
    };
    syncToc();
    onChange(wide, syncToc);
    tocDetails.addEventListener("click", function (event) {
      if (!wide.matches && event.target.closest("a")) tocDetails.open = false;
    });
    tocDetails.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !wide.matches && tocDetails.open) {
        tocDetails.open = false;
        tocDetails.querySelector("summary").focus();
      }
    });
  }
  updateStickyOffset();
  window.addEventListener("resize", updateStickyOffset);

  // 從外部連到段落或章節時，網頁字型載入會改變上方文字的高度；
  // 字型就緒後，若使用者還沒自己捲動，就重新對準目標一次
  if (stickyControls && window.location.hash && document.fonts && document.fonts.ready) {
    let moved = false;
    ["wheel", "touchstart", "keydown", "pointerdown"].forEach(function (type) {
      window.addEventListener(type, function () { moved = true; }, { once: true, passive: true });
    });
    window.addEventListener("load", function () {
      document.fonts.ready.then(function () {
        const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
        if (target && !moved) target.scrollIntoView({ behavior: "instant" });
      });
    });
  }

  // 逐字稿：標示目前讀到哪一章
  const tocNow = document.querySelector("[data-toc-now]");
  const readingChapters = Array.from(document.querySelectorAll(".transcript-chapter"));
  if (tocDetails && readingChapters.length) {
    const tocNav = tocDetails.querySelector("nav");
    const total = tocNow ? tocNow.textContent : "";
    let currentId = "";
    let queued = false;
    const updateCurrentChapter = function () {
      queued = false;
      const line = (stickyControls ? stickyControls.getBoundingClientRect().bottom : 0) + 48;
      let active = "";
      readingChapters.forEach(function (ch) {
        if (!ch.hidden && ch.getBoundingClientRect().top <= line) active = ch.id;
      });
      if (active === currentId) return;
      currentId = active;
      tocDetails.querySelectorAll("[aria-current]").forEach(function (a) {
        a.removeAttribute("aria-current");
      });
      const link = active && tocDetails.querySelector('a[href="#' + active + '"]');
      if (!link) {
        if (tocNow) tocNow.textContent = total;
        return;
      }
      link.setAttribute("aria-current", "location");
      if (tocNow) tocNow.textContent = wide.matches ? total : link.lastElementChild.textContent;
      // 只捲動目錄本身，不動到頁面
      const box = tocNav.getBoundingClientRect();
      const row = link.getBoundingClientRect();
      if (row.top < box.top || row.bottom > box.bottom) {
        tocNav.scrollTop += row.top - box.top - box.height / 3;
      }
    };
    const queueCurrentChapter = function () {
      if (queued) return;
      queued = true;
      window.requestAnimationFrame(updateCurrentChapter);
    };
    window.addEventListener("scroll", queueCurrentChapter, { passive: true });
    window.addEventListener("resize", queueCurrentChapter);
    updateCurrentChapter();
  }

  // 單集頁：指到或聚焦某一章時，A→B 線上對應的一段亮起
  document.querySelectorAll("[data-ab]").forEach(function (box) {
    const list = box.querySelector(".stops");
    if (!list) return;
    function trace(event) {
      const li = event.target.closest("li[data-ch]");
      const id = li ? li.getAttribute("data-ch") : "";
      let found = false;
      box.querySelectorAll(".ab-line i").forEach(function (seg) {
        const on = seg.getAttribute("data-ch") === id;
        seg.classList.toggle("is-on", on);
        found = found || on;
      });
      box.classList.toggle("is-tracing", found);
    }
    function clear() {
      box.classList.remove("is-tracing");
    }
    list.addEventListener("pointerover", trace);
    list.addEventListener("focusin", trace);
    list.addEventListener("pointerleave", clear);
    list.addEventListener("focusout", clear);
  });

  const backToTop = document.querySelector("[data-back-to-top]");
  if (backToTop) {
    let ticking = false;
    function updateBackToTop() {
      ticking = false;
      const show = window.scrollY > window.innerHeight * 1.2;
      if (backToTop.hidden === show) backToTop.hidden = !show;
    }
    window.addEventListener(
      "scroll",
      function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(updateBackToTop);
        }
      },
      { passive: true }
    );
    updateBackToTop();
  }

  /* ------------------------------------------------------------------
   * 1. 深淺主題切換（尊重系統 prefers-color-scheme）
   * ------------------------------------------------------------------ */
  const themeBtn = document.getElementById("theme-toggle");
  const savedTheme = storageGet("sw-theme");
  const systemPrefersDark =
    window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  // 按鈕文字固定為「深色模式」，開關狀態只用 aria-pressed 表達，
  // 避免螢幕閱讀器讀出「淺色模式，已按下」這種互相矛盾的狀態
  function applyTheme(theme) {
    const dark = theme === "dark";
    root.setAttribute("data-theme", dark ? "dark" : "light");
    if (themeBtn) {
      themeBtn.setAttribute("aria-pressed", dark ? "true" : "false");
    }
  }

  applyTheme(
    savedTheme === "dark" || savedTheme === "light"
      ? savedTheme
      : systemPrefersDark
        ? "dark"
        : "light"
  );

  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      storageSet("sw-theme", next);
      applyTheme(next);
    });
  }

  /* ------------------------------------------------------------------
   * 2. 字級調整（標準 / 偏大 / 特大）
   * ------------------------------------------------------------------ */
  const scaleButtons = document.querySelectorAll("[data-font-scale]");
  const savedScale = storageGet("sw-font-scale") || "1";

  function applyFontScale(scale) {
    root.style.setProperty("--base-font-scale", scale);
    scaleButtons.forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-font-scale") === scale ? "true" : "false");
    });
  }

  applyFontScale(savedScale);

  scaleButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      const scale = btn.getAttribute("data-font-scale");
      storageSet("sw-font-scale", scale);
      applyFontScale(scale);
    });
  });

  /* ------------------------------------------------------------------
   * 3. 逐字稿搜尋與時間軸切換（單集頁專用）
   * ------------------------------------------------------------------ */
  const searchInput = document.getElementById("transcript-search");
  const searchStatus = document.getElementById("transcript-search-status");
  const transcriptContainer = document.getElementById("transcript-content");
  const toggleTimeBtn = document.getElementById("toggle-timestamps");

  if (toggleTimeBtn && transcriptContainer) {
    toggleTimeBtn.addEventListener("click", function () {
      const hidden = transcriptContainer.classList.toggle("hide-timestamps");
      toggleTimeBtn.setAttribute("aria-pressed", hidden ? "true" : "false");
      toggleTimeBtn.textContent = hidden ? "顯示時間" : "隱藏時間";
    });
  }

  if (searchInput && transcriptContainer) {
    const blocks = Array.from(transcriptContainer.querySelectorAll(".transcript-block"));
    const chapters = Array.from(transcriptContainer.querySelectorAll(".transcript-chapter"));

    // 儲存原始純文字，避免重複 highlight 破壞 DOM
    blocks.forEach(function (block) {
      const p = block.querySelector(".transcript-text");
      if (p) {
        block.dataset.originalText = p.textContent;
      }
    });

    function escapeRegex(str) {
      return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }

    function escapeHtml(str) {
      return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function runSearch() {
      const query = searchInput.value.trim();
      let matchedCount = 0;

      if (!query) {
        blocks.forEach(function (block) {
          block.hidden = false;
          const p = block.querySelector(".transcript-text");
          if (p) p.textContent = block.dataset.originalText || "";
        });
        chapters.forEach(function (ch) {
          ch.hidden = false;
        });
        if (searchStatus) searchStatus.textContent = "";
        updateStickyOffset();
        return;
      }

      const regex = new RegExp("(" + escapeRegex(query) + ")", "gi");

      blocks.forEach(function (block) {
        const text = block.dataset.originalText || "";
        const p = block.querySelector(".transcript-text");
        if (text.toLowerCase().includes(query.toLowerCase())) {
          block.hidden = false;
          matchedCount += 1;
          if (p) {
            p.innerHTML = escapeHtml(text).replace(regex, "<mark>$1</mark>");
          }
        } else {
          block.hidden = true;
          if (p) p.textContent = text;
        }
      });

      chapters.forEach(function (ch) {
        const visibleInChapter = ch.querySelector(".transcript-block:not([hidden])");
        ch.hidden = !visibleInChapter;
      });

      if (searchStatus) {
        searchStatus.textContent =
          matchedCount > 0
            ? "在逐字稿中找到 " + matchedCount + " 個符合「" + query + "」的段落。"
            : "找不到包含「" + query + "」的逐字稿段落。";
      }
      updateStickyOffset();
      // 在長文中段搜尋時，把畫面帶回第一筆結果，而不是停在篩選後的隨機位置
      if (stickyControls) {
        const gap =
          transcriptContainer.getBoundingClientRect().top - stickyControls.getBoundingClientRect().bottom;
        if (gap < 0) window.scrollBy({ top: gap, behavior: "instant" });
      }
    }

    // 注音、倉頡等輸入法選字期間不篩選，選定後才搜尋；
    // 並延遲 200 毫秒，避免每打一個字就重新篩選、讓螢幕閱讀器連續播報筆數
    let composing = false;
    let searchTimer = 0;

    function scheduleSearch() {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(runSearch, 200);
    }

    searchInput.addEventListener("compositionstart", function () {
      composing = true;
    });
    searchInput.addEventListener("compositionend", function () {
      composing = false;
      scheduleSearch();
    });
    searchInput.addEventListener("input", function (event) {
      if (composing || event.isComposing) return;
      scheduleSearch();
    });
    // 按 Enter 或點清除鈕時立即搜尋
    searchInput.addEventListener("search", function () {
      window.clearTimeout(searchTimer);
      runSearch();
    });
  }

  /* ------------------------------------------------------------------
   * 4. 單集列表標籤篩選（單集列表頁專用）
   * ------------------------------------------------------------------ */
  const filterBtns = document.querySelectorAll("[data-tag-filter]");
  const episodeCards = document.querySelectorAll("[data-episode-tags]");
  const filterStatus = document.getElementById("episode-filter-status");

  if (filterBtns.length && episodeCards.length) {
    filterBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        const selected = btn.getAttribute("data-tag-filter");
        filterBtns.forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });

        let visibleCount = 0;
        episodeCards.forEach(function (card) {
          const tags = (card.getAttribute("data-episode-tags") || "").split(",");
          const show = selected === "all" || tags.includes(selected);
          card.hidden = !show;
          if (show) visibleCount += 1;
        });

        if (filterStatus) {
          filterStatus.textContent =
            selected === "all"
              ? "目前顯示全部 " + visibleCount + " 集。"
              : "已篩選標籤「" + selected + "」，共 " + visibleCount + " 集。";
        }
      });
    });
  }

  /* ------------------------------------------------------------------
   * 5. 單集分享工具（/share/<slug>/ 分享頁專用）
   * ------------------------------------------------------------------ */
  const shareStatus = document.getElementById("share-status");
  const copyUrlBtn = document.querySelector("[data-copy-url]");
  const copyTextBtn = document.querySelector("[data-copy-text]");
  const nativeShareBtn = document.querySelector("[data-native-share]");
  const shareUrlInput = document.getElementById("share-url-input");

  function announceShareStatus(message) {
    if (shareStatus) {
      shareStatus.textContent = message;
    }
  }

  function flashButtonLabel(btn, temporaryLabel) {
    if (!btn.dataset.originalLabel) {
      btn.dataset.originalLabel = btn.textContent;
    }
    btn.textContent = temporaryLabel;
    window.clearTimeout(Number(btn.dataset.flashTimer || 0));
    btn.dataset.flashTimer = String(
      window.setTimeout(function () {
        btn.textContent = btn.dataset.originalLabel;
      }, 2200)
    );
  }

  function copyString(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.top = "-9999px";
      document.body.appendChild(textarea);
      textarea.select();
      try {
        const ok = document.execCommand("copy");
        document.body.removeChild(textarea);
        if (ok) resolve();
        else reject(new Error("copy failed"));
      } catch (err) {
        document.body.removeChild(textarea);
        reject(err);
      }
    });
  }

  if (shareUrlInput) {
    shareUrlInput.addEventListener("click", function () {
      shareUrlInput.select();
    });
  }

  if (copyUrlBtn) {
    copyUrlBtn.addEventListener("click", function () {
      const url = copyUrlBtn.getAttribute("data-copy-url") || window.location.href;
      copyString(url)
        .then(function () {
          flashButtonLabel(copyUrlBtn, "已複製連結 ✓");
          announceShareStatus("已複製本集分享連結到剪貼簿。");
        })
        .catch(function () {
          announceShareStatus("無法自動複製，請直接選取上方網址欄位複製。");
        });
    });
  }

  if (copyTextBtn) {
    copyTextBtn.addEventListener("click", function () {
      const text = copyTextBtn.getAttribute("data-copy-text") || "";
      if (!text) return;
      copyString(text)
        .then(function () {
          flashButtonLabel(copyTextBtn, "已複製文案 ✓");
          announceShareStatus("已複製推薦文案與分享連結到剪貼簿。");
        })
        .catch(function () {
          announceShareStatus("無法自動複製推薦文案，請改用複製連結或社群分享按鈕。");
        });
    });
  }

  if (nativeShareBtn && typeof navigator.share === "function") {
    nativeShareBtn.hidden = false;
    nativeShareBtn.addEventListener("click", function () {
      const title = nativeShareBtn.getAttribute("data-share-title") || document.title;
      const text = nativeShareBtn.getAttribute("data-share-text") || "";
      const url = nativeShareBtn.getAttribute("data-share-url") || window.location.href;
      navigator
        .share({ title: title, text: text, url: url })
        .then(function () {
          announceShareStatus("已完成分享。");
        })
        .catch(function (err) {
          if (err && err.name === "AbortError") return;
          announceShareStatus("無法開啟系統分享視窗，請改用複製連結或下方社群按鈕。");
        });
    });
  }

  /* ------------------------------------------------------------------
   * 6. 新單集上架延遲提示
   *    頁面預設隱藏，上架後 2 小時內（data-release-until 之前）才顯示；
   *    網站是靜態的，不會在時間到時重新建置，所以由瀏覽器依當下時間判斷。
   * ------------------------------------------------------------------ */
  document.querySelectorAll(".release-notice[data-release-until]").forEach(function (el) {
    const until = Date.parse(el.getAttribute("data-release-until"));
    if (!isNaN(until) && Date.now() < until) el.hidden = false;
  });

  /* ------------------------------------------------------------------
   * 7. 單集 YouTube 影片：點擊縮圖後才載入播放器
   *    沒點之前不載入任何 YouTube 程式；沒有 JS 時縮圖就是一般的 YouTube 連結。
   * ------------------------------------------------------------------ */
  document.querySelectorAll(".video-embed[data-youtube-id]").forEach(function (box) {
    const link = box.querySelector(".video-facade");
    const id = box.getAttribute("data-youtube-id");
    if (!link || !/^[A-Za-z0-9_-]{11}$/.test(id)) return;
    link.removeAttribute("target");
    const hint = link.querySelector(".sr-only");
    if (hint) hint.textContent = "（YouTube）";
    link.setAttribute("role", "button");
    link.addEventListener("click", function (event) {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const iframe = document.createElement("iframe");
      iframe.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1&rel=0&cc_load_policy=1";
      iframe.title = box.getAttribute("data-youtube-title") || "YouTube 影片播放器";
      iframe.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      iframe.allowFullscreen = true;
      iframe.referrerPolicy = "strict-origin-when-cross-origin";
      box.replaceChildren(iframe);
      iframe.focus();
    });
    link.addEventListener("keydown", function (event) {
      if (event.key === " ") {
        event.preventDefault();
        link.click();
      }
    });
  });
})();
