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
        case "media": {
          openMediaPicker();
          break;
        }
        default: break;
      }
    }

    // ---- media library picker (v0.10)
    var mediaPickerEl = document.getElementById("mediaPicker");
    var mediaPickerGrid = document.getElementById("mediaPickerGrid");
    var mediaPickerSearch = document.getElementById("mediaPickerSearch");
    var mediaPickerKind = document.getElementById("mediaPickerKind");
    var mediaPickerCloseBtn = document.getElementById("mediaPickerClose");
    var mediaPickerSeq = 0;
    var mediaPickerTimer = null;

    function mediaKindLabel(kind) {
      var map = { image: "图片", video: "视频", audio: "音频", document: "文档", archive: "压缩包", other: "其他" };
      return tr(map[kind] || kind);
    }
    function insertMediaBlock(item) {
      var md = item.embed_markdown || ("[" + (item.title || "file") + "](" + (item.url || "") + ")");
      var v = textarea.value;
      var start = textarea.selectionStart === undefined ? v.length : textarea.selectionStart;
      var end = textarea.selectionEnd === undefined ? v.length : textarea.selectionEnd;
      var before = v.slice(0, start);
      var after = v.slice(end);
      var pre = "";
      if (before && before.slice(-1) !== "\n") pre = "\n\n";
      else if (before && before.slice(-2) !== "\n\n") pre = "\n";
      var post = "\n\n";
      var inserted = pre + md + post;
      var caret = start + pre.length + md.length + 1;
      commitChange(before + inserted + after, caret, caret);
      closeMediaPicker();
    }
    function renderMediaPicker(data) {
      if (!mediaPickerGrid) return;
      mediaPickerGrid.innerHTML = "";
      var items = (data && data.items) || [];
      if (!items.length) {
        var empty = document.createElement("div");
        empty.className = "media-picker-empty";
        empty.textContent = tr("media.none");
        mediaPickerGrid.appendChild(empty);
        return;
      }
      items.forEach(function (item) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "media-picker-item";
        btn.title = item.title + " · " + item.filename + " · " + item.size_human;
        var thumb = document.createElement("span");
        thumb.className = "media-picker-thumb";
        if (item.kind === "image") {
          var img = document.createElement("img");
          img.src = item.url;
          img.alt = item.title || "";
          img.loading = "lazy";
          thumb.appendChild(img);
        } else if (item.kind === "video") {
          var v = document.createElement("video");
          v.src = item.url + "#t=0.1";
          v.muted = true;
          v.playsInline = true;
          v.preload = "metadata";
          thumb.appendChild(v);
          var pb = document.createElement("span");
          pb.className = "play-badge";
          pb.textContent = "▶";
          thumb.appendChild(pb);
        } else {
          var ic = document.createElement("span");
          ic.className = "file-kind-icon";
          ic.textContent = item.kind === "audio" ? "♪" : (item.kind === "document" ? "▤" : (item.kind === "archive" ? "▣" : "◆"));
          thumb.appendChild(ic);
        }
        var body = document.createElement("span");
        body.className = "media-picker-body";
        var title = document.createElement("b");
        title.textContent = item.title || item.filename;
        var meta = document.createElement("small");
        meta.textContent = mediaKindLabel(item.kind) + " · " + item.size_human + " · " + item.filename;
        body.appendChild(title);
        body.appendChild(meta);
        btn.appendChild(thumb);
        btn.appendChild(body);
        btn.addEventListener("click", function () { insertMediaBlock(item); });
        mediaPickerGrid.appendChild(btn);
      });
    }
    function loadMediaPicker() {
      if (!mediaPickerGrid) return;
      var seq = ++mediaPickerSeq;
      mediaPickerGrid.innerHTML = '<div class="media-picker-empty">' + tr("media.loading") + "</div>";
      var q = mediaPickerSearch ? mediaPickerSearch.value.trim() : "";
      var kind = mediaPickerKind ? mediaPickerKind.value : "";
      fetch("/api/library?limit=60&kind=" + encodeURIComponent(kind) + "&q=" + encodeURIComponent(q))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (seq !== mediaPickerSeq) return;
          if (data && data.ok && data.data) renderMediaPicker(data.data);
          else renderMediaPicker({ items: [] });
        })
        .catch(function () {
          if (seq !== mediaPickerSeq) return;
          mediaPickerGrid.innerHTML = '<div class="media-picker-empty">' + tr("media.fail") + "</div>";
        });
    }
    function openMediaPicker() {
      if (!mediaPickerEl) return;
      mediaPickerEl.hidden = false;
      document.body.classList.add("media-picker-open");
      loadMediaPicker();
      if (mediaPickerSearch) { try { mediaPickerSearch.focus(); } catch (e) {} }
    }
    function closeMediaPicker() {
      if (!mediaPickerEl) return;
      mediaPickerEl.hidden = true;
      document.body.classList.remove("media-picker-open");
      try { textarea.focus(); } catch (e) {}
    }
    if (mediaPickerCloseBtn) mediaPickerCloseBtn.addEventListener("click", closeMediaPicker);
    if (mediaPickerEl) mediaPickerEl.addEventListener("click", function (ev) { if (ev.target === mediaPickerEl) closeMediaPicker(); });
    if (mediaPickerSearch) mediaPickerSearch.addEventListener("input", function () {
      if (mediaPickerTimer) clearTimeout(mediaPickerTimer);
      mediaPickerTimer = setTimeout(loadMediaPicker, 180);
    });
    if (mediaPickerKind) mediaPickerKind.addEventListener("change", loadMediaPicker);
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && mediaPickerEl && !mediaPickerEl.hidden) { ev.preventDefault(); closeMediaPicker(); }
    });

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

  window.initWikiConsole = function () {
    var dataNode = document.getElementById("consoleData");
    if (!dataNode) return;
    var data = {};
    try { data = JSON.parse(dataNode.textContent || "{}"); } catch (e) { data = {}; }
    var localTools = Array.isArray(data.local_tools) ? data.local_tools : [];
    var hubTools = Array.isArray(data.hub_tools) ? data.hub_tools : [];
    var DEFAULT_ARGS = {
      wiki_search: { q: IS_EN ? "onboarding" : "演示", limit: 5 },
      wiki_list_pages: { limit: 20 },
      wiki_get_page: { slug: IS_EN ? "Home" : "首页" },
      wiki_submissions: { status: "pending", limit: 20 },
      wiki_recent: { limit: 20 }
    };
    var state = {
      source: hubTools.length ? "hub" : "local",
      tools: [],
      selected: "",
      filter: "",
      lastText: ""
    };
    var sourceHubBtn = document.getElementById("toolSourceHub");
    var sourceLocalBtn = document.getElementById("toolSourceLocal");
    var sourceBadge = document.getElementById("toolSourceBadge");
    var filterInput = document.getElementById("toolFilter");
    var listEl = document.getElementById("toolList");
    var countEl = document.getElementById("toolCount");
    var nameEl = document.getElementById("toolName");
    var descEl = document.getElementById("toolDesc");
    var schemaEl = document.getElementById("toolSchema");
    var argsEl = document.getElementById("toolArgs");
    var callBtn = document.getElementById("callToolBtn");
    var resetBtn = document.getElementById("resetArgsBtn");
    var hintEl = document.getElementById("callHint");
    var resultMeta = document.getElementById("resultMeta");
    var resultBody = document.getElementById("resultBody");
    var copyBtn = document.getElementById("copyResultBtn");

    function setHint(text) { if (hintEl) hintEl.textContent = text || ""; }
    function setResultMeta(text) { if (resultMeta) resultMeta.textContent = text || ""; }
    function setResult(text, isError) {
      if (!resultBody) return;
      resultBody.className = "result-body" + (isError ? " is-error" : "");
      resultBody.textContent = text;
      state.lastText = text || "";
      if (copyBtn) copyBtn.disabled = !state.lastText;
    }
    function sourceLabel() {
      return state.source === "hub" ? tr("console.sourceHub") : tr("console.sourceLocal");
    }
    function sourceTools() {
      var tools = state.source === "hub" ? hubTools : localTools;
      if (state.source !== "hub") return tools;
      // Put zWiki tools first so mcp__zwiki__wiki_* is immediately visible in the Hub list.
      return tools.slice().sort(function (a, b) {
        var aw = /zwiki/i.test(String(a.name || "")) ? 0 : 1;
        var bw = /zwiki/i.test(String(b.name || "")) ? 0 : 1;
        if (aw !== bw) return aw - bw;
        return String(a.name || "").localeCompare(String(b.name || ""));
      });
    }
    function selectedTool() {
      var tools = sourceTools();
      for (var i = 0; i < tools.length; i++) {
        if (tools[i].name === state.selected) return tools[i];
      }
      return null;
    }
    function baseToolName(name) {
      var key = String(name || "");
      var m = key.match(/(wiki_[a-z_]+)$/);
      return m ? m[1] : key;
    }
    function defaultArgsFor(name) {
      return jsonPretty(DEFAULT_ARGS[baseToolName(name)] || {});
    }
    function renderDetail() {
      var tool = selectedTool();
      if (sourceBadge) sourceBadge.textContent = sourceLabel();
      if (!tool) {
        nameEl.textContent = state.source === "hub" && !hubTools.length ? tr("console.hubEmptyTitle") : tr("console.selectTool");
        descEl.textContent = state.source === "hub" && !hubTools.length
          ? tr("console.hubEmptyDesc")
          : tr("console.selectDesc");
        schemaEl.innerHTML = "";
        argsEl.value = "{}";
        return;
      }
      nameEl.textContent = tool.name || "";
      descEl.textContent = tool.description || tool.title || tr("console.noDesc");
      schemaEl.innerHTML = "";
      var schema = tool.inputSchema || tool.input_schema || {};
      var props = schema.properties || {};
      var required = Array.isArray(schema.required) ? schema.required : [];
      var names = Object.keys(props);
      if (!names.length) {
        var li0 = document.createElement("li");
        li0.textContent = tr("console.noParams");
        schemaEl.appendChild(li0);
      }
      names.forEach(function (prop) {
        var info = props[prop] || {};
        var li = document.createElement("li");
        if (required.indexOf(prop) >= 0) {
          var req = document.createElement("strong");
          req.textContent = tr("console.required");
          li.appendChild(req);
        }
        var code = document.createElement("code");
        code.textContent = prop;
        li.appendChild(code);
        var type = info.type || (info.oneOf ? "string|array" : "");
        var meta = info.description || "";
        li.appendChild(document.createTextNode(" · " + type + (meta ? " — " + meta : "")));
        schemaEl.appendChild(li);
      });
      argsEl.value = defaultArgsFor(tool.name);
    }
    function renderList() {
      var tools = sourceTools();
      var q = state.filter.trim().toLowerCase();
      var filtered = tools.filter(function (t) {
        if (!q) return true;
        return (String(t.name || "") + " " + String(t.description || "")).toLowerCase().indexOf(q) >= 0;
      });
      listEl.innerHTML = "";
      if (!tools.length) {
        var empty = document.createElement("div");
        empty.className = "empty compact";
        var strong = document.createElement("strong");
        strong.textContent = state.source === "hub" ? tr("console.hubEmptyStrong") : tr("console.noTools");
        empty.appendChild(strong);
        var msg = document.createElement("div");
        msg.textContent = state.source === "hub" ? tr("console.hubEmptyMsg") : tr("console.noToolsMsg");
        empty.appendChild(msg);
        if (state.source === "hub") {
          var switchBtn = document.createElement("button");
          switchBtn.type = "button";
          switchBtn.className = "btn btn-sm";
          switchBtn.style.marginTop = "8px";
          switchBtn.textContent = tr("console.switchLocal");
          switchBtn.addEventListener("click", function () {
            state.source = "local";
            state.selected = "";
            syncSourceUi();
          });
          empty.appendChild(switchBtn);
        }
        listEl.appendChild(empty);
      } else if (!filtered.length) {
        var none = document.createElement("div");
        none.className = "empty compact";
        none.textContent = tr("console.noMatch", { q: state.filter });
        listEl.appendChild(none);
      } else {
        filtered.forEach(function (tool) {
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "tool-item";
          btn.setAttribute("aria-pressed", tool.name === state.selected ? "true" : "false");
          var nm = document.createElement("span");
          nm.className = "tool-item-name";
          nm.textContent = tool.name || "";
          var ds = document.createElement("span");
          ds.className = "tool-item-desc";
          ds.textContent = tool.description || "";
          btn.appendChild(nm);
          btn.appendChild(ds);
          btn.addEventListener("click", function () {
            state.selected = tool.name || "";
            renderList();
            renderDetail();
            setHint("");
          });
          listEl.appendChild(btn);
        });
      }
      if (countEl) {
        countEl.textContent = q
          ? tr("console.countFiltered", { source: sourceLabel(), n: tools.length, m: filtered.length })
          : tr("console.count", { source: sourceLabel(), n: tools.length });
        if (state.source === "hub") countEl.textContent += tr("console.countHubSuffix");
      }
      var pressed = listEl.querySelector('.tool-item[aria-pressed="true"]');
      if (pressed && pressed.getBoundingClientRect && listEl.getBoundingClientRect) {
        // Scroll only the tool list, never the page itself (keeps mobile layout anchored at the top).
        var pr = pressed.getBoundingClientRect();
        var lr = listEl.getBoundingClientRect();
        if (pr.top < lr.top) listEl.scrollTop -= (lr.top - pr.top) + 8;
        else if (pr.bottom > lr.bottom) listEl.scrollTop += (pr.bottom - lr.bottom) + 8;
      }
    }
    function syncSourceUi() {
      if (sourceHubBtn) sourceHubBtn.setAttribute("aria-pressed", state.source === "hub" ? "true" : "false");
      if (sourceLocalBtn) sourceLocalBtn.setAttribute("aria-pressed", state.source === "local" ? "true" : "false");
      if (sourceBadge) sourceBadge.textContent = sourceLabel();
      var tools = sourceTools();
      if (!tools.some(function (t) { return t.name === state.selected; })) {
        var preferred = state.source === "hub" ? "mcp__zwiki__wiki_search" : "wiki_search";
        var pick = null;
        for (var i = 0; i < tools.length; i++) {
          if (tools[i].name === preferred) { pick = tools[i]; break; }
        }
        if (!pick && state.source === "hub") {
          for (var j = 0; j < tools.length; j++) {
            if (/zwiki__wiki_/.test(String(tools[j].name || ""))) { pick = tools[j]; break; }
          }
        }
        if (!pick) pick = tools.length ? tools[0] : null;
        state.selected = pick ? (pick.name || "") : "";
      }
      renderList();
      renderDetail();
      setHint("");
    }
    function callTool() {
      var tool = selectedTool();
      if (!tool) {
        setHint(tr("console.pickFirst"));
        return;
      }
      var argsText = argsEl.value.trim() || "{}";
      var args;
      try {
        args = JSON.parse(argsText);
      } catch (e) {
        setResult(tr("console.argsNotJson", { msg: e.message }), true);
        setResultMeta(tr("console.notCalled"));
        setHint(tr("console.argsParseFail"));
        return;
      }
      if (!args || typeof args !== "object" || Array.isArray(args)) {
        var example = IS_EN ? '{"q":"onboarding"}' : '{"q":"演示"}';
        setResult(tr("console.argsMustObject", { example: example }), true);
        setResultMeta(tr("console.notCalled"));
        setHint(tr("console.argsFormatBad"));
        return;
      }
      var isHub = state.source === "hub";
      var url = isHub ? "/api/agenthub/call" : "/api/mcp/local-call";
      var payload = { name: tool.name, arguments: args };
      if (isHub) payload.timeout_s = 30;
      callBtn.disabled = true;
      callBtn.classList.add("is-loading");
      callBtn.setAttribute("aria-busy", "true");
      callBtn.textContent = tr("console.calling");
      setHint(tr("console.callingHint", { source: sourceLabel(), name: tool.name }));
      setResultMeta(tr("console.calling"));
      var started = Date.now();
      fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(function (r) {
        return r.json().catch(function () { return null; }).then(function (body) {
          if (!r.ok || !body || body.ok === false) {
            var msg = (body && body.error && body.error.message) || ("HTTP " + r.status);
            throw new Error(msg);
          }
          return body;
        });
      }).then(function (body) {
        var d = body.data || {};
        var res = d.result || {};
        var ok = res.ok !== false && !res.is_error;
        var text = "";
        if (res.parsed !== null && res.parsed !== undefined) {
          text = jsonPretty(res.parsed);
        } else if (res.text) {
          text = res.text;
        } else {
          text = jsonPretty(res.raw || res);
        }
        setResult(text, !ok);
        var elapsed = d.elapsed_ms !== undefined ? d.elapsed_ms : (Date.now() - started);
        var statusText = ok ? tr("console.success") : tr("console.toolError");
        setResultMeta(tool.name + " · " + sourceLabel() + " · " + elapsed + " ms · " + statusText);
        setHint(ok ? tr("console.callDone") : tr("console.callDoneError"));
        if (!ok) {
          // Surface a compact error in the hint for quick scanning.
          var err = res.error;
          if (err && err.message) setHint(tr("console.errorPrefix", { msg: err.message }));
        }
      }).catch(function (err) {
        setResult(tr("console.callFailed", { msg: err.message }), true);
        setResultMeta(tool.name + " · " + (Date.now() - started) + " ms · " + tr("console.failed"));
        setHint(tr("console.callFailed", { msg: err.message }));
      }).finally(function () {
        callBtn.disabled = false;
        callBtn.classList.remove("is-loading");
        callBtn.removeAttribute("aria-busy");
        callBtn.textContent = tr("console.callTool");
      });
    }

    if (sourceHubBtn) {
      sourceHubBtn.addEventListener("click", function () {
        state.source = "hub";
        state.selected = "";
        syncSourceUi();
      });
    }
    if (sourceLocalBtn) {
      sourceLocalBtn.addEventListener("click", function () {
        state.source = "local";
        state.selected = "";
        syncSourceUi();
      });
    }
    if (filterInput) {
      filterInput.addEventListener("input", function () {
        state.filter = filterInput.value || "";
        renderList();
      });
    }
    if (callBtn) callBtn.addEventListener("click", callTool);
    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        var tool = selectedTool();
        if (tool) argsEl.value = defaultArgsFor(tool.name);
        setHint(tr("console.resetDone"));
      });
    }
    if (copyBtn) {
      copyBtn.addEventListener("click", function () {
        if (!state.lastText) return;
        var done = function () {
          copyBtn.textContent = tr("console.copied");
          setTimeout(function () { copyBtn.textContent = tr("console.copyResult"); }, 1400);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(state.lastText).then(done).catch(function () {});
        } else {
          try {
            var ta = document.createElement("textarea");
            ta.value = state.lastText;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            document.body.removeChild(ta);
            done();
          } catch (e) {}
        }
      });
    }
    syncSourceUi();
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