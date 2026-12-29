/**
 * 原型业务页 · 运行期桥接脚本（主题同步 + Lucide 自动渲染 + 移动端无滚动条/防底部漏影 + 安全真跳转）。
 *
 * 业务页运行在无同源沙箱 iframe 里（origin=null），禁止页面自身脚本碰 window.parent/top；
 * 由本受信任桥接脚本统一提供：
 * 1. 接收外层壳发来的 theme-sync（暗黑模式与主色）；
 * 2. 自动执行 lucide.createIcons() 并监听动态 DOM 变更自动渲染新插入的 [data-lucide]；
 * 3. 移动端页面自动隐藏页面内滚动条（仍保持完整触摸/滚轮滚动），并兜底隐藏未展开的 .sheet 向上阴影漏边；
 * 4. 暴露受控白名单跳转：window.protoNav(pageId) 与声明式 [data-nav="M03"] 点击拦截。
 */
(function () {
  "use strict";
  if (window.__PROTO_SHELL_BRIDGE__) return;
  window.__PROTO_SHELL_BRIDGE__ = true;

  var FALLBACK_STYLE_TEXT =
    "html[data-theme='dark']{color-scheme:dark;background:#0f172a;color:#e2e8f0;" +
    "--proto-dk-card:#1e293b}" +
    "html[data-theme='dark'] body{background:transparent;color:inherit}";

  var WIREFRAME_STYLE_TEXT =
    "html[data-wireframe='1']{filter:grayscale(1)!important;color-scheme:light!important;}" +
    "html[data-wireframe='1'] *{background-image:none!important;box-shadow:none!important;text-shadow:none!important;}" +
    "html[data-wireframe='1'] body{background:#f5f5f5!important;color:#262626!important;}" +
    "html[data-wireframe='1'] .card,html[data-wireframe='1'] [class*='card'],html[data-wireframe='1'] [class*='panel']," +
    "html[data-wireframe='1'] [class*='modal'],html[data-wireframe='1'] [class*='sheet'],html[data-wireframe='1'] [class*='drawer']{" +
    "border-color:#e5e5e5!important;}" +
    "html[data-wireframe='1'] button,html[data-wireframe='1'] [role='button']," +
    "html[data-wireframe='1'] input,html[data-wireframe='1'] select,html[data-wireframe='1'] textarea{" +
    "border-color:#d4d4d4!important;}" +
    "html[data-wireframe='1'] img,html[data-wireframe='1'] video,html[data-wireframe='1'] picture{" +
    "opacity:0.72!important;background-color:#e5e5e5!important;}" +
    "html[data-wireframe='1'] [class*='mask'],html[data-wireframe='1'] [class*='backdrop'],html[data-wireframe='1'] [class*='overlay']{" +
    "background-color:rgba(0,0,0,0.28)!important;}" +
    "html[data-wireframe='1'] ::placeholder{color:#a3a3a3!important;}";

  var BASE_SAFEGUARD_CSS =
    /* 防止未展开的底部弹层（transform:translateY(100%)）向上溢出 box-shadow 形成黑灰渐变遮挡 */
    ".sheet:not(.show):not(.open):not(.active)," +
    "[data-sheet]:not(.show):not(.open):not(.active){" +
    "visibility:hidden!important;pointer-events:none!important;box-shadow:none!important;}" +
    /* Lucide SVG 图标默认与行内文字垂直居中对齐 */
    "svg.lucide{display:inline-block;vertical-align:-0.125em;flex-shrink:0;}" +
    /* 移动端页面（M##）及窄视口隐藏页面内滚动条，同时保留完整滚动能力 */
    "html[data-proto-mobile='1'],html[data-proto-mobile='1'] body," +
    "html[data-proto-mobile='1'] *{scrollbar-width:none;-ms-overflow-style:none;}" +
    "html[data-proto-mobile='1']::-webkit-scrollbar," +
    "html[data-proto-mobile='1'] body::-webkit-scrollbar," +
    "html[data-proto-mobile='1'] *::-webkit-scrollbar{" +
    "width:0!important;height:0!important;display:none!important;}" +
    /* 移动端页面在宽屏桌面浏览器直接裸开时，居中约束在 430px 手机画布内，避免拉成全宽长卷 */
    "@media (min-width: 521px){" +
    "html[data-proto-mobile='1']{background:#eef2f7;}" +
    "html[data-proto-mobile='1'] body{max-width:430px;min-height:100vh;margin:0 auto;" +
    "box-shadow:0 0 0 1px rgba(15,23,42,.08),0 16px 40px rgba(15,23,42,.10);position:relative;}" +
    "html[data-proto-mobile='1'] .action-bar,html[data-proto-mobile='1'] .actionbar," +
    "html[data-proto-mobile='1'] .paybar-fix,html[data-proto-mobile='1'] .sheet{" +
    "max-width:430px;margin:0 auto;left:0;right:0;}" +
    "}";

  function ensureStyleEl(id, cssText) {
    if (document.getElementById(id)) return;
    var style = document.createElement("style");
    style.id = id;
    style.textContent = cssText;
    (document.head || document.documentElement).appendChild(style);
  }

  function detectMobilePage() {
    var pid = (document.body && document.body.getAttribute("data-page-id")) || "";
    var isMobile = /^M/i.test(pid) || window.innerWidth <= 480;
    if (isMobile) {
      document.documentElement.setAttribute("data-proto-mobile", "1");
    }
  }

  ensureStyleEl("proto-shell-safeguard-style", BASE_SAFEGUARD_CSS);

  // ── Lucide Icons 自动渲染（兼容初始 DOM 与 JS 动态渲染列表/弹窗）──
  var lucideTimer = null;
  function renderLucideIcons() {
    if (!window.lucide || typeof window.lucide.createIcons !== "function") return;
    if (!document.querySelector("[data-lucide]")) return;
    try {
      window.lucide.createIcons({ attrs: { "stroke-width": 1.75 } });
    } catch (e) { /* 忽略单个非法图标名异常 */ }
  }

  function scheduleLucideRender() {
    if (lucideTimer !== null) return;
    lucideTimer = window.setTimeout(function () {
      lucideTimer = null;
      renderLucideIcons();
    }, 16);
  }

  function initDomHooks() {
    detectMobilePage();
    renderLucideIcons();
    if (window.MutationObserver && document.body) {
      var observer = new MutationObserver(function (mutations) {
        for (var i = 0; i < mutations.length; i++) {
          if (mutations[i].addedNodes && mutations[i].addedNodes.length > 0) {
            scheduleLucideRender();
            break;
          }
        }
      });
      observer.observe(document.body, { childList: true, subtree: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initDomHooks);
  } else {
    initDomHooks();
  }

  // ── 受控跨页真实跳转协议（data-nav="M03" / window.protoNav("M03")）──
  var SAFE_PAGE_ID_RE = /^[A-Za-z][A-Za-z0-9_-]{1,31}$/;

  function requestPageNavigate(pageId) {
    var clean = String(pageId || "").trim();
    if (!SAFE_PAGE_ID_RE.test(clean)) return false;
    try {
      window.parent.postMessage(
        { source: "proto-shell", type: "page-navigate-request", pageId: clean },
        "*"
      );
      return true;
    } catch (e) {
      return false;
    }
  }

  window.protoNav = requestPageNavigate;

  document.addEventListener("click", function (event) {
    // 打点批注模式下不触发业务跳转，避免误切页
    if (document.documentElement.style.cursor === "crosshair") return;
    var target = event.target;
    if (!target || typeof target.closest !== "function") return;
    var navEl = target.closest("[data-nav]");
    if (!navEl) return;
    var pageId = navEl.getAttribute("data-nav");
    if (!pageId) return;
    if (requestPageNavigate(pageId)) {
      event.preventDefault();
    }
  });

  // ── 暗黑兜底与主题同步 ──
  var touched = [];

  function parseColor(value) {
    var rgb = /rgba?\(([^)]+)\)/.exec(value || "");
    if (rgb) {
      var p = rgb[1].split(/[\s,/]+/).filter(Boolean).map(Number);
      return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
    }
    var srgb = /color\(srgb\s+([^)]+)\)/.exec(value || "");
    if (srgb) {
      var q = srgb[1].split(/[\s/]+/).filter(Boolean).map(Number);
      return [q[0] * 255, q[1] * 255, q[2] * 255, q.length > 3 ? q[3] : 1];
    }
    return null;
  }

  function luminance(c) {
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2];
  }

  function isLight(c) {
    return c[3] > 0.1 && c[0] >= 200 && c[1] >= 200 && c[2] >= 200;
  }

  function lighten(c) {
    var r = c[0] / 255, g = c[1] / 255, b = c[2] / 255;
    var max = Math.max(r, g, b), min = Math.min(r, g, b);
    var l = (max + min) / 2, h = 0, s = 0;
    if (max !== min) {
      var d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h *= 60;
    }
    return "hsl(" + Math.round(h) + " " + Math.round(s * 100) + "% 78%)";
  }

  function applyDarkFallback() {
    var surface = new Map();
    surface.set(document.documentElement, true);
    var nodes = document.documentElement.querySelectorAll("*");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      var onDark = surface.get(el.parentElement) === true;
      var cs = window.getComputedStyle(el);
      if (cs.backgroundImage !== "none") {
        surface.set(el, false);
        continue;
      }
      var bg = parseColor(cs.backgroundColor);
      var painted = !!bg && bg[3] > 0.1;
      var original = null;
      if (painted && isLight(bg)) {
        original = [el, el.style.getPropertyValue("background-color"), el.style.getPropertyValue("color")];
        el.style.setProperty("background-color", "var(--proto-dk-card)", "important");
        onDark = true;
      } else if (painted) {
        onDark = luminance(bg) < 150;
      }
      var fg = parseColor(cs.color);
      if (onDark && fg && fg[3] > 0.1 && luminance(fg) < 150) {
        if (!original) original = [el, el.style.getPropertyValue("background-color"), el.style.getPropertyValue("color")];
        el.style.setProperty("color", lighten(fg), "important");
      }
      if (original) touched.push(original);
      surface.set(el, onDark);
    }
  }

  function revertDarkFallback() {
    touched.forEach(function (entry) {
      if (entry[1]) entry[0].style.setProperty("background-color", entry[1]);
      else entry[0].style.removeProperty("background-color");
      if (entry[2]) entry[0].style.setProperty("color", entry[2]);
      else entry[0].style.removeProperty("color");
    });
    touched = [];
  }

  function hexToHslTriple(hex) {
    var r = parseInt(hex.slice(1, 3), 16) / 255;
    var g = parseInt(hex.slice(3, 5), 16) / 255;
    var b = parseInt(hex.slice(5, 7), 16) / 255;
    var max = Math.max(r, g, b);
    var min = Math.min(r, g, b);
    var h = 0;
    var s = 0;
    var l = (max + min) / 2;
    if (max !== min) {
      var d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      if (max === r) h = (g - b) / d + (g < b ? 6 : 0);
      else if (max === g) h = (b - r) / d + 2;
      else h = (r - g) / d + 4;
      h /= 6;
    }
    return Math.round(h * 360) + " " + Math.round(s * 100) + "% " + Math.round(l * 100) + "%";
  }

  function applyThemeSync(data) {
    var root = document.documentElement;
    if (typeof data.dark === "boolean") {
      if (data.dark) root.setAttribute("data-theme", "dark");
      else root.removeAttribute("data-theme");
    }
    var hex = typeof data.primaryHex === "string" ? data.primaryHex.trim() : "";
    if (/^#[0-9a-fA-F]{6}$/.test(hex)) {
      root.style.setProperty("--primary", hexToHslTriple(hex));
      root.style.setProperty("--color-primary", hex);
    }
    if (data.dark) applyDarkFallback();
    else revertDarkFallback();
  }

  function applyWireframeSync(enabled) {
    var root = document.documentElement;
    var existing = document.getElementById("proto-wireframe-style");
    if (enabled) {
      root.setAttribute("data-wireframe", "1");
      ensureStyleEl("proto-wireframe-style", WIREFRAME_STYLE_TEXT);
    } else {
      root.removeAttribute("data-wireframe");
      if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
    }
  }

  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (data.source !== "proto-shell") return;
    if (data.type === "wireframe-sync") {
      applyWireframeSync(Boolean(data.enabled));
      return;
    }
    if (data.type !== "theme-sync") return;
    ensureStyleEl("proto-shell-bridge-style", FALLBACK_STYLE_TEXT);
    applyThemeSync(data);
  });
})();
