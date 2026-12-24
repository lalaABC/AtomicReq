/**
 * 阶段 1 确定性主题与共享组件直出：根据项目名称与需求关键词匹配行业色板，
 * 直接通过 bridge 写入 theme.css 与 window.ProtoKit（pages/components.js），
 * 省去阶段 1 整轮大模型调用（约 30~60s），同时确保跨页圆角、暗黑模式与交互底座一致。
 */

const PALETTES = [
  {
    keywords: /医疗|健康|医药|检验|医院|诊所|康养|生物/,
    themeName: '清冽医疗青',
    industry: '医疗健康',
    primary: '#0f766e',
    primaryHsl: '175 77% 26%',
    primarySoft: '#ccfbf1',
    accent: '#0284c7',
  },
  {
    keywords: /电商|零售|商城|餐饮|外卖|门店|团购|商品|订单|优惠|生鲜/,
    themeName: '零售活力橙',
    industry: '新零售与电商',
    primary: '#ea580c',
    primaryHsl: '21 90% 48%',
    primarySoft: '#ffedd5',
    accent: '#dc2626',
  },
  {
    keywords: /金融|银行|财务|支付|结算|风控|政务|审批|合同|法务|党建/,
    themeName: '稳重政务蓝',
    industry: '金融与企业政务',
    primary: '#1d4ed8',
    primaryHsl: '224 76% 48%',
    primarySoft: '#dbeafe',
    accent: '#0f766e',
  },
  {
    keywords: /工业|制造|物流|仓储|冷链|供应链|调度|运力|设备|巡检|物联网/,
    themeName: '工业调度蓝',
    industry: '物流与智能制造',
    primary: '#0369a1',
    primaryHsl: '201 96% 32%',
    primarySoft: '#e0f2fe',
    accent: '#d97706',
  },
  {
    keywords: /教育|培训|学校|课程|学员|教务|考试|知识/,
    themeName: '学院知性青',
    industry: '教育与知识服务',
    primary: '#0284c7',
    primaryHsl: '199 89% 48%',
    primarySoft: '#e0f2fe',
    accent: '#7c3aed',
  },
  {
    keywords: /人事|考勤|薪酬|招聘|CRM|客户|协同|办公|工单|项目/,
    themeName: '企业协作靛',
    industry: '企业服务与协同',
    primary: '#4f46e5',
    primaryHsl: '239 84% 67%',
    primarySoft: '#e0e7ff',
    accent: '#0d9488',
  },
]

const DEFAULT_PALETTE = {
  themeName: '现代科技蓝',
  industry: '通用数字业务',
  primary: '#2563eb',
  primaryHsl: '221 83% 53%',
  primarySoft: '#dbeafe',
  accent: '#0ea5e9',
}

export function pickIndustryPalette(name = '', prompt = '') {
  const haystack = `${name}\n${prompt}`
  return (
    PALETTES.find((item) => item.keywords.test(haystack)) || DEFAULT_PALETTE
  )
}

export function buildThemeCss(palette) {
  return `/* ${palette.themeName} · 自动生成的统一设计令牌与基础组件样式 */
:root {
  --primary: ${palette.primaryHsl};
  --primary-color: ${palette.primary};
  --color-primary: ${palette.primary};
  --primary-soft: ${palette.primarySoft};
  --accent: ${palette.accent};
  --bg-page: #f5f7fa;
  --bg-card: #ffffff;
  --bg-muted: #f1f5f9;
  --text-primary: #0f172a;
  --text-secondary: #475569;
  --text-muted: #94a3b8;
  --border-color: #e2e8f0;
  --success: #16a34a;
  --success-bg: #dcfce7;
  --warning: #d97706;
  --warning-bg: #fef3c7;
  --danger: #dc2626;
  --danger-bg: #fee2e2;
  --radius-card: 12px;
  --radius-control: 8px;
  --radius-pill: 999px;
  --radius-sheet: 16px;
  --shadow-card: 0 1px 3px rgba(15, 23, 42, 0.06);
  --shadow-sheet: 0 -8px 24px rgba(15, 23, 42, 0.14);
  --scr-bg: #0b1120;
  --scr-panel: rgba(15, 23, 42, 0.84);
  --scr-border: rgba(56, 189, 248, 0.24);
  --scr-text: #f8fafc;
}

[data-theme="dark"] {
  --bg-page: #0f172a;
  --bg-card: #1e293b;
  --bg-muted: #334155;
  --text-primary: #f8fafc;
  --text-secondary: #cbd5e1;
  --text-muted: #94a3b8;
  --border-color: #334155;
  --primary-soft: rgba(59, 130, 246, 0.2);
}

* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg-page);
  color: var(--text-primary);
  font-family: "PingFang SC", -apple-system, BlinkMacSystemFont, "Microsoft YaHei", sans-serif;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}

.card {
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  border-radius: var(--radius-control);
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.btn-primary {
  background: hsl(var(--primary));
  border-color: hsl(var(--primary));
  color: #ffffff;
}

.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  font-weight: 500;
  background: var(--bg-muted);
  color: var(--text-secondary);
}

.badge-primary { background: var(--primary-soft); color: hsl(var(--primary)); }
.badge-success { background: var(--success-bg); color: var(--success); }
.badge-warning { background: var(--warning-bg); color: var(--warning); }
.badge-danger { background: var(--danger-bg); color: var(--danger); }

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}
.data-table th, .data-table td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-color);
  text-align: left;
  font-size: 13px;
}
.data-table th { color: var(--text-secondary); font-weight: 600; background: var(--bg-muted); }

.sheet {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 40;
  background: var(--bg-card);
  border-top-left-radius: var(--radius-sheet);
  border-top-right-radius: var(--radius-sheet);
  visibility: hidden;
  pointer-events: none;
  box-shadow: none;
  transform: translateY(100%);
  transition: transform 0.2s ease, visibility 0.2s ease;
}
.sheet.show {
  visibility: visible;
  pointer-events: auto;
  box-shadow: var(--shadow-sheet);
  transform: translateY(0);
}

.proto-toast {
  position: fixed;
  left: 50%;
  bottom: 72px;
  transform: translateX(-50%);
  background: rgba(15, 23, 42, 0.9);
  color: #ffffff;
  padding: 8px 16px;
  border-radius: var(--radius-pill);
  font-size: 13px;
  z-index: 90;
  pointer-events: none;
}

img[src*="picsum.photos"] {
  object-fit: cover;
  display: block;
}

svg.lucide {
  width: 1em;
  height: 1em;
  display: inline-block;
  vertical-align: middle;
  flex-shrink: 0;
}

/* 仅对移动端 M## 页面隐藏滚动条，避免遮挡小屏视野，不影响管理端与大屏 */
body[data-page-id^="M"],
body[data-page-id^="M"] * {
  scrollbar-width: none;
  -ms-overflow-style: none;
}
body[data-page-id^="M"]::-webkit-scrollbar,
body[data-page-id^="M"] *::-webkit-scrollbar {
  display: none;
}
`
}

