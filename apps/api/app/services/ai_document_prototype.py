"""提取已发布原型的可见文字与走查记录，原型始终只是需求核对依据。"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import Prototype, PrototypeAnnotation, PrototypeRun
from app.prototype.core import project_config, workspace
from app.services import prototype_service
from app.services.common import canonical_hash

_HIDDEN = {"head", "script", "style", "svg", "template", "noscript", "iframe", "canvas"}
_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_INVISIBLE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", re.I)
# 限定整份原型的文本预算，完整页面内容另行做摘要校验。
_TEXT_BUDGET = 24000


class _VisibleText(HTMLParser):
    """只抽取静态页面文字与控件标签，不执行脚本、不返回标签或链接地址。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden: list[str] = []
        self.parts: dict[str, None] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if (
            self.hidden
            or tag in _HIDDEN
            or "hidden" in attributes
            or attributes.get("aria-hidden") == "true"
            or attributes.get("type") == "hidden"
            or _INVISIBLE.search(attributes.get("style") or "")
        ):
            if tag not in _VOID:
                self.hidden.append(tag)
            return
        for key in ("placeholder", "aria-label", "alt"):
            if label := attributes.get(key):
                self.handle_data(label)

    def handle_endtag(self, tag: str) -> None:
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if text and not self.hidden and not re.search(r"<[/!]?[A-Za-z]|https?://", text):
            self.parts[text] = None


def _published_pages(prototype: Prototype) -> tuple[list[dict[str, Any]], str]:
    root = prototype_service.dir_for(prototype)
    pages: list[dict[str, Any]] = []
    try:
        config_file = workspace.resolve_in_project(root, project_config.CONFIG_NAME)
        config = project_config.parse_config_js(config_file)
        routes = list(project_config.iter_pages(config))
        if not routes or len(routes) != prototype.page_count:
            raise ValueError("页面数量与原型索引不符")
        pages_dir = workspace.resolve_in_project(root, "pages")
        for module, kind, page in routes:
            relative = project_config.page_filename(page)
            target = workspace.resolve_in_project(pages_dir, relative)
            if not page.get("id") or target.suffix.lower() not in {".html", ".htm"}:
                raise ValueError("原型页面记录不完整")
            data = target.read_bytes()
            html = data.decode("utf-8")
            if "<html" not in html.lower() or 'data-proto-skeleton="1"' in html:
                raise ValueError("原型页面尚未就绪")
            parser = _VisibleText()
            parser.feed(html)
            parser.close()
            pages.append(
                {
                    "page_id": str(page["id"]),
                    "title": str(page.get("title") or page.get("name") or page["id"]),
                    "module": str(page.get("module") or module),
                    "channel": project_config.page_channel(kind, page),
                    "nav_hidden": project_config.is_nav_hidden(page),
                    "visible_text": "\n".join(parser.parts)[
                        : min(6000, _TEXT_BUDGET // len(routes))
                    ],
                    "content_hash": hashlib.sha256(data).hexdigest(),
                }
            )
    except (OSError, ValueError, RuntimeError) as exc:
        raise conflict(
            "DOCUMENT_PROTOTYPE_INCOMPLETE", "已发布的原型页面不完整，请核对原型后重试"
        ) from exc
    return pages, canonical_hash(config)


def _annotations(session: Session, prototype: Prototype) -> list[dict[str, str]]:
    rows = session.exec(
        select(PrototypeAnnotation)
        .where(
            col(PrototypeAnnotation.tenant_id) == prototype.tenant_id,
            col(PrototypeAnnotation.prototype_id) == prototype.id,
        )
        .order_by(col(PrototypeAnnotation.id))
    ).all()
    return [
        {
            "page_id": row.page_id,
            "note": row.note.strip(),
            "status": row.status,
            "location_hash": canonical_hash([row.selector, row.rect]),
        }
        for row in rows
    ]


def has_generation_in_progress(session: Session, actor: Actor, project_id: str) -> bool:
    """原型仍在绘制时，不把空白的首版原型当作无需原型。"""
    return (
        session.exec(
            select(col(Prototype.id))
            .where(
                col(Prototype.tenant_id) == actor.tenant_id,
                col(Prototype.project_id) == project_id,
                col(Prototype.status) == "generating",
            )
            .limit(1)
        ).first()
        is not None
    )


def latest_ready_prototype(
    session: Session, actor: Actor, project_id: str
) -> dict[str, Any] | None:
    """按最后发布次序选取，不因访问、加精修锁或失败重试而换版。"""
    finished = (
        select(func.max(col(PrototypeRun.finished_at)))
        .where(
            col(PrototypeRun.prototype_id) == col(Prototype.id),
            col(PrototypeRun.tenant_id) == actor.tenant_id,
            col(PrototypeRun.mode) == "generate",
            col(PrototypeRun.status) == "completed",
        )
        .correlate(Prototype)
        .scalar_subquery()
    )
    prototype = session.exec(
        select(Prototype)
        .where(
            col(Prototype.tenant_id) == actor.tenant_id,
            col(Prototype.project_id) == project_id,
            # 重绘只写临时目录，上次成功发布的页面在整批通过后才替换。
            col(Prototype.status).in_(["ready", "generating"]),
            col(Prototype.page_count) > 0,
        )
        .order_by(
            func.coalesce(finished, col(Prototype.created_at)).desc(), col(Prototype.id).desc()
        )
        .limit(1)
    ).first()
    if prototype is None:
        return None
    pages, config_hash = _published_pages(prototype)
    annotations = _annotations(session, prototype)
    snapshot: dict[str, Any] = {
        "id": prototype.id,
        "name": prototype.name,
        "config_hash": config_hash,
        "pages": pages,
        "annotations": annotations,
        "open_count": sum(a["status"] != "resolved" for a in annotations),
    }
    return {**snapshot, "fingerprint": canonical_hash(snapshot)}
