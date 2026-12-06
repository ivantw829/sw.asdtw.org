/**
 * 《不是社工的社工》漸進增強無障礙腳本
 * 即使完全關閉 JavaScript，所有頁面內容、導覽與逐字稿皆可正常閱讀與操作。
 */
(function () {
  "use strict";

  const root = document.documentElement;

  /* ------------------------------------------------------------------
   * 1. 深淺主題切換（尊重系統 prefers-color-scheme）
   * ------------------------------------------------------------------ */
  const themeBtn = document.getElementById("theme-toggle");
  const savedTheme = localStorage.getItem("sw-theme");
  const systemPrefersDark =
    window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  function applyTheme(theme) {
    if (theme === "dark") {
      root.setAttribute("data-theme", "dark");
      if (themeBtn) {
        themeBtn.setAttribute("aria-pressed", "true");
        themeBtn.textContent = "淺色模式";
      }
    } else {
      root.removeAttribute("data-theme");
      if (themeBtn) {
        themeBtn.setAttribute("aria-pressed", "false");
        themeBtn.textContent = "深色模式";
      }
    }
  }

  applyTheme(savedTheme || (systemPrefersDark ? "dark" : "light"));

  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      localStorage.setItem("sw-theme", next);
      applyTheme(next);
    });
  }

  /* ------------------------------------------------------------------
   * 2. 字級調整（標準 / 偏大 / 特大）
   * ------------------------------------------------------------------ */
  const scaleButtons = document.querySelectorAll("[data-font-scale]");
  const savedScale = localStorage.getItem("sw-font-scale") || "1";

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
      localStorage.setItem("sw-font-scale", scale);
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
      toggleTimeBtn.textContent = hidden ? "顯示時間軸" : "隱藏時間軸";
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

    searchInput.addEventListener("input", function () {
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
})();
