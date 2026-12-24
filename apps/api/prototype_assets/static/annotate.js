/**
 * 原型标注脚本。
 *
 * 运行在每个原型页面的 iframe 里（同源）。默认完全休眠，只有父窗口发来
 * `{source:"proto-annotate-host", type:"enable"}` 才进入标注模式——所以把它
 * 常驻在页面里没有副作用，离线打包也能用。
 *
 * 交互：进入标注模式后鼠标悬停高亮元素，点击选中并弹出一个输入框填备注，
 * 确认后通过 postMessage 把 `{pageId, selector, rect, note}` 交给父窗口。
 * 父窗口负责落盘到项目的 annotations.json。
 */
(function () {
  "use strict";

  if (window.__PROTO_ANNOTATE_READY__) return;
  window.__PROTO_ANNOTATE_READY__ = true;

  var HOST_SOURCE = "proto-annotate-host";
  var SELF_SOURCE = "proto-annotate";
  // 预览可能是「控制台 → 预览器 → 外壳 → 页面」多层嵌套，父窗口只是中间层。
  // 上报必须直达顶层（控制台），否则消息停在某一层外壳里。
  var host = window.top && window.top !== window ? window.top : null;
  if (!host) return;

  // 页面被直接以 ?annotate=1 打开时立即进入标注模式；这样控制台只要改 iframe src
  // 就能开启标注，不依赖消息逐层转发。
  var urlWantsAnnotate = /[?&]annotate=1\b/.test(window.location.search);

  var enabled = false;
  var hovered = null;
  var selected = null;
  var box = null;
  var tip = null;
  var editor = null;

  /**
   * 内联备注编辑器。
   *
   * 不用 window.prompt：内嵌 iframe 里原生对话框常被宿主拦截或自动关闭，
   * 标注会静默丢失。这里用页面内的输入框，行为可预期。
   */
  function openEditor(el, rect) {
    closeEditor();
    editor = document.createElement("div");
    editor.setAttribute("data-proto-annotate", "editor");
    editor.style.position = "fixed";
    editor.style.zIndex = "2147483647";
    editor.style.width = "260px";
    editor.style.background = "#fff";
    editor.style.border = "1px solid #1B5FAA";
    editor.style.borderRadius = "6px";
    editor.style.boxShadow = "0 6px 20px rgba(16,24,40,.18)";
    editor.style.padding = "8px";
    editor.style.font = "12px/1.4 ui-sans-serif, system-ui, sans-serif";
    editor.style.color = "#1F2329";

    var title = document.createElement("div");
    title.textContent = selectorOf(el);
    title.style.font = "11px/1.3 ui-monospace, Menlo, monospace";
    title.style.color = "#5A6472";
    title.style.marginBottom = "6px";
    title.style.overflow = "hidden";
    title.style.textOverflow = "ellipsis";
    title.style.whiteSpace = "nowrap";
    editor.appendChild(title);

    var input = document.createElement("textarea");
    input.rows = 2;
    input.placeholder = "这处要怎么改？";
    input.style.width = "100%";
    input.style.boxSizing = "border-box";
    input.style.border = "1px solid #D9DEE7";
    input.style.borderRadius = "4px";
    input.style.padding = "4px 6px";
    input.style.font = "12px/1.4 ui-sans-serif, system-ui, sans-serif";
    input.style.resize = "vertical";
    editor.appendChild(input);

    var row = document.createElement("div");
    row.style.display = "flex";
    row.style.gap = "6px";
    row.style.marginTop = "6px";
    row.style.justifyContent = "flex-end";

    var cancel = document.createElement("button");
    cancel.type = "button";
    cancel.textContent = "取消";
    cancel.style.cssText =
      "padding:3px 10px;border:1px solid #D9DEE7;background:#fff;border-radius:4px;cursor:pointer;font-size:12px";

    var save = document.createElement("button");
    save.type = "button";
    save.textContent = "保存标注";
    save.style.cssText =
      "padding:3px 10px;border:1px solid #1B5FAA;background:#1B5FAA;color:#fff;border-radius:4px;cursor:pointer;font-size:12px";

    row.appendChild(cancel);
    row.appendChild(save);
    editor.appendChild(row);

    // 尽量贴在元素下方，越界则上移
    var top = rect.bottom + 8;
    if (top + 130 > window.innerHeight) top = Math.max(8, rect.top - 130);
    editor.style.left = Math.min(Math.max(8, rect.left), window.innerWidth - 268) + "px";
    editor.style.top = top + "px";

    document.documentElement.appendChild(editor);
    input.focus();

    cancel.addEventListener("click", closeEditor);
    var doSave = function () {
      emitAnnotation(el, rect, input.value.trim());
      closeEditor();
    };
    save.addEventListener("click", function (event) {
      event.preventDefault();
      event.stopPropagation();
      doSave();
    });
    // Ctrl/Cmd + Enter 快捷保存
    input.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        doSave();
      }
    });
    editor.addEventListener("click", function (event) {
      event.stopPropagation();
    });
  }

  function closeEditor() {
    if (editor && editor.parentNode) editor.parentNode.removeChild(editor);
    editor = null;
  }

  function emitAnnotation(el, rect, note) {
    host.postMessage(
      {
        source: SELF_SOURCE,
        type: "added",
        pageId: pageId(),
        selector: selectorOf(el),
        rect: {
          x: Math.round(rect.left),
          y: Math.round(rect.top),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
        },
        note: note,
      },
      "*"
    );
  }

  /**
   * 生成选择器。
   *
   * 优先用 `[data-region="..."]` 作锚点：它是渲染器输出的稳定标识，
   * 区域级重绘靠它把选择器映射回规格字段。没有锚点时才退回
   * tag + class + nth-of-type 的位置选择器。
   */
  function selectorOf(el) {
    if (!el || el.nodeType !== 1) return "";
    if (el === document.body || el === document.documentElement) return "body";
    if (el.id) return "#" + el.id;

    var parts = [];
    var node = el;
    var depth = 0;
    while (node && node.nodeType === 1 && depth < 8) {
      var region = node.getAttribute && node.getAttribute("data-region");
      if (region) {
        parts.unshift('[data-region="' + region + '"]');
        break;
      }
      var part = node.tagName.toLowerCase();
      var cls = (node.className || "")
        .toString()
        .trim()
        .split(/\s+/)
        .filter(function (c) {
          return c && !/^_(?:hover|selected)/.test(c);
        })
        .slice(0, 2);
      if (cls.length) part += "." + cls.join(".");
      var parent = node.parentElement;
      if (parent) {
        var siblings = Array.prototype.filter.call(parent.children, function (s) {
          return s.tagName === node.tagName;
        });
        if (siblings.length > 1) {
          part += ":nth-of-type(" + (siblings.indexOf(node) + 1) + ")";
        }
      }
      parts.unshift(part);
      if (node.id) {
        parts[0] = "#" + node.id;
        break;
      }
      node = node.parentElement;
      depth += 1;
    }
    return parts.join(" > ");
  }

  function ensureOverlay() {
    if (box) return;
    var style = {
      position: "fixed",
      pointerEvents: "none",
      zIndex: "2147483646",
      border: "2px solid #1B5FAA",
      background: "rgba(27,95,170,0.10)",
      borderRadius: "4px",
      transition: "all .06s linear",
      display: "none",
    };
    box = document.createElement("div");
    box.setAttribute("data-proto-annotate", "box");
    Object.keys(style).forEach(function (k) {
      box.style[k] = style[k];
    });

    tip = document.createElement("div");
    tip.setAttribute("data-proto-annotate", "tip");
    tip.style.position = "fixed";
    tip.style.zIndex = "2147483647";
    tip.style.pointerEvents = "none";
    tip.style.background = "#1B5FAA";
    tip.style.color = "#fff";
    tip.style.fontSize = "12px";
    tip.style.lineHeight = "1.4";
    tip.style.padding = "2px 6px";
    tip.style.borderRadius = "4px";
    tip.style.maxWidth = "60vw";
    tip.style.fontFamily = "ui-monospace, SFMono-Regular, Menlo, monospace";
    tip.style.display = "none";

    document.documentElement.appendChild(box);
    document.documentElement.appendChild(tip);
  }

  function paint(el, target) {
    if (!el) {
      target.style.display = "none";
      return;
    }
    // 框体夹紧到当前视口：元素滚出视口的部分不再画框
    var r = el.getBoundingClientRect();
    var left = Math.max(0, r.left);
    var top = Math.max(0, r.top);
    var width = Math.min(r.right, window.innerWidth) - left;
    var height = Math.min(r.bottom, window.innerHeight) - top;
    if (width <= 0 || height <= 0) {
      target.style.display = "none";
      return;
    }
    target.style.left = left + "px";
    target.style.top = top + "px";
    target.style.width = width + "px";
    target.style.height = height + "px";
    target.style.display = "block";
  }

  function isOwn(el) {
    return !!(el && el.closest && el.closest("[data-proto-annotate]"));
  }

  function onMove(event) {
    // 编辑器打开期间冻结追踪：悬浮高亮不再抢走选中的绿框
    if (!enabled || editor) return;
    var el = event.target;
    if (isOwn(el)) return;
    hovered = el;
    paint(el, box);
    tip.textContent = selectorOf(el);
    tip.style.display = "block";
    // 提示气泡同样夹紧在视口内
    tip.style.left = Math.min(event.clientX + 12, window.innerWidth - 180) + "px";
    tip.style.top = Math.min(event.clientY + 12, window.innerHeight - 40) + "px";
  }

  function onClick(event) {
    if (!enabled || editor) return;
    var el = event.target;
    if (isOwn(el)) return;
    event.preventDefault();
    event.stopPropagation();
    selected = el;
    paint(el, box);
    openEditor(el, el.getBoundingClientRect());
  }

  function setEnabled(next) {
    enabled = !!next;
    ensureOverlay();
    document.documentElement.style.cursor = enabled ? "crosshair" : "";
    if (!enabled) {
      // 关闭时彻底清场：编辑器、选中绿框、悬浮提示全部移除，不留残留
      closeEditor();
      selected = null;
      hovered = null;
      box.style.display = "none";
      tip.style.display = "none";
      box.style.borderColor = "#1B5FAA";
    }
    host.postMessage({ source: SELF_SOURCE, type: "state", enabled: enabled, pageId: pageId() }, "*");
  }

  function pageId() {
    return document.body.getAttribute("data-page-id") || "";
  }

  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (data.source !== HOST_SOURCE) return;
    if (data.type === "enable") setEnabled(true);
    else if (data.type === "disable") setEnabled(false);
    else if (data.type === "query") {
      host.postMessage({ source: SELF_SOURCE, type: "state", enabled: enabled, pageId: pageId() }, "*");
    }
  });

  document.addEventListener("mousemove", onMove, true);
  document.addEventListener("click", onClick, true);
  // 页面滚动/窗口变化时框跟着元素重算（fixed 定位不随文档滚动）；捕获阶段兜住容器内滚动
  function repaintTracked() {
    if (!enabled || editor) return;
    var el = selected || hovered;
    if (el) paint(el, box);
  }
  window.addEventListener("scroll", repaintTracked, true);
  window.addEventListener("resize", repaintTracked);
  // 标注模式下按住 Alt 关掉链接跳转，避免误触离开页面
  document.addEventListener(
    "keydown",
    function (event) {
      if (enabled && event.key === "Escape") setEnabled(false);
    },
    true
  );

  host.postMessage({ source: SELF_SOURCE, type: "ready", pageId: pageId() }, "*");

  // URL 已要求标注时直接开，无需等父窗口指令
  if (urlWantsAnnotate) {
    // 等 DOM 就绪，保证 body[data-page-id] 可读
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        setEnabled(true);
      });
    } else {
      setEnabled(true);
    }
  }
})();
