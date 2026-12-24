/**
 * Preferences Controller
 * Handles global configuration, state proxying, and local storage.
 * Mapped 1:1 with Vben Admin 5.0 @core/preferences
 */

const AdminShellConfig = window.__ADMIN_SHELL_CFG__ || {};

const LayoutType = {
  SIDEBAR_NAV: 'sidebar-nav',
  SIDEBAR_MIXED_NAV: 'sidebar-mixed-nav',
  HEADER_NAV: 'header-nav',
  HEADER_SIDEBAR_NAV: 'header-sidebar-nav',
  MIXED_NAV: 'mixed-nav',
  HEADER_MIXED_NAV: 'header-mixed-nav',
  FULL_CONTENT: 'full-content',
};

const ThemeMode = { LIGHT: 'light', DARK: 'dark', AUTO: 'auto' };

const defaultPreferences = {
  app: {
    accessMode: 'frontend',
    authPageLayout: 'panel-right',
    checkUpdatesInterval: 1,
    colorGrayMode: false,
    colorWeakMode: false,
    compact: false,
    contentCompact: 'wide',
    contentCompactWidth: 1200,
    contentPadding: 0,
    contentPaddingBottom: 0,
    contentPaddingLeft: 0,
    contentPaddingRight: 0,
    contentPaddingTop: 0,
    defaultAvatar: 'data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%220%200%2024%2024%22%3E%3Ccircle%20cx=%2212%22%20cy=%228%22%20r=%224%22%20fill=%22%2364748b%22/%3E%3Cpath%20d=%22M4%2020c0-4%203.6-6%208-6s8%202%208%206%22%20fill=%22%2364748b%22/%3E%3C/svg%3E',
    dynamicTitle: true,
    enableCheckUpdates: true,
    enableCopyPreferences: true,
    enablePreferences: true,
    enableRefreshToken: false,
    enableStickyPreferencesNavigationBar: true,
    isMobile: false,
    layout: 'sidebar-nav',
    locale: 'zh-CN',
    loginExpiredMode: 'page',
    name: '原型预览',
    preferencesButtonPosition: 'auto',
    watermark: false,
    watermarkContent: '',
    zIndex: 200,
  },
  breadcrumb: { enable: true, hideOnlyOne: false, showHome: false, showIcon: true, styleType: 'normal' },
  copyright: { companyName: '演示项目', companySiteLink: '', date: '', enable: true, icp: '', icpLink: '', settingShow: true },
  footer: { enable: false, fixed: false, height: 32 },
  header: { enable: true, height: 50, hidden: false, menuAlign: 'start', mode: 'fixed' },
  logo: { enable: true, fit: 'contain', source: 'data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%220%200%2024%2024%22%3E%3Crect%20width=%2224%22%20height=%2224%22%20rx=%225%22%20fill=%22%232563eb%22/%3E%3Cpath%20d=%22M6%2015l4-5%203%203%205-7%22%20stroke=%22white%22%20stroke-width=%222%22%20fill=%22none%22%20stroke-linecap=%22round%22%20stroke-linejoin=%22round%22/%3E%3C/svg%3E' },
  navigation: { accordion: true, split: true, styleType: 'rounded' },
  shortcutKeys: { enable: true, globalLockScreen: true, globalLogout: true, globalPreferences: true, globalSearch: true },
  sidebar: { autoActivateChild: false, collapsed: false, collapsedButton: true, collapsedShowTitle: false, collapseWidth: 60, draggable: true, enable: true, expandOnHover: true, extraCollapse: false, extraCollapsedWidth: 60, fixedButton: true, hidden: false, mixedWidth: 80, width: 224 },
  tabbar: { draggable: true, enable: true, height: 38, keepAlive: true, maxCount: 0, middleClickToClose: false, persist: true, showIcon: true, showMaximize: true, showMore: true, showRefresh: true, styleType: 'chrome', visitHistory: true, wheelable: true },
  theme: { builtinType: 'default', colorDestructive: 'hsl(348 100% 61%)', colorPrimary: '212 100% 45%', colorSuccess: 'hsl(144 57% 58%)', colorWarning: 'hsl(42 84% 61%)', mode: 'light', radius: '0.5', fontSize: 16, semiDarkHeader: false, semiDarkSidebar: false, semiDarkSidebarSub: false },
  transition: { enable: true, loading: true, name: 'fade-slide', progress: true },
  widget: { fullscreen: true, globalSearch: true, languageToggle: true, lockScreen: true, notification: true, refresh: true, sidebarToggle: true, themeToggle: true, timezone: true },
};

