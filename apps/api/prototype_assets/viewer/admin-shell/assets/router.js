const adminShellConfig = window.__ADMIN_SHELL_CFG__ || {};

const fallbackRouter = [
  {
    title: '仪表盘',
    items: [
      { id: 'dashboard', title: '数据概览', icon: 'fa-solid fa-chart-line', file: 'dashboard.html' },
    ],
  },
];

function resolveItemUrl(item) {
  if (item.url) return item.url;
  if (item.file && adminShellConfig.filesBase) {
    return `${adminShellConfig.filesBase}pages/${item.file}`;
  }
  if (item.file) return `pages/${item.file}`;
  return '';
}

window.AppRouter = (adminShellConfig.navGroups?.length ? adminShellConfig.navGroups : fallbackRouter).map((group) => ({
  ...group,
  items: (group.items || []).map((item) => ({
    ...item,
    url: resolveItemUrl(item),
  })),
}));