/**
 * 从项目提示词里提取统一行业演示数据种子，使跨页并发共享一致的模块名与业务示例条目。
 */
export function extractSeedData(
  projectName = '业务原型',
  prompt = '',
  industry = '',
) {
  const text = String(prompt || '')
  const modulesLine = text.match(/业务模块：([^\n]+)/)?.[1] || ''
  const modules = modulesLine
    .split('、')
    .map((x) => x.trim())
    .filter(Boolean)
    .slice(0, 12)
  const items = []
  for (const line of text.split('\n')) {
    const m = line.match(
      /^-\s+([^[\n]+)\[([^/\]]+)\/([^\]]+)\](?:.*?(?:状态:([^|\n]+)))?/,
    )
    if (!m) continue
    const states = (m[4] || '')
      .split('/')
      .map((s) => s.trim())
      .filter(Boolean)
    items.push({
      id: `BIZ-${String(items.length + 1).padStart(3, '0')}`,
      title: m[1].trim(),
      module: m[2].trim(),
      terminal: m[3].trim(),
      status: states[0] || '进行中',
    })
    if (items.length >= 12) break
  }
  return {
    projectName: String(projectName || '业务原型'),
    industry: String(industry || ''),
    modules,
    items,
  }
}

export function buildComponentsJs(projectName = '业务原型', seedData = null) {
  const payload =
    seedData && typeof seedData === 'object'
      ? {
          projectName: String(
            seedData.projectName || projectName || '业务原型',
          ),
          industry: String(seedData.industry || ''),
          modules: Array.isArray(seedData.modules) ? seedData.modules : [],
          items: Array.isArray(seedData.items) ? seedData.items : [],
        }
      : {
          projectName: String(projectName || '业务原型'),
          industry: '',
          modules: [],
          items: [],
        }
  const safeDataJson = JSON.stringify(payload)
  return `(function () {
  var TONE_CLASS = {
    primary: 'badge badge-primary',
    success: 'badge badge-success',
    warning: 'badge badge-warning',
    danger: 'badge badge-danger',
    neutral: 'badge'
  };
  var toastTimer = null;

  function toast(msg) {
    var text = String(msg || '').trim();
    if (!text) return;
    var el = document.getElementById('proto-kit-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'proto-kit-toast';
      el.className = 'proto-toast';
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.style.display = 'block';
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.style.display = 'none';
    }, 2200);
  }

  function closeSheets() {
    document.querySelectorAll('.sheet.show').forEach(function (el) {
      el.classList.remove('show');
    });
  }

  function openSheet(id) {
    closeSheets();
    var target = document.getElementById(String(id || ''));
    if (target) target.classList.add('show');
  }

  function statusBadge(label, tone) {
    var cls = TONE_CLASS[tone] || TONE_CLASS.neutral;
    return '<span class="' + cls + '">' + String(label || '') + '</span>';
  }

  function mountAll() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  window.ProtoKit = {
    DATA: ${safeDataJson},
    toast: toast,
    openSheet: openSheet,
    closeSheets: closeSheets,
    statusBadge: statusBadge,
    render: function () { return ''; },
    mountAll: mountAll
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountAll);
  } else {
    mountAll();
  }
})();
`
}

export const COMPONENTS_CATALOG = [
  {
    id: 'proto-toast',
    name: 'ProtoKit.toast(msg)',
    kind: 'feedback',
    usedBy: ['all'],
    props: 'msg: string',
    description: '轻量操作提示条',
  },
  {
    id: 'proto-sheet',
    name: 'ProtoKit.openSheet(id) / closeSheets()',
    kind: 'overlay',
    usedBy: ['mobile', 'admin'],
    props: 'id: string',
    description: '底部弹层与抽屉开关',
  },
  {
    id: 'proto-status-badge',
    name: 'ProtoKit.statusBadge(label, tone)',
    kind: 'badge',
    usedBy: ['all'],
    props: 'label: string, tone: primary|success|warning|danger|neutral',
    description: '统一状态徽标 HTML',
  },
]
