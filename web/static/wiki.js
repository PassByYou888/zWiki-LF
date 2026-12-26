(function () {
  "use strict";
  var KEY = "zwiki-theme";
  var root = document.documentElement;

  function apply(t) {
    root.setAttribute("data-theme", t);
    try { localStorage.setItem(KEY, t); } catch (e) {}
    var btn = document.getElementById("themeToggle");
    if (btn) btn.setAttribute("aria-label", t === "dark" ? "切换到浅色主题" : "切换到深色主题");
  }
  try {
    var saved = localStorage.getItem(KEY);
    if (saved === "dark" || saved === "light") {
      root.setAttribute("data-theme", saved);
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      root.setAttribute("data-theme", "dark");
    }
  } catch (e) {}
  var themeBtn = document.getElementById("themeToggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
  }

  // Confirm destructive forms (demo reset, delete page, revert).
  var confirms = document.querySelectorAll("form[data-confirm]");
  Array.prototype.forEach.call(confirms, function (form) {
    form.addEventListener("submit", function (ev) {
      var msg = form.getAttribute("data-confirm") || "确定继续吗？";
      if (!window.confirm(msg)) ev.preventDefault();
    });
  });

  // Restore author name in editors.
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
        pane.innerHTML = '<div class="empty">预览会显示在这里。</div>';
        setStatus("输入正文后自动预览。");
        return;
      }
      if (cache[text] !== undefined) {
        pane.innerHTML = cache[text];
        setStatus("预览已更新（来自缓存）");
        return;
      }
      var my = ++seq;
      pane.classList.add("is-loading");
      setStatus("预览生成中…");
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
          setStatus("预览已更新");
        } else {
          setStatus("预览失败：" + ((data && data.error && data.error.message) || "返回格式异常"));
        }
      }).catch(function (err) {
        if (my !== seq) return;
        setStatus("预览失败：" + err.message + "（正文仍可保存）");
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
        if (counter) counter.textContent = textarea.value.length + " 字";
      };
      textarea.addEventListener("input", updateCount);
      updateCount();
    }
    render();
  }

  window.initWikiEditor = function () {
    initPreview({ textarea: "editorText", pane: "previewPane", status: "previewStatus", counter: "charCount" });
    var form = document.getElementById("editorForm");
    var btn = document.getElementById("savePageBtn");
    if (form && btn) {
      form.addEventListener("submit", function () {
        btn.classList.add("is-loading");
        btn.setAttribute("aria-busy", "true");
      });
      document.addEventListener("keydown", function (ev) {
        if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
          ev.preventDefault();
          if (typeof form.requestSubmit === "function") form.requestSubmit();
          else form.submit();
        }
      });
    }
  };

  window.initWikiSubmit = function () {
    initPreview({ textarea: "submitContent", pane: "submitPreview", status: "submitPreviewStatus" });
    var form = document.getElementById("submitForm");
    var btn = document.getElementById("submitBtn");
    if (form && btn) {
      form.addEventListener("submit", function () {
        btn.classList.add("is-loading");
        btn.setAttribute("aria-busy", "true");
        btn.textContent = "正在提交…";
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
      wiki_search: { q: "演示", limit: 5 },
      wiki_list_pages: { limit: 20 },
      wiki_get_page: { slug: "首页" },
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
    function defaultArgsFor(name) {
      return jsonPretty(DEFAULT_ARGS[name] || {});
    }
    function renderDetail() {
      var tool = selectedTool();
      if (!tool) {
        nameEl.textContent = state.source === "hub" && !hubTools.length ? "Z-AgentHub 暂无可列出工具" : "请选择工具";
        descEl.textContent = state.source === "hub" && !hubTools.length
          ? "未配置或无法连接 Z-AgentHub。可以切换到「本机 Wiki MCP」直接使用后台工具。"
          : "从左侧列表选择一个 MCP 工具；也可以用上方搜索快速筛选。";
        schemaEl.innerHTML = "";
        argsEl.value = "{}";
        return;
      }
      nameEl.textContent = tool.name || "";
      descEl.textContent = tool.description || tool.title || "（无描述）";
      schemaEl.innerHTML = "";
      var schema = tool.inputSchema || tool.input_schema || {};
      var props = schema.properties || {};
      var required = Array.isArray(schema.required) ? schema.required : [];
      var names = Object.keys(props);
      if (!names.length) {
        var li0 = document.createElement("li");
        li0.textContent = "无需参数，直接点击「调用工具」。";
        schemaEl.appendChild(li0);
      }
      names.forEach(function (prop) {
        var info = props[prop] || {};
        var li = document.createElement("li");
        if (required.indexOf(prop) >= 0) {
          var req = document.createElement("strong");
          req.textContent = "必填 ";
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
        empty.className = "empty";
        var strong = document.createElement("strong");
        strong.textContent = state.source === "hub" ? "Z-AgentHub 未连接或未配置" : "没有可用工具";
        empty.appendChild(strong);
        var msg = document.createElement("div");
        msg.textContent = state.source === "hub"
          ? "在 config/service.json 设置 agenthub.base_url 与 agenthub.token 并重启，或先使用本机 Wiki MCP。"
          : "请检查后台 MCP 配置。";
        empty.appendChild(msg);
        if (state.source === "hub") {
          var switchBtn = document.createElement("button");
          switchBtn.type = "button";
          switchBtn.className = "btn btn-sm";
          switchBtn.textContent = "改用本机 Wiki MCP";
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
        none.className = "empty";
        none.textContent = "没有匹配“" + state.filter + "”的工具。";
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
        var prefix = state.source === "hub" ? "来源：Z-AgentHub" : "来源：本机 Wiki MCP";
        countEl.textContent = prefix + " · " + tools.length + " 个工具" + (q ? "，筛选后 " + filtered.length + " 个" : "") + (state.source === "hub" ? " · Wiki 工具优先" : "");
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
        setHint("请先选择一个工具");
        return;
      }
      var argsText = argsEl.value.trim() || "{}";
      var args;
      try {
        args = JSON.parse(argsText);
      } catch (e) {
        setResult("参数不是合法 JSON：" + e.message, true);
        setResultMeta("未调用");
        setHint("参数解析失败，请检查 JSON 格式。");
        return;
      }
      if (!args || typeof args !== "object" || Array.isArray(args)) {
        setResult("参数必须是 JSON 对象，例如 {\"q\":\"演示\"}", true);
        setResultMeta("未调用");
        setHint("参数格式不正确。");
        return;
      }
      var isHub = state.source === "hub";
      var url = isHub ? "/api/agenthub/call" : "/api/mcp/local-call";
      var payload = { name: tool.name, arguments: args };
      if (isHub) payload.timeout_s = 30;
      callBtn.disabled = true;
      callBtn.classList.add("is-loading");
      callBtn.setAttribute("aria-busy", "true");
      callBtn.textContent = "调用中…";
      setHint("正在通过 " + (isHub ? "Z-AgentHub" : "本机 Wiki MCP") + " 调用 " + tool.name + " …");
      setResultMeta("调用中…");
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
        var statusText = ok ? "成功" : "工具返回错误";
        setResultMeta(tool.name + " · " + (isHub ? "Z-AgentHub" : "本机 Wiki MCP") + " · " + elapsed + " ms · " + statusText);
        setHint(ok ? "调用完成。" : "调用完成，但工具返回了错误，请查看结果。");
        if (!ok) {
          // Surface a compact error in the hint for quick scanning.
          var err = res.error;
          if (err && err.message) setHint("错误：" + err.message);
        }
      }).catch(function (err) {
        setResult("调用失败：" + err.message, true);
        setResultMeta(tool.name + " · " + (Date.now() - started) + " ms · 失败");
        setHint("调用失败：" + err.message);
      }).finally(function () {
        callBtn.disabled = false;
        callBtn.classList.remove("is-loading");
        callBtn.removeAttribute("aria-busy");
        callBtn.textContent = "调用工具";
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
        setHint("已重置为默认参数。");
      });
    }
    if (copyBtn) {
      copyBtn.addEventListener("click", function () {
        if (!state.lastText) return;
        var done = function () {
          copyBtn.textContent = "已复制";
          setTimeout(function () { copyBtn.textContent = "复制结果"; }, 1400);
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