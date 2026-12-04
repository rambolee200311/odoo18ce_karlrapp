/* Developer Portal 交互脚本：仅依赖浏览器原生 API，离线可用。 */
(() => {
  "use strict";

  const body = document.body;
  const searchInput = document.querySelector("#doc-search");
  const clearSearch = document.querySelector("[data-clear-search]");
  const searchStatus = document.querySelector("[data-search-status]");
  const searchable = [...document.querySelectorAll(".searchable")];
  const sections = [...document.querySelectorAll(".doc-section, .doc-subsection")];
  const navLinks = [...document.querySelectorAll(".nav-link")];
  const toast = document.querySelector("[data-toast]");
  let toastTimer;

  function setLanguage(language) {
    body.dataset.lang = language;
    document.documentElement.lang = language === "zh" ? "zh-CN" : "en";
    document.querySelectorAll("[data-lang-switch]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.langSwitch === language));
    });
    document.querySelectorAll("[data-copy]").forEach((button) => {
      button.textContent = language === "zh" ? "复制" : "Copy";
      button.setAttribute("aria-label", language === "zh" ? "复制代码示例" : "Copy code example");
    });
    searchInput.placeholder = language === "zh" ? "搜索接口文档" : "Search documentation";
    searchInput.setAttribute("aria-label", language === "zh" ? "搜索接口文档" : "Search documentation");
    clearSearch.setAttribute("aria-label", language === "zh" ? "清除搜索" : "Clear search");
    document.querySelector(".language-switch").setAttribute("aria-label", language === "zh" ? "语言" : "Language");
    document.querySelector(".left-sidebar").setAttribute("aria-label", language === "zh" ? "文档目录" : "Documentation directory");
    document.querySelector(".right-sidebar").setAttribute("aria-label", language === "zh" ? "本章导航" : "On this page");
    document.querySelector(".skip-link").textContent = language === "zh" ? "跳至文档内容" : "Skip to documentation";
    document.querySelector("[data-menu-toggle]").setAttribute("aria-label", language === "zh" ? "打开目录" : "Open navigation");
    if (searchInput.value.trim()) updateSearch();
  }

  document.querySelectorAll("[data-lang-switch]").forEach((button) => {
    button.addEventListener("click", () => setLanguage(button.dataset.langSwitch));
  });

  function updateSearch() {
    const query = searchInput.value.trim().toLocaleLowerCase();
    let count = 0;
    searchable.forEach((node) => {
      const match = !query || node.textContent.toLocaleLowerCase().includes(query);
      node.hidden = !match;
      if (query && match) count += 1;
    });
    sections.slice().reverse().forEach((section) => {
      const hasVisibleResult = [...section.querySelectorAll(".searchable")].some((node) => !node.hidden);
      section.hidden = Boolean(query) && !hasVisibleResult;
    });
    navLinks.forEach((link) => {
      const target = document.querySelector(link.getAttribute("href"));
      link.hidden = Boolean(query) && (!target || target.hidden);
    });
    clearSearch.hidden = !query;
    searchStatus.hidden = !query;
    if (query) {
      searchStatus.innerHTML = body.dataset.lang === "zh"
        ? `找到 <strong>${count}</strong> 个匹配内容 · 搜索会同时检查中英文`
        : `<strong>${count}</strong> matching content blocks · Search includes both English and Chinese`;
    }
  }

  searchInput.addEventListener("input", updateSearch);
  clearSearch.addEventListener("click", () => {
    searchInput.value = "";
    updateSearch();
    searchInput.focus();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) {
      event.preventDefault();
      searchInput.focus();
    }
    if (event.key === "Escape") {
      if (searchInput.value) {
        searchInput.value = "";
        updateSearch();
      }
      closeMenu();
    }
  });

  function showToast(message) {
    toast.textContent = message;
    toast.classList.add("visible");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 1800);
  }

  async function copyText(value) {
    try {
      await navigator.clipboard.writeText(value);
      return true;
    } catch (_error) {
      const temporary = document.createElement("textarea");
      temporary.value = value;
      temporary.setAttribute("readonly", "");
      temporary.style.position = "fixed";
      temporary.style.opacity = "0";
      document.body.append(temporary);
      temporary.select();
      const copied = document.execCommand("copy");
      temporary.remove();
      return copied;
    }
  }

  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const code = button.closest(".code-shell").querySelector("pre").textContent;
      const success = await copyText(code);
      showToast(success
        ? (body.dataset.lang === "zh" ? "已复制到剪贴板" : "Copied to clipboard")
        : (body.dataset.lang === "zh" ? "复制失败，请手动选择代码" : "Copy failed; select the code manually"));
    });
  });

  function escapeHtml(value) {
    return value.replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[character]);
  }

  function highlightJson(code) {
    const tokenPattern = /"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\b(?:true|false|null)\b|[{}\[\],:]/g;
    let result = "";
    let cursor = 0;
    for (const match of code.matchAll(tokenPattern)) {
      const token = match[0];
      const position = match.index;
      result += escapeHtml(code.slice(cursor, position));
      let tokenClass = "token-punctuation";
      if (token.startsWith('"')) {
        const rest = code.slice(position + token.length);
        tokenClass = /^\s*:/.test(rest) ? "token-key" : "token-string";
      } else if (/^-?\d/.test(token)) {
        tokenClass = "token-number";
      } else if (/^(?:true|false|null)$/.test(token)) {
        tokenClass = "token-literal";
      }
      result += `<span class="${tokenClass}">${escapeHtml(token)}</span>`;
      cursor = position + token.length;
    }
    return result + escapeHtml(code.slice(cursor));
  }

  document.querySelectorAll('.code-shell[data-code-language="json"] pre code').forEach((code) => {
    const raw = code.textContent;
    code.innerHTML = highlightJson(raw);
    code.closest(".code-shell").dataset.highlighted = "true";
  });

  const menuToggle = document.querySelector("[data-menu-toggle]");
  const backdrop = document.querySelector("[data-menu-close]");

  function closeMenu() {
    body.classList.remove("menu-open");
    menuToggle.setAttribute("aria-expanded", "false");
  }

  menuToggle.addEventListener("click", () => {
    const open = !body.classList.contains("menu-open");
    body.classList.toggle("menu-open", open);
    menuToggle.setAttribute("aria-expanded", String(open));
  });
  backdrop.addEventListener("click", closeMenu);
  document.querySelectorAll(".left-nav a").forEach((link) => link.addEventListener("click", closeMenu));

  function markActive(id) {
    navLinks.forEach((link) => link.classList.toggle("active", link.getAttribute("href") === `#${id}`));
  }

  const observedSections = [...document.querySelectorAll(".doc-section, .doc-subsection")];
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible.length) markActive(visible[0].target.id);
    }, { rootMargin: "-88px 0px -72% 0px", threshold: 0 });
    observedSections.forEach((section) => observer.observe(section));
  }

  setLanguage("en");
})();
