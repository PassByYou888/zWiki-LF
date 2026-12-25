(function () {
  "use strict";
  var KEY = "zwiki-theme";
  var root = document.documentElement;
  function apply(t) {
    root.setAttribute("data-theme", t === "dark" ? "dark" : "light");
    try { localStorage.setItem(KEY, t); } catch (e) {}
  }
  try {
    var saved = localStorage.getItem(KEY);
    if (saved) apply(saved);
    else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) apply("dark");
  } catch (e) {}
  try {
    var qp = new URLSearchParams(window.location.search).get("theme");
    if (qp === "dark" || qp === "light") apply(qp);
  } catch (e) {}
  var tgl = document.getElementById("themeToggle");
  if (tgl) {
    tgl.addEventListener("click", function () {
      apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
  }

  // Editor live preview
  var ta = document.getElementById("editorText");
  var pv = document.getElementById("previewPane");
  if (ta && pv) {
    var timer = null;
    var run = function () {
      fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: ta.value })
      }).then(function (r) { return r.json(); }).then(function (j) {
        if (j && j.ok) pv.innerHTML = j.html;
      }).catch(function () {});
    };
    ta.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(run, 320);
    });
    ta.addEventListener("keydown", function (e) {
      if (e.key === "Tab") {
        e.preventDefault();
        var s = ta.selectionStart, epos = ta.selectionEnd;
        ta.value = ta.value.slice(0, s) + "  " + ta.value.slice(epos);
        ta.selectionStart = ta.selectionEnd = s + 2;
      }
    });
    run();
  }

  // Remember editor name in localStorage
  var author = document.getElementById("authorInput");
  if (author) {
    try {
      var a = localStorage.getItem("zwiki-author");
      if (a && !author.value) author.value = a;
    } catch (e) {}
    var form = author.closest("form");
    if (form) {
      form.addEventListener("submit", function () {
        try { localStorage.setItem("zwiki-author", author.value); } catch (e) {}
      });
    }
  }

  // Confirm destructive actions
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("submit", function (e) {
      if (!window.confirm(el.getAttribute("data-confirm"))) e.preventDefault();
    });
  });
})();