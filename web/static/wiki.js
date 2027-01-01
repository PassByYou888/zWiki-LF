(function () {
  "use strict";
  function tr(key, vars) {
    if (typeof window.ZWIKI_TR === "function") return window.ZWIKI_TR(key, vars || {});
    return key;
  }
  var IS_EN = window.ZWIKI_LANG === "en";
  var KEY = "zwiki-theme";
  var root = document.documentElement;

  function apply(t) {
    root.setAttribute("data-theme", t);
    try { localStorage.setItem(KEY, t); } catch (e) {}
    var btn = document.getElementById("themeToggle");
    if (btn) btn.setAttribute("aria-label", t === "dark" ? tr("theme.toDark") : tr("theme.toLight"));
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", t === "dark" ? "#111827" : "#1F2937");
  }
  try {
    var saved = localStorage.getItem(KEY);
    // Z·Flux baseline: light is the default; only an explicit saved choice switches to dark.
    // No third theme, no "follow system".
    if (saved === "dark") {
      root.setAttribute("data-theme", "dark");
    } else {
      root.setAttribute("data-theme", "light");
    }
  } catch (e) {}
  var themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.setAttribute("aria-label", root.getAttribute("data-theme") === "dark" ? tr("theme.toDark") : tr("theme.toLight"));
    themeBtn.addEventListener("click", function () {
      apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
  }

  // Keyboard shortcut "/" focuses the global search box.
  var globalSearch = document.getElementById("globalSearch");
  if (globalSearch) {
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "/" || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      var el = document.activeElement;
      var tag = el ? String(el.tagName || "").toLowerCase() : "";
      if (tag === "input" || tag === "textarea" || tag === "select" || (el && el.isContentEditable)) return;
      ev.preventDefault();
      globalSearch.focus();
      if (typeof globalSearch.select === "function") globalSearch.select();
    });
  }

  // Confirm destructive forms (demo reset, delete page, revert, overwrite).
  var confirms = document.querySelectorAll("form[data-confirm]");
  Array.prototype.forEach.call(confirms, function (form) {
    form.addEventListener("submit", function (ev) {
      var msg = form.getAttribute("data-confirm") || tr("confirm.default");
      if (!window.confirm(msg)) ev.preventDefault();
    });
  });

  // Restore author name in editors and submission form.
  var authorKey = "zwiki-author";
  var authorInput = document.querySelector('input[name="author"]');
  if (authorInput) {
    try {
      if (!authorInput.value) authorInput.value = localStorage.getItem(authorKey) || "";
    } catch (e) {}
    authorInput.addEventListener("change", function () {
      try { localStorage.setItem(authorKey, authorInput.value.trim()); } catch (e) {}
    });
  }

  function jsonPretty(value) {
    try { return JSON.stringify(value, null, 2); } catch (e) { return String(value); }
  }
  function setEmpty(container, text, compact) {
    container.innerHTML = "";
    var d = document.createElement("div");
    d.className = compact ? "empty compact" : "empty";
    d.textContent = text;
    container.appendChild(d);
  }

  function initPreview(opts) {
    var textarea = document.getElementById(opts.textarea);
    var pane = document.getElementById(opts.pane);
    var status = document.getElementById(opts.status);
    if (!textarea || !pane) return;
    var seq = 0;
    var timer = null;
    var cache = {};
    function setStatus(text) { if (status) status.textContent = text; }
    function render() {
      var text = textarea.value;
      if (!text.trim()) {
        setEmpty(pane, tr("preview.empty"), true);
        setStatus(tr("preview.placeholderStatus"));
        return;
      }
      if (cache[text] !== undefined) {
        pane.innerHTML = cache[text];
        setStatus(tr("preview.updatedCache"));
        return;
      }
      var my = ++seq;
      pane.classList.add("is-loading");
      setStatus(tr("preview.generating"));
      fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: text })
      }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }).then(function (data) {
        if (my !== seq) return;
        if (data && data.ok && typeof data.html === "string") {
          cache[text] = data.html;
          pane.innerHTML = data.html;
          setStatus(tr("preview.updated"));
        } else {
          setStatus(tr("preview.failed", { msg: (data && data.error && data.error.message) || tr("preview.badResponse") }));
        }
      }).catch(function (err) {
        if (my !== seq) return;
        setStatus(tr("preview.failedSave", { msg: err.message }));
      }).finally(function () {
        if (my === seq) pane.classList.remove("is-loading");
      });
    }
    function schedule() {
      clearTimeout(timer);
      timer = setTimeout(render, 280);
    }
    textarea.addEventListener("input", schedule);
    if (opts.counter) {
      var counter = document.getElementById(opts.counter);
      var updateCount = function () {
        if (counter) counter.textContent = tr("editor.counterShort", { chars: textarea.value.length });
      };
      textarea.addEventListener("input", updateCount);
      updateCount();
    }
    render();
  }

  function pad2(n) { return n < 10 ? "0" + n : "" + n; }
  function timeHM(ts) {
    var d = new Date(ts || Date.now());
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }

  window.initWikiEditor = function () {
    var form = document.getElementById("editorForm");
    var textarea = document.getElementById("editorText");
    if (!form || !textarea) return;
    var titleInput = document.getElementById("titleInput");
    var categorySelect = document.getElementById("categorySelect");
    var tagsInput = document.getElementById("tagsInput");
    var authorInput = document.getElementById("authorInput");
    var summaryInput = document.getElementById("summaryInput");
    var metaDetails = document.getElementById("editorMeta");
    var stateEl = document.getElementById("editorState");
    var previewStatus = document.getElementById("previewStatus");
    var previewPane = document.getElementById("previewPane");
    var previewUpdatedAt = document.getElementById("previewUpdatedAt");
    var charCount = document.getElementById("charCount");
    var errorEl = document.getElementById("editorError");
    var savebarState = document.getElementById("savebarState");
    var draftBanner = document.getElementById("draftBanner");
    var draftBannerText = document.getElementById("draftBannerText");
    var restoreDraftBtn = document.getElementById("restoreDraftBtn");
    var discardDraftBtn = document.getElementById("discardDraftBtn");
    var saveBtn = document.getElementById("savePageBtn");
    var saveTopBtn = document.getElementById("savePageTopBtn");
    var previewToggleBtn = document.getElementById("previewToggleBtn");
    var tabs = document.querySelectorAll("[data-editor-tab]");

    if (metaDetails && window.matchMedia && window.matchMedia("(max-width: 720px)").matches) {
      metaDetails.removeAttribute("open");
    }

    var isNew = form.getAttribute("data-is-new") === "1";
    var slug = form.getAttribute("data-slug") || "";
    var baseRev = form.getAttribute("data-base-rev") || "0";
    var draftKey = "zwiki-draft:" + (isNew ? "new" : slug);
    var draftTimer = null;
    var lastDraftAt = 0;
    var pendingDraft = null;
    var saveRequested = false;
    var previewSeq = 0;
    var previewTimer = null;
    var previewCache = {};
    var previewDirty = true;
    var previewText = null;

    function val(el) { return el ? el.value : ""; }
    function fields() {
      return {
        title: val(titleInput), content: textarea.value, category: val(categorySelect),
        tags: val(tagsInput), author: val(authorInput), summary: val(summaryInput)
      };
    }
    function snapshot() { return JSON.stringify(fields()); }
    var baseline = snapshot();
    function dirtyNow() { return snapshot() !== baseline; }

    function clearDraft() {
      try { localStorage.removeItem(draftKey); } catch (e) {}
    }
    function readDraft() {
      try {
        var raw = localStorage.getItem(draftKey);
        if (!raw) return null;
        var d = JSON.parse(raw);
        if (!d || typeof d.content !== "string") return null;
        return d;
      } catch (e) { return null; }
    }
    function draftDiffers(d) {
      if (!d) return false;
      var f = fields();
      return d.title !== f.title || d.content !== f.content || d.category !== f.category
        || d.tags !== f.tags || d.author !== f.author || d.summary !== f.summary;
    }
    function updateCounts() {
      if (!charCount) return;
      var text = textarea.value || "";
      var chars = text.length;
      var lines = chars ? text.split("\n").length : 0;
      var minutes = chars ? Math.max(1, Math.ceil(chars / 350)) : 0;
      charCount.textContent = minutes
        ? tr("editor.counterFullMin", { chars: chars, lines: lines, minutes: minutes })
        : tr("editor.counterFull", { chars: chars, lines: lines });
    }
    function updateStateText() {
      var dirty = dirtyNow();
      if (stateEl) {
        stateEl.textContent = dirty ? tr("editor.unsaved") : tr("editor.clean");
        stateEl.className = "editor-state " + (dirty ? "is-dirty" : "is-clean");
      }
      if (savebarState) {
        savebarState.textContent = dirty
          ? (lastDraftAt ? tr("editor.draftSavedAt", { time: timeHM(lastDraftAt) }) : tr("editor.draftSaving"))
          : tr("editor.draftHint");
      }
    }
    function scheduleDraft() {
      clearTimeout(draftTimer);
      draftTimer = setTimeout(function () {
        if (!dirtyNow()) return;
        var f = fields();
        f.v = 1;
        f.saved_at = Date.now();
        f.base_rev = baseRev;
        try {
          localStorage.setItem(draftKey, JSON.stringify(f));
          lastDraftAt = f.saved_at;
          updateStateText();
        } catch (e) {}
      }, 700);
    }
    function flushDraft() {
      clearTimeout(draftTimer);
      if (!dirtyNow()) return;
      var f = fields();
      f.v = 1;
      f.saved_at = lastDraftAt || Date.now();
      f.base_rev = baseRev;
      try { localStorage.setItem(draftKey, JSON.stringify(f)); } catch (e) {}
    }
    function setPreviewStatus(text) { if (previewStatus) previewStatus.textContent = text || ""; }
    function schedulePreview() {
      previewDirty = true;
      clearTimeout(previewTimer);
      previewTimer = setTimeout(function () { renderPreview(false); }, 320);
    }
    function renderPreview(force) {
      if (!previewPane) return;
      var text = textarea.value;
      if (force) previewDirty = true;
      if (!text.trim()) {
        setEmpty(previewPane, tr("preview.empty"), true);
        setPreviewStatus(tr("preview.placeholderStatusShort"));
        if (previewUpdatedAt) previewUpdatedAt.textContent = tr("preview.waiting");
        previewText = text;
        previewDirty = false;
        return;
      }
      if (!previewDirty && previewText === text) return;
      if (previewCache[text] !== undefined) {
        previewPane.innerHTML = previewCache[text];
        previewText = text;
        previewDirty = false;
        setPreviewStatus(tr("preview.updatedCache"));
        if (previewUpdatedAt) previewUpdatedAt.textContent = tr("preview.updatedAt", { time: timeHM() });
        return;
      }
      var my = ++previewSeq;
      previewPane.classList.add("is-loading");
      setPreviewStatus(tr("preview.generating"));
      fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: text })
      }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }).then(function (data) {
        if (my !== previewSeq) return;
        if (data && data.ok && typeof data.html === "string") {
          previewCache[text] = data.html;
          previewPane.innerHTML = data.html;
          previewText = text;
          previewDirty = false;
          setPreviewStatus(tr("preview.updated"));
          if (previewUpdatedAt) previewUpdatedAt.textContent = tr("preview.updatedAt", { time: timeHM() });
        } else {
          setPreviewStatus(tr("preview.failed", { msg: (data && data.error && data.error.message) || tr("preview.badResponse") }));
        }
      }).catch(function (err) {
        if (my !== previewSeq) return;
        setPreviewStatus(tr("preview.failedSave", { msg: err.message }));
      }).finally(function () {
        if (my === previewSeq) previewPane.classList.remove("is-loading");
      });
    }
    function onEdited() {
      updateCounts();
      updateStateText();
      if (dirtyNow()) scheduleDraft();
      else { clearDraft(); lastDraftAt = 0; updateStateText(); }
      schedulePreview();
    }

    function selectRange(start, end) {
      textarea.focus();
      if (typeof textarea.setSelectionRange === "function") {
        try { textarea.setSelectionRange(start, end); } catch (e) {}
      }
    }
    function fireInput() {
      var ev;
      try { ev = new Event("input", { bubbles: true }); }
      catch (e) { ev = document.createEvent("Event"); ev.initEvent("input", true, false); }
      textarea.dispatchEvent(ev);
    }
    function commitChange(next, selStart, selEnd) {
      textarea.value = next;
      selectRange(selStart, selEnd);
      fireInput();
    }
    function applyMd(action) {
      var v = textarea.value;
      var start = textarea.selectionStart === undefined ? v.length : textarea.selectionStart;
      var end = textarea.selectionEnd === undefined ? v.length : textarea.selectionEnd;
      var sel = v.slice(start, end);
      function wrap(before, after, placeholder) {
        var inner = sel || placeholder || "";
        commitChange(v.slice(0, start) + before + inner + after + v.slice(end),
          start + before.length, start + before.length + inner.length);
      }
      function prefixLines(prefixFn) {
        var lineStart = v.lastIndexOf("\n", start - 1) + 1;
        var lineEndIdx = v.indexOf("\n", end);
        if (lineEndIdx < 0) lineEndIdx = v.length;
        var lines = v.slice(lineStart, lineEndIdx).split("\n");
        var changed = lines.map(function (line, i) { return prefixFn(line, i); }).join("\n");
        commitChange(v.slice(0, lineStart) + changed + v.slice(lineEndIdx),
          lineStart, lineStart + changed.length);
      }
      switch (action) {
        case "h2":
          prefixLines(function (line) { return "## " + line.replace(/^\s{0,3}#{1,6}\s*/, ""); });
          break;
        case "bold": wrap("**", "**", tr("editor.ph.bold")); break;
        case "italic": wrap("*", "*", tr("editor.ph.italic")); break;
        case "code": wrap("`", "`", tr("editor.ph.code")); break;
        case "quote":
          prefixLines(function (line) { return "> " + line; });
          break;
        case "ul":
          prefixLines(function (line) { return "- " + line; });
          break;
        case "ol":
          prefixLines(function (line, i) { return (i + 1) + ". " + line; });
          break;
        case "codeblock": {
          var pre = (start > 0 && v.slice(start - 1, start) !== "\n") ? "\n" : "";
          wrap(pre + "```\n", "\n```\n", tr("editor.ph.codeblock"));
          break;
        }
        case "link": {
          var label = sel || tr("editor.ph.linkText");
          var url = "https://";
          var urlStart = start + label.length + 3;
          commitChange(v.slice(0, start) + "[" + label + "](" + url + ")" + v.slice(end),
            urlStart, urlStart + url.length);
          break;
        }
        case "wikilink": {
          var target = sel || tr("editor.ph.pageTitle");
          commitChange(v.slice(0, start) + "[[" + target + "]]" + v.slice(end),
            start + 2, start + 2 + target.length);
          break;
        }
        case "image": {
          var alt = sel || tr("editor.ph.imageAlt");
          var imgUrl = "https://";
          var imgStart = start + alt.length + 4;
          commitChange(v.slice(0, start) + "![" + alt + "](" + imgUrl + ")" + v.slice(end),
            imgStart, imgStart + imgUrl.length);
          break;
        }
        case "table": {
          var c1 = tr("editor.ph.col1");
          var c2 = tr("editor.ph.col2");
          var cv = tr("editor.ph.cell");
          var table = "\n| " + c1 + " | " + c2 + " |\n| --- | --- |\n| " + cv + " | " + cv + " |\n";
          commitChange(v.slice(0, start) + table + v.slice(end), start + table.length, start + table.length);
          break;
        }
        case "hr": {
          var hr = "\n---\n";
          commitChange(v.slice(0, start) + hr + v.slice(end), start + hr.length, start + hr.length);
          break;
        }
        default: break;
      }
    }

    function showView(view) {
      form.setAttribute("data-view", view);
      Array.prototype.forEach.call(tabs, function (tab) {
        var active = tab.getAttribute("data-editor-tab") === view;
        tab.setAttribute("aria-selected", active ? "true" : "false");
      });
      if (previewToggleBtn) previewToggleBtn.textContent = view === "preview" ? tr("editor.viewEdit") : tr("editor.viewPreview");
      if (view === "preview" && (previewDirty || previewText !== textarea.value)) renderPreview(false);
    }

    function showError(msg) {
      if (!errorEl) return;
      errorEl.textContent = msg;
      errorEl.hidden = false;
      try { errorEl.scrollIntoView({ block: "nearest" }); } catch (e) {}
    }
    function hideError() {
      if (errorEl) { errorEl.hidden = true; errorEl.textContent = ""; }
    }
    function setSaving(saving) {
      [saveBtn, saveTopBtn].forEach(function (btn) {
        if (!btn) return;
        if (!btn.getAttribute("data-label")) btn.setAttribute("data-label", btn.textContent);
        btn.disabled = saving;
        btn.classList.toggle("is-loading", saving);
        if (saving) btn.setAttribute("aria-busy", "true"); else btn.removeAttribute("aria-busy");
        btn.textContent = saving ? tr("editor.saving") : btn.getAttribute("data-label");
      });
    }
    function submitForm() {
      if (typeof form.requestSubmit === "function") form.requestSubmit();
      else form.submit();
    }

    Array.prototype.forEach.call(document.querySelectorAll("[data-md]"), function (btn) {
      btn.addEventListener("click", function () { applyMd(btn.getAttribute("data-md")); });
    });
    Array.prototype.forEach.call(tabs, function (tab) {
      tab.addEventListener("click", function () { showView(tab.getAttribute("data-editor-tab")); });
    });
    if (previewToggleBtn) {
      previewToggleBtn.addEventListener("click", function () {
        showView(form.getAttribute("data-view") === "preview" ? "edit" : "preview");
      });
    }

    [textarea, titleInput, categorySelect, tagsInput, authorInput, summaryInput].forEach(function (el) {
      if (!el) return;
      el.addEventListener("input", onEdited);
      el.addEventListener("change", onEdited);
    });

    form.addEventListener("submit", function (ev) {
      var t = val(titleInput).trim();
      if (!t) {
        ev.preventDefault();
        showError(tr("editor.errTitle"));
        if (titleInput) titleInput.focus();
        return;
      }
      if (!textarea.value.trim()) {
        ev.preventDefault();
        showError(tr("editor.errContent"));
        textarea.focus();
        return;
      }
      hideError();
      saveRequested = true;
      flushDraft();
      setSaving(true);
    });

    document.addEventListener("keydown", function (ev) {
      var mod = ev.ctrlKey || ev.metaKey;
      if (!mod) return;
      var key = ev.key || "";
      if (key === "s" || key === "S" || key === "Enter") {
        ev.preventDefault();
        submitForm();
      } else if (document.activeElement === textarea) {
        if (key === "b" || key === "B") { ev.preventDefault(); applyMd("bold"); }
        else if (key === "i" || key === "I") { ev.preventDefault(); applyMd("italic"); }
        else if (key === "k" || key === "K") { ev.preventDefault(); applyMd("link"); }
      }
    });

    window.addEventListener("beforeunload", function (ev) {
      if (!saveRequested && dirtyNow()) {
        ev.preventDefault();
        ev.returnValue = "";
        return "";
      }
    });
    window.addEventListener("pagehide", function () {
      if (!saveRequested && dirtyNow()) flushDraft();
    });

    if (restoreDraftBtn) {
      restoreDraftBtn.addEventListener("click", function () {
        if (!pendingDraft) return;
        if (titleInput) titleInput.value = pendingDraft.title || "";
        textarea.value = pendingDraft.content || "";
        if (categorySelect && pendingDraft.category) categorySelect.value = pendingDraft.category;
        if (tagsInput) tagsInput.value = pendingDraft.tags || "";
        if (authorInput) authorInput.value = pendingDraft.author || "";
        if (summaryInput) summaryInput.value = pendingDraft.summary || "";
        pendingDraft = null;
        if (draftBanner) draftBanner.hidden = true;
        lastDraftAt = Date.now();
        onEdited();
        textarea.focus();
      });
    }
    if (discardDraftBtn) {
      discardDraftBtn.addEventListener("click", function () {
        pendingDraft = null;
        clearDraft();
        lastDraftAt = 0;
        if (draftBanner) draftBanner.hidden = true;
        updateStateText();
      });
    }

    var loadedDraft = readDraft();
    if (loadedDraft && draftDiffers(loadedDraft)) {
      pendingDraft = loadedDraft;
      if (draftBanner) {
        if (draftBannerText) {
          draftBannerText.textContent = tr("editor.draftNotice", { time: timeHM(loadedDraft.saved_at) });
        }
        draftBanner.hidden = false;
      }
    } else if (loadedDraft) {
      clearDraft();
    }

    showView("edit");
    updateCounts();
    updateStateText();
    renderPreview(false);
  };

  window.initWikiSubmit = function () {
    initPreview({ textarea: "submitContent", pane: "submitPreview", status: "submitPreviewStatus", counter: "submitCharCount" });
    var form = document.getElementById("submitForm");
    var btn = document.getElementById("submitBtn");
    if (form && btn) {
      form.addEventListener("submit", function () {
        if (!btn.getAttribute("data-label")) btn.setAttribute("data-label", btn.textContent);
        btn.classList.add("is-loading");
        btn.setAttribute("aria-busy", "true");
        btn.textContent = tr("submit.submitting");
      });
    }
  };

})();