if (AdminShellConfig.projectTitle) {
  defaultPreferences.app.name = AdminShellConfig.projectTitle;
}

function deepClone(obj) { return JSON.parse(JSON.stringify(obj)); }
function deepMerge(target, source) {
  const result = { ...target };
  for (const key in source) {
    if (source[key] && typeof source[key] === 'object' && !Array.isArray(source[key])) {
      result[key] = deepMerge(target[key] || {}, source[key]);
    } else {
      result[key] = source[key];
    }
  }
  return result;
}

const Storage = {
  PREFIX: `proto-admin-shell-v2-${AdminShellConfig.pid || 'preview'}-`,
  save(key, value) { try { localStorage.setItem(this.PREFIX + key, JSON.stringify({ value, expiry: null })); } catch(e){} },
  load(key) { try { const item = localStorage.getItem(this.PREFIX + key); return item ? JSON.parse(item).value : null; } catch { return null; } },
  clear() { ['preferences', 'theme', 'locale'].forEach(k => localStorage.removeItem(this.PREFIX + k)); },
};

function hexToHSL(hex) {
  const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
  if (!result) return 'hsl(212 100% 45%)';
  let r = parseInt(result[1], 16) / 255;
  let g = parseInt(result[2], 16) / 255;
  let b = parseInt(result[3], 16) / 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b);
  let h = 0, s = 0;
  const l = (max + min) / 2;
  if (max !== min) {
    const d = max - min;
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    switch (max) {
      case r: h = ((g - b) / d + (g < b ? 6 : 0)) / 6; break;
      case g: h = ((b - r) / d + 2) / 6; break;
      case b: h = ((r - g) / d + 4) / 6; break;
    }
  }
  return `${Math.round(h * 360)} ${Math.round(s * 100)}% ${Math.round(l * 100)}%`;
}

// Global state mechanism
const initialRouterItems = (window.AppRouter || []).flatMap(group => group.items || []);
const initialActivePageId = AdminShellConfig.initialPage || initialRouterItems[0]?.id || 'dashboard';
const initialActivePage = initialRouterItems.find(item => item.id === initialActivePageId);

window.AppState = {
  pageCache: {},
  preferences: deepMerge(deepClone(defaultPreferences), deepClone(AdminShellConfig.preferences || {})),
  isDrawerOpen: false,
  drawerTab: 'appearance',
  activePageId: initialActivePageId,
  sidebarCollapsed: AdminShellConfig.preferences?.sidebar?.collapsed ?? false,
  // 一级菜单展开状态；未记录的分组默认展开
  expandedGroups: (() => {
    try {
      const saved = Storage.load('expandedGroups');
      return saved && typeof saved === 'object' ? saved : {};
    } catch (e) {
      return {};
    }
  })(),
  tabs: [
    {
      id: initialActivePageId,
      title: initialActivePage?.title || '数据概览',
      icon: initialActivePage?.icon || 'fa-solid fa-chart-line',
      closable: false,
    },
  ],
  hasChanges: false,
};

window.PreferencesManager = {
  get() { return window.AppState.preferences; },
  set(module, key, value) {
    window.AppState.preferences[module][key] = value;
    window.AppState.hasChanges = true;
    Storage.save('preferences', window.AppState.preferences);
    if(window.applyCSSVariables) window.applyCSSVariables();
    if(window.renderLayout) window.renderLayout();
  },
  reset() {
    window.AppState.preferences = deepClone(defaultPreferences);
    window.AppState.hasChanges = false;
    Storage.clear();
    if(window.applyCSSVariables) window.applyCSSVariables();
    if(window.renderLayout) window.renderLayout();
  },
  import(jsonStr) {
    try {
      const parsed = typeof jsonStr === 'string' ? JSON.parse(jsonStr) : jsonStr;
      window.AppState.preferences = deepMerge(defaultPreferences, parsed);
      Storage.save('preferences', window.AppState.preferences);
      if(window.applyCSSVariables) window.applyCSSVariables();
      if(window.renderLayout) window.renderLayout();
    } catch(err) { console.error("Import failed", err); }
  },
  export() {
    return JSON.stringify(window.AppState.preferences, null, 2);
  }
};

window.isDarkMode = function() {
  const { mode } = AppState.preferences.theme;
  if (mode === ThemeMode.DARK) return true;
  if (mode === ThemeMode.LIGHT) return false;
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
};
