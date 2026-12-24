"""写页内容硬规则测试：Emoji、假数据、编造图标、跳转目标与占位图不合规时整页打回。"""

from __future__ import annotations

import pytest
from app.prototype import html_guard

BASE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>门店报货</title></head>
<body>
  <section data-region="data-table">
    <i data-lucide="shopping-bag"></i>
    <button data-nav="M03">去结算</button>
    <img src="https://picsum.photos/seed/sku-milk/240/240?blur=2" alt="牛奶">
    <p>今日报货 ★ 3 单</p>
  </section>
</body>
</html>"""


def test_compliant_page_passes():
    res = html_guard.process_page_html(BASE_HTML, page_id="M01", title="门店报货")
    assert 'data-page-id="M01"' in res["html"]


@pytest.mark.parametrize(
    ("snippet", "code"),
    [
        ("<p>购物车 🛒</p>", "HTML_EMOJI_FORBIDDEN"),
        ("<p>负责人：张三</p>", "HTML_FAKE_DATA"),
        ("<p>测试数据</p>", "HTML_FAKE_DATA"),
        ("<p>Lorem ipsum</p>", "HTML_FAKE_DATA"),
        ('<i data-lucide="goods"></i>', "HTML_LUCIDE_ICON_UNKNOWN"),
        ('<button data-nav="#">去结算</button>', "HTML_NAV_TARGET_INVALID"),
        ('<button data-nav="">去结算</button>', "HTML_NAV_TARGET_INVALID"),
        ("<script>protoNav('https://example.com')</script>", "HTML_NAV_TARGET_INVALID"),
        ('<img src="https://picsum.photos/300/300">', "HTML_PICSUM_SEED_REQUIRED"),
        (
            '<img src="https://picsum.photos/seed/sku-1/240/240?blur=99">',
            "HTML_PICSUM_SEED_REQUIRED",
        ),
    ],
)
def test_violations_reject_whole_page(snippet: str, code: str):
    html = BASE_HTML.replace("</section>", f"{snippet}</section>")
    with pytest.raises(html_guard.HtmlValidationError) as err:
        html_guard.process_page_html(html, page_id="M01", title="门店报货")
    assert err.value.code == code


def test_fake_data_in_shared_components_is_rejected():
    with pytest.raises(html_guard.HtmlValidationError) as err:
        html_guard.process_page_html(
            BASE_HTML,
            page_id="M01",
            components_js="window.ProtoKit = { DATA: [{ name: '王芳' }] };",
        )
    assert err.value.code == "HTML_FAKE_DATA"
    assert "共享组件脚本" in err.value.message