/* Z·Flux unified dialogs: About / Dependencies / Update / Settings (ui-kit v1.1) */
(function () {
  "use strict";
  var S = window.ZWIKI_SUITE || {};
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function tr(k) { return window.ZWIKI_TR ? window.ZWIKI_TR(k) : k; }

  var modal = document.getElementById("suiteModal");
  var titleEl = document.getElementById("suiteModalTitle");
  var bodyEl = document.getElementById("suiteModalBody");
  if (!modal || !titleEl || !bodyEl) return;

  function row(label, value, mono) {
    return '<div class="info-row"><span class="info-label">' + esc(label) +
      '</span><span class="info-value' + (mono ? " mono" : "") + '">' + value + "</span></div>";
  }
  function link(url) {
    return '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(url) + "</a>";
  }

  function setTheme(theme) {
    var root = document.documentElement;
    root.setAttribute("data-theme", theme);
    try { localStorage.setItem("zwiki-theme", theme); } catch (e) {}
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#111827" : "#1F2937");
    var btn = document.getElementById("themeToggle");
    if (btn) btn.setAttribute("aria-label", theme === "dark" ? tr("theme.toDark") : tr("theme.toLight"));
  }

  var DIALOGS = {
    about: function () {
      titleEl.textContent = tr("关于");
      var html = row(tr("项目"), esc(S.title) + " <span class='dep-meta'>" + esc(S.id) + "</span>");
      html += row(tr("版本"), "v" + esc(S.version), true);
      html += row(tr("许可证"), esc(S.license));
      html += row(tr("端点"), esc(S.endpoint), true);
      html += row(tr("端口"), esc(S.port), true);
      html += row(tr("本机 MCP 工具"), esc(S.mcpCount));
      html += row("GitHub", link(S.github));
      html += row("Gitee", link(S.gitee));
      bodyEl.innerHTML = html;
    },
    deps: function () {
      titleEl.textContent = tr("依赖");
      var html = '<ul class="dep-list">' +
        '<li><span class="dep-name">Python</span><span class="dep-meta">3.14 runtime · required</span></li>' +
        '<li><span class="dep-name">Flask</span><span class="dep-meta">Web 框架 · required</span></li>' +
        '<li><span class="dep-name">Python 标准库</span><span class="dep-meta">stdlib · required</span></li>' +
        '<li><span class="dep-name">Z-AgentHub</span><span class="dep-meta">可选 · RAG 同步 / 检索增强，缺失时不影响浏览与编辑</span></li>' +
        "</ul>" +
        '<p class="note">' + esc(tr("依赖项来自本机环境与上游服务，状态以依赖页实时探测为准。")) + "</p>";
      bodyEl.innerHTML = html;
    },
    update: function () {
      titleEl.textContent = tr("更新");
      var html = row(tr("版本"), "v" + esc(S.version), true);
      html += row(tr("项目主页"), link(S.github));
      html += '<p class="note">' + esc(tr("更新说明")) + "</p>";
      bodyEl.innerHTML = html;
    },
    settings: function () {
      titleEl.textContent = tr("设置");
      var cur = document.documentElement.getAttribute("data-theme") || "light";
      var html = '<div class="info-row"><span class="info-label">' + esc(tr("主题外观")) + "</span></div>";
      html += '<div class="theme-row">' +
        '<button type="button" class="theme-choice' + (cur === "light" ? " active" : "") + '" data-theme-pick="light">' + esc(tr("浅色")) + "</button>" +
        '<button type="button" class="theme-choice' + (cur === "dark" ? " active" : "") + '" data-theme-pick="dark">' + esc(tr("深色")) + "</button>" +
        "</div>" +
        '<p class="note">' + esc(tr("界面设置")) + "：" + esc(tr("主题外观")) + " · " + esc(tr("浅色")) + " / " + esc(tr("深色")) + "。</p>";
      bodyEl.innerHTML = html;
      var picks = bodyEl.querySelectorAll("[data-theme-pick]");
      Array.prototype.forEach.call(picks, function (b) {
        b.addEventListener("click", function () {
          setTheme(b.getAttribute("data-theme-pick"));
          Array.prototype.forEach.call(picks, function (x) { x.classList.toggle("active", x === b); });
        });
      });
    }
  };

  function open(key) {
    var fn = DIALOGS[key];
    if (!fn) return;
    fn();
    modal.hidden = false;
    document.body.style.overflow = "hidden";
  }
  function close() {
    modal.hidden = true;
    document.body.style.overflow = "";
  }

  document.addEventListener("click", function (ev) {
    var opener = ev.target.closest ? ev.target.closest("[data-dialog]") : null;
    if (opener) { open(opener.getAttribute("data-dialog")); return; }
    var closer = ev.target.closest ? ev.target.closest("[data-modal-close]") : null;
    if (closer) close();
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && !modal.hidden) close();
  });
})();