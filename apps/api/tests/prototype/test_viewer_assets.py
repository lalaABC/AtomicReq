"""预览壳静态资源的回归断言。

这些缺陷（页签条刷新死分支、中间层不转发、壳内切页整框重载、离线包缺沙箱）只在浏览器里
才暴露，后端单测覆盖不到，这里直接对随包发布的静态文件做源码级断言把住红线。
"""

from __future__ import annotations

import re

from app.prototype import paths


def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def test_offline_index_iframes_are_sandboxed():
    html = _read(paths.VIEWER_DIR / "offline_index.html")
    for frame_id in ("framePhone", "frameScale", "frameAdmin"):
        tag = re.search(rf'<iframe id="{frame_id}"[^>]*>', html)
        assert tag is not None, frame_id
        assert 'sandbox="allow-scripts allow-forms"' in tag.group(0)
    # file:// 下补 allow-same-origin 的兜底脚本必须在主脚本给 iframe 赋 src 之前执行
    assert html.index("allow-scripts allow-forms allow-same-origin") < html.index(
        "framePhone.src = path"
    )


def test_admin_shell_tabbar_container_is_refreshable():
    html = _read(paths.ADMIN_SHELL_DIR / "admin-shell.html")
    body = html.split("function buildTabbarContent()", 1)[1].split("function renderLayout()", 1)[0]
    # refreshChromeAndContent 靠 .app-tabbar 找容器，容器必须带这个类名
    assert 'class="app-tabbar ' in body
    # 预览会话过期要继续上报宿主工作台
    assert "proto-fallback" in html
    assert "RADIUS_PRESETS" not in html
    assert "TRANSITION_PRESETS" not in html
    # 侧栏/头栏节点跨切页复用，事件只能绑一次，否则折叠按钮连跳偶数次互相抵消
    attach = html.split("function attachLayoutEvents()", 1)[1].split("function navigateTo", 1)[0]
    assert "addEventListener('click'" not in attach
    assert "bindClickOnce(" in attach


def test_viewer_forwards_exit_and_expiry_and_keeps_shell_on_inner_navigation():
    html = _read(paths.VIEWER_DIR / "prototype.html")
    assert "present-exit" in html
    assert "preview-expired" in html
    handler = html.split("data.type === 'page-navigate'", 1)[1].split("function findByPageId", 1)[0]
    # 壳内切页只同步目录高亮，绝不能再给 adminFrame.src 赋值（否则整壳重载丢页签/折叠/布局）
    assert "loadPage(" not in handler
    assert re.search(r"adminFrame\.src\s*=", handler) is None
    assert "highlightPage(found.li)" in handler


def test_viewer_keeps_hidden_pages_reachable():
    html = _read(paths.VIEWER_DIR / "prototype.html")
    # 隐藏页不进侧栏目录，但登记进全量路由索引，?page= 与宿主 navigate 都能直达
    assert "pageIndex[page.id] = entry" in html
    assert "if (page.navHidden) {" in html
    # 隐藏页跳过后台壳整屏直展，且必须套无同源沙箱
    direct = html.split("if (page.navHidden) {", 1)[1].split("} else {", 1)[0]
    assert "adminFrame.setAttribute('sandbox', 'allow-scripts allow-forms')" in direct
